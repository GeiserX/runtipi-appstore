#!/usr/bin/env python3
"""Check every app in this store.

    python scripts/check_apps.py              schema, consistency and images
    python scripts/check_apps.py --staleness  the same, and newer releases

Exit codes:
    0  every check ran and passed
    1  at least one app breaks a rule
    2  no rule is broken, but something could not be checked (network trouble)

A registry that does not answer is never reported as a missing image, and never
as a success. scripts/check-exceptions.yml holds the named exceptions.
"""

import argparse
import json
import os
import re
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import jsonschema
import yaml

OWN_NAMESPACE = "drumsergio"
PUBLISHED_SCHEMA = (
    "https://raw.githubusercontent.com/runtipi/runtipi-appstore/master/apps/app-info-schema.json"
)
# What Runtipi itself puts in the environment of an app (generateEnvFile in
# packages/backend/src/modules/apps/app.helpers.ts of runtipi/runtipi).
RUNTIPI_VARIABLES = {
    "APP_DATA_DIR", "APP_DOMAIN", "APP_EXPOSED", "APP_EXPOSED_DOMAIN", "APP_HOST", "APP_ID",
    "APP_IMAGE_TAG", "APP_LOCAL_DOMAIN", "APP_NAME", "APP_PORT", "APP_PROTOCOL", "APP_STORE_ID",
    "APP_URN", "INTERNAL_IP", "LOCAL_DOMAIN", "ROOT_FOLDER_HOST", "TZ",
}
VAPID_VARIABLES = {"VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY"}
MANIFEST_TYPES = ", ".join([
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
])
# Two to four numbers, and nothing after them: chart releases (name-0.1.0),
# pre-releases (1.0.0-rc1) and variants (1.0.0-cuda) are not app versions.
VERSION = re.compile(r"v?(\d+(?:\.\d+){1,3})")
ATTEMPTS = 4
TIMEOUT = 20
MAX_PAGES = 50  # of a tag list. A list that goes on after that counts as not checked.


class CouldNotCheck(Exception):
    """The answer is unknown. It says nothing about the app."""


class Missing(Exception):
    """The registry answered, and it has no such public image."""


# --- network ----------------------------------------------------------------

class KeepTokenAtHome(urllib.request.HTTPRedirectHandler):
    """Send the token on to the same host only.

    GitHub redirects a renamed repository to itself and wants the token again.
    A registry redirects to a storage host that must not get it.
    """

    def redirect_request(self, request, *args):
        following = super().redirect_request(request, *args)
        # Not request.host: behind a proxy that is the proxy.
        hosts = {urllib.parse.urlsplit(r.full_url).netloc for r in (request, following) if r}
        if following and len(hosts) > 1:
            following.remove_header("Authorization")
        return following


OPENER = urllib.request.build_opener(KeepTokenAtHome)


def http_get(url, headers=None):
    """One GET. Returns (status, headers, body), and raises OSError without an answer."""
    request = urllib.request.Request(
        url, headers={"User-Agent": "runtipi-appstore-check", **(headers or {})})
    try:
        with OPENER.open(request, timeout=TIMEOUT) as answer:
            return answer.status, answer.headers, answer.read()
    except urllib.error.HTTPError as error:
        with error:
            return error.code, error.headers, error.read()


class Web:
    """GET with retries. Whatever stays unanswered becomes CouldNotCheck."""

    def __init__(self, get=http_get, sleep=time.sleep):
        self.get, self.sleep = get, sleep

    def fetch(self, url, headers=None):
        reason = ""
        for attempt in range(ATTEMPTS):
            if attempt:
                self.sleep(2 ** attempt)
            try:
                status, answer_headers, body = self.get(url, headers)
            except Exception as error:  # DNS, TLS, timeout, a cut connection
                reason = f"{type(error).__name__}: {error}"
                continue
            # GitHub answers 403, not 429, when it limits a client.
            if status == 429 or status >= 500 or (status == 403 and b"rate limit" in body):
                reason = f"HTTP {status}"
                continue
            return status, answer_headers, body
        raise CouldNotCheck(f"{url}: {reason}, after {ATTEMPTS} attempts")

    def json(self, url, headers=None):
        status, answer_headers, body = self.fetch(url, headers)
        if status != 200:
            raise CouldNotCheck(f"{url}: HTTP {status}")
        return parse_json(url, body), answer_headers


def parse_json(url, body):
    try:
        return json.loads(body)
    except ValueError:
        raise CouldNotCheck(f"{url}: the answer is not JSON") from None


def list_in(url, answer, key):
    """answer[key], which must be a list. A registry writes null for an empty one."""
    if not isinstance(answer, dict) or not isinstance(answer.get(key, ""), list | None):
        raise CouldNotCheck(f"{url}: the answer has no list {key!r}")
    return answer[key] or []


class Registry:
    """The parts of the registry API this check needs, without a login."""

    def __init__(self, web):
        self.web, self.tokens, self.hub_down = web, {}, None

    @staticmethod
    def split(image):
        """name[:tag][@digest] -> host, repository, tag, digest"""
        name, _, digest = image.partition("@")
        head, slash, last = name.rpartition("/")
        last, _, tag = last.partition(":")
        name = head + slash + last
        first, slash, rest = name.partition("/")
        if slash and ("." in first or ":" in first or first == "localhost"):
            host, repository = first, rest
        else:
            host, repository = "registry-1.docker.io", name if slash else f"library/{name}"
        if host == "docker.io":
            host = "registry-1.docker.io"
        return host, repository, tag, digest

    def _get(self, host, repository, path, accept="application/json"):
        url = f"https://{host}/v2/{repository}/{path}"
        headers = {"Accept": accept}
        if (host, repository) in self.tokens:
            headers["Authorization"] = self.tokens[host, repository]
        status, answer, body = self.web.fetch(url, headers)
        if status == 401:  # no token yet, or the saved one ran out
            challenge = dict(re.findall(r'(\w+)="([^"]*)"', answer.get("WWW-Authenticate") or ""))
            if "realm" not in challenge:
                raise CouldNotCheck(f"{url}: HTTP 401 without a way to get a token")
            query = urllib.parse.urlencode({
                "service": challenge.get("service", ""),
                "scope": f"repository:{repository}:pull",
            })
            token_url = f"{challenge['realm']}?{query}"
            status, _, token_body = self.web.fetch(token_url)
            if status != 200:
                self._refuse(token_url, status, token_body)
            token = parse_json(token_url, token_body)
            value = isinstance(token, dict) and (token.get("token") or token.get("access_token"))
            if not value:
                raise CouldNotCheck(f"{token_url}: the answer has no token")
            headers["Authorization"] = f"Bearer {value}"
            self.tokens[host, repository] = headers["Authorization"]
            status, answer, body = self.web.fetch(url, headers)
        if status != 200:
            self._refuse(url, status, body)
        return parse_json(url, body), answer

    @staticmethod
    def _refuse(url, status, body):
        """Missing needs the registry's own error code: a proxy can answer 404 too."""
        try:
            codes = {error.get("code") for error in json.loads(body)["errors"]}
        except (ValueError, KeyError, TypeError, AttributeError):
            codes = set()
        if status in (401, 403, 404) and codes & {
            "MANIFEST_UNKNOWN", "NAME_UNKNOWN", "UNAUTHORIZED", "DENIED",
        }:
            raise Missing(f"HTTP {status} {'/'.join(sorted(filter(None, codes)))}")
        raise CouldNotCheck(f"{url}: HTTP {status}")

    def _ask(self, image, registry, hub):
        """registry(image), or for a Docker Hub image hub(image) when the registry does not answer."""
        if self.split(image)[0] != "registry-1.docker.io":
            return registry(image)
        if not self.hub_down:
            try:
                return registry(image)
            except CouldNotCheck as error:
                # Do not wait for the same refusal again on every other image.
                self.hub_down = error
        try:
            return hub(image)
        except CouldNotCheck as error:
            raise CouldNotCheck(f"{self.hub_down}; {error}") from None

    def platforms(self, image):
        """The linux architectures the image exists for."""
        return self._ask(image, self._registry_platforms, self._hub_platforms)

    def tags(self, image):
        """Every tag of the image's repository."""
        return self._ask(image, self._registry_tags, self._hub_tags)

    def _hub_get(self, url):
        """Docker Hub's website API: it answers when the anonymous pull limit is used up."""
        status, _, body = self.web.fetch(url)
        if status == 404 and "errinfo" in parse_json(url, body):  # Docker Hub's own 404
            raise Missing("Docker Hub has no such tag")
        if status != 200:
            raise CouldNotCheck(f"{url}: HTTP {status}")
        return parse_json(url, body)

    def _hub_platforms(self, image):
        _, repository, tag, digest = self.split(image)
        url = f"https://hub.docker.com/v2/repositories/{repository}/tags/{tag}"
        found = self._hub_get(url)
        if digest and digest != found.get("digest"):
            raise CouldNotCheck(f"{url} has another digest")
        return {i.get("architecture") for i in list_in(url, found, "images") if i.get("os") == "linux"}

    def _hub_tags(self, image):
        first = f"https://hub.docker.com/v2/repositories/{self.split(image)[1]}/tags"
        url, tags = f"{first}?page_size=100", []
        for _ in range(MAX_PAGES):
            page = self._hub_get(url)
            tags += [tag["name"] for tag in list_in(url, page, "results")]
            url = page.get("next")
            if not url:
                return tags
        raise CouldNotCheck(f"{first}: more than {MAX_PAGES} pages")

    def _registry_platforms(self, image):
        host, repository, tag, digest = self.split(image)
        manifest, _ = self._get(host, repository, f"manifests/{digest or tag}", MANIFEST_TYPES)
        if "manifests" in manifest:
            platforms = [entry.get("platform", {}) for entry in manifest["manifests"]]
        elif "config" in manifest:
            config, _ = self._get(host, repository, f"blobs/{manifest['config']['digest']}")
            platforms = [config]
        else:
            raise CouldNotCheck(f"{image}: a manifest this check cannot read")
        return {p.get("architecture") for p in platforms if p.get("os") == "linux"}

    def _registry_tags(self, image):
        host, repository, _, _ = self.split(image)
        path, tags = "tags/list?n=1000", []
        for _ in range(MAX_PAGES):
            page, headers = self._get(host, repository, path)
            tags += list_in(f"{host}/{repository}/{path}", page, "tags")
            following = re.search(r'<([^>]+)>;\s*rel="next"', headers.get("Link") or "")
            if not following:
                return tags
            path = "tags/list?" + urllib.parse.urlsplit(following[1]).query
        raise CouldNotCheck(f"{host}/{repository}: more than {MAX_PAGES} pages of tags")


def github_versions(web, repository):
    """Every name the project released or tagged, and the ones that are not finished."""
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"

    def pages(kind):
        url, found = f"https://api.github.com/repos/{repository}/{kind}?per_page=100", []
        while url:
            page, answer = web.json(url, headers)
            if not isinstance(page, list):
                raise CouldNotCheck(f"{url}: the answer is not a list")
            found += page
            following = re.search(r'<([^>]+)>;\s*rel="next"', answer.get("Link") or "")
            url = following[1] if following else None
        return found

    releases = pages("releases")
    unfinished = {r["tag_name"] for r in releases if r["prerelease"] or r["draft"]}
    names = {r["tag_name"] for r in releases} | {t["name"] for t in pages("tags")}
    return names, unfinished


# --- rules ------------------------------------------------------------------

def version_key(version):
    numbers = [int(n) for n in VERSION.fullmatch(version)[1].split(".")]
    return tuple(numbers + [0] * (4 - len(numbers)))


def newest_version(names, unfinished=()):
    """The highest version in names. v1.3.0 in unfinished leaves out 1.3.0 too."""
    versions = [match[1] for match in map(VERSION.fullmatch, names) if match]
    skip = {version_key(name) for name in unfinished if VERSION.fullmatch(name)}
    return max((v for v in versions if version_key(v) not in skip), key=version_key, default=None)


def variables(node):
    """Every variable a Compose value reads, as {(name, has a fallback)}."""
    if isinstance(node, dict):
        return set().union(*map(variables, node.values()), *map(variables, node.keys()))
    if isinstance(node, list):
        return set().union(*map(variables, node))
    if isinstance(node, str):
        found = re.findall(r"\$(?:\{(\w+)(:?[-+])?|([A-Za-z_]\w*))", node.replace("$$", ""))
        return {(braced or bare, bool(fallback)) for braced, fallback, bare in found}
    return set()


def jpeg_size(data):
    """Width and height, or None when this is not a JPEG."""
    if data[:2] != b"\xff\xd8":
        return None
    at = 2
    while at + 9 <= len(data) and data[at] == 0xFF:
        marker, length = data[at + 1], struct.unpack(">H", data[at + 2:at + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[at + 5:at + 9])
            return width, height
        at += 2 + length
    return None


class Check:
    def __init__(self, root, web, now=None):
        self.root, self.web, self.registry = Path(root), web, Registry(web)
        self.now = now or time.time()
        self.problems, self.unknown, self.notes, self.warnings = [], [], [], []
        self.exceptions, self.used = [], set()

    def problem(self, app, rule, text, **scope):
        for index, exception in enumerate(self.exceptions):
            if (exception["app"], exception["rule"]) != (app, rule):
                continue
            if any(exception.get(key) != scope.get(key) for key in ("arch", "image")):
                continue
            newest = scope.get("newest")
            if newest and version_key(newest) > version_key(exception["newest"]):
                continue
            self.used.add(index)
            self.notes.append(f"{app} [{rule}] {text}. Exception: {exception['reason']}")
            return
        self.problems.append(f"{app} [{rule}] {text}")

    def run(self, staleness=False):
        self.load_exceptions()
        schema = json.loads((self.root / "apps/app-info-schema.json").read_text("utf-8"))
        apps = {}
        for folder in sorted(p for p in (self.root / "apps").iterdir() if p.is_dir()):
            loaded = self.check_files(folder, schema)
            if loaded:
                apps[folder.name] = loaded
        if not apps:
            self.problem("store", "files", "no app could be read")
        self.check_unique(apps)
        with ThreadPoolExecutor(6) as pool:
            jobs = [pool.submit(self.check_images, name, *app) for name, app in apps.items()]
            if staleness:
                jobs += [pool.submit(self.check_stale, name, *app) for name, app in apps.items()]
                jobs.append(pool.submit(self.check_schema_drift, schema))
            for job in jobs:
                job.result()
        self.check_exceptions_used(staleness)

    def load_exceptions(self):
        path = self.root / "scripts/check-exceptions.yml"
        self.exceptions = yaml.safe_load(path.read_text("utf-8")) or []
        for exception in self.exceptions:
            needed = {"app", "rule", "reason"} | {
                "stale": {"newest"}, "platform": {"arch", "image"},
            }.get(exception.get("rule"), set())
            if set(exception) != needed or not all(map(str, exception.values())):
                sys.exit(f"{path}: {exception} needs exactly these keys: {sorted(needed)}")
            newest = exception.get("newest", "0.0")
            # YAML reads an unquoted 1.10 as the number 1.1, so only text will do.
            if not isinstance(newest, str) or not VERSION.fullmatch(newest):
                sys.exit(f"{path}: {exception['app']}: newest {newest!r} is not a version. "
                         "Write it like 1.2.3, and put a two-part one in quotes: \"1.10\"")
            exception.update({key: str(value) for key, value in exception.items()})

    def check_exceptions_used(self, staleness):
        for index, exception in enumerate(self.exceptions):
            if index in self.used:
                continue
            text = (f"{exception['app']} [{exception['rule']}] the exception in "
                    "scripts/check-exceptions.yml no longer matches anything. Remove it")
            if exception["rule"] == "stale":
                if staleness and not self.unknown:
                    self.warnings.append(text)
            elif not self.unknown:
                self.problems.append(text)

    def check_files(self, folder, schema):
        """The checks that need no network. Returns (config, images) when readable."""
        app, before = folder.name, len(self.problems)
        try:
            config = json.loads((folder / "config.json").read_text("utf-8"))
        except (OSError, ValueError) as error:
            return self.problem(app, "files", f"config.json: {error}")
        try:
            compose = yaml.safe_load((folder / "docker-compose.yml").read_text("utf-8"))
        except (OSError, ValueError, yaml.YAMLError) as error:
            return self.problem(app, "files", f"docker-compose.yml: {error}")

        errors = list(jsonschema.Draft7Validator(schema).iter_errors(config))
        for error in errors:
            where = "/".join(map(str, error.absolute_path)) or "config.json"
            self.problem(app, "schema", f"{where}: {error.message}")
        if errors:
            return None

        self.check_config(folder, config)
        images = self.check_compose(app, config, compose)
        broken = any("[compose]" in problem for problem in self.problems[before:])
        return None if broken else (config, images)

    def check_config(self, folder, config):
        app = folder.name
        if config["id"] != app:
            self.problem(app, "id", f"id is {config['id']!r}, the folder is {app!r}")
        # Runtipi reads these, although its schema does not ask for them.
        for key in ("version", "port", "supported_architectures", "created_at", "updated_at"):
            if not config.get(key):
                self.problem(app, "config", f"{key} is missing or empty")
        for key in ("created_at", "updated_at"):
            if config.get(key, 0) > self.now * 1000:
                self.problem(app, "config", f"{key} is in the future")
        if config.get("updated_at", 0) < config.get("created_at", 0):
            self.problem(app, "config", "updated_at is before created_at")
        names = [field["env_variable"] for field in config.get("form_fields", [])]
        for name in sorted({n for n in names if names.count(n) > 1}):
            self.problem(app, "config", f"two form fields set {name}")
        try:
            if not (folder / "metadata/description.md").read_text("utf-8").strip():
                self.problem(app, "files", "metadata/description.md is empty")
        except OSError:
            self.problem(app, "files", "metadata/description.md is missing")
        try:
            size = jpeg_size((folder / "metadata/logo.jpg").read_bytes())
            if size != (512, 512):
                self.problem(app, "files", f"metadata/logo.jpg is not a 512x512 JPEG: {size}")
        except OSError:
            self.problem(app, "files", "metadata/logo.jpg is missing")

    def check_compose(self, app, config, compose):
        services = compose.get("services") if isinstance(compose, dict) else None
        if not isinstance(services, dict) or not services:
            self.problem(app, "compose", "docker-compose.yml has no services")
            return []
        if (compose.get("x-runtipi") or {}).get("schema_version") != 2:
            self.problem(app, "compose", "x-runtipi.schema_version is not 2")

        images, main = [], []
        for name, service in services.items():
            image = service.get("image") if isinstance(service, dict) else None
            if not isinstance(image, str):
                self.problem(app, "compose", f"{name} has no image")
                continue
            images.append(image)
            extension = service.get("x-runtipi") or {}
            if extension.get("is_main"):
                main.append(name)
                if not extension.get("internal_port"):
                    self.problem(app, "compose", f"{name} is the main service without internal_port")
        if config.get("no_gui") and main:
            self.problem(app, "compose", f"no_gui is set, but {main[0]} is a main service")
        if not config.get("no_gui") and len(main) != 1:
            self.problem(app, "compose", f"{len(main)} main services, expected 1")

        self.check_tags(app, config, images)

        used = variables(compose)
        fields = {field["env_variable"] for field in config.get("form_fields", [])}
        known = fields | RUNTIPI_VARIABLES
        if config.get("generate_vapid_keys"):
            known |= VAPID_VARIABLES
        for name in sorted({name for name, fallback in used if not fallback} - known):
            self.problem(app, "variable", f"${{{name}}} is set by no form field and not by Runtipi")
        for name in sorted(fields - {name for name, _ in used}):
            self.problem(app, "variable", f"the form field {name} is not used in docker-compose.yml")
        return images

    def check_tags(self, app, config, images):
        version, own = config.get("version", ""), 0
        if not VERSION.fullmatch(version) or version.startswith("v"):
            self.problem(app, "tag", f"version {version!r} is not a plain version number")
        for image in images:
            _, repository, tag, _ = Registry.split(image)
            if not tag or tag == "latest":
                self.problem(app, "tag", f"{image} is not pinned to a version")
                continue
            if not repository.startswith(f"{OWN_NAMESPACE}/"):
                continue
            own += 1
            if tag.removeprefix("v") != version:
                self.problem(app, "tag", f"{image} does not match version {version}")
            elif tag != version:
                self.problem(app, "tag-prefix", f"{image} has a v that version {version} has not")
        if not own:
            self.problem(app, "tag", f"no image of {OWN_NAMESPACE}, so version {version} means nothing")

    def check_unique(self, apps):
        for key in ("id", "port"):
            seen = {}
            for name, (config, _) in apps.items():
                value = config.get(key)
                if value in seen:
                    self.problem(name, "unique", f"{key} {value} is also used by {seen[value]}")
                seen.setdefault(value, name)

    def check_images(self, app, config, images):
        for image in sorted(set(images)):
            try:
                found = self.registry.platforms(image)
            except Missing as error:
                self.problem(app, "image", f"{image} cannot be pulled: {error}")
            except CouldNotCheck as error:
                self.unknown.append(f"{app}: {image}: {error}")
            else:
                for arch in config.get("supported_architectures", []):
                    if arch not in found:
                        self.problem(app, "platform", f"{image} has no {arch} build, only "
                                     + ", ".join(sorted(filter(None, found))),
                                     arch=arch, image=Registry.split(image)[1])

    def check_stale(self, app, config, images):
        try:
            source = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+?)/?", config["source"])
            if not source:
                raise CouldNotCheck(f"source {config['source']} is not a GitHub repository")
            names, unfinished = github_versions(self.web, source[1])
            for image in sorted(set(images)):
                if Registry.split(image)[1].startswith(f"{OWN_NAMESPACE}/"):
                    names |= set(self.registry.tags(image))
            newest = newest_version(names, unfinished)
            if not newest:
                raise CouldNotCheck(f"{source[1]} has no version to compare with")
        except (CouldNotCheck, Missing) as error:
            self.unknown.append(f"{app}: newest release: {error}")
            return
        version = config.get("version", "")
        if VERSION.fullmatch(version) and version_key(newest) > version_key(version):
            self.problem(app, "stale", f"{newest} is out, the store has {version}", newest=newest)

    def check_schema_drift(self, schema):
        try:
            published, _ = self.web.json(PUBLISHED_SCHEMA)
        except CouldNotCheck as error:
            self.unknown.append(f"store: Runtipi's schema: {error}")
            return
        if published != schema:
            self.problem("store", "schema-drift",
                         f"apps/app-info-schema.json differs from {PUBLISHED_SCHEMA}")

    def report(self):
        """Print the result and return the exit code."""
        github = bool(os.environ.get("GITHUB_ACTIONS"))
        for title, level, lines in (
            ("Exceptions in use", None, self.notes),
            ("Warnings", "warning", self.warnings),
            ("COULD NOT CHECK (network, not a finding about the app)", "error", self.unknown),
            ("PROBLEMS", "error", self.problems),
        ):
            if lines:
                print(f"\n{title}:")
                for line in sorted(lines):
                    print(f"  - {line}")
                    if github and level:
                        prefix = "Could not check " if lines is self.unknown else ""
                        print(f"::{level}::{prefix}{line}".replace("\n", "%0A"))
        print()
        if self.problems:
            print(f"FAILED: {len(self.problems)} problem(s), {len(self.unknown)} not checked.")
            return 1
        if self.unknown:
            print(f"INCOMPLETE: {len(self.unknown)} check(s) got no answer. Run it again.")
            return 2
        print("OK: every check ran and passed.")
        return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--staleness", action="store_true", help="also fail on a newer release")
    parser.add_argument("--root", default=Path(__file__).resolve().parent.parent, help="the store")
    options = parser.parse_args()
    check = Check(options.root, Web())
    check.run(options.staleness)
    return check.report()


if __name__ == "__main__":
    sys.exit(main())
