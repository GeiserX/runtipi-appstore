"""Each kind of failure must go red, and a network failure must stay a network failure.

    python -m unittest discover -s scripts

No network: a small fake answers for the registries and for GitHub.
"""

import contextlib
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import check_apps  # noqa: E402

STORE = Path(__file__).resolve().parent.parent
CONFIG = "apps/demo/config.json"
COMPOSE = "apps/demo/docker-compose.yml"
EXCEPTIONS = "scripts/check-exceptions.yml"

DEMO_CONFIG = {
    "id": "demo", "name": "Demo", "available": True, "port": 8600, "tipi_version": 1,
    "version": "1.2.0", "short_desc": "Demo", "author": "GeiserX",
    "source": "https://github.com/GeiserX/demo", "supported_architectures": ["arm64", "amd64"],
    "created_at": 1775057822856, "updated_at": 1775057822856,
    "form_fields": [{"type": "text", "label": "Key", "env_variable": "DEMO_KEY"}],
}
DEMO_COMPOSE = """
services:
  demo:
    image: drumsergio/demo:1.2.0
    environment:
      KEY: ${DEMO_KEY}
      OTHER: ${NOT_A_FIELD:-fallback}
      ESCAPED: $${NOT_A_VARIABLE}
    x-runtipi: {is_main: true, internal_port: 80}
x-runtipi: {schema_version: 2}
"""


class FakeWeb:
    """Answers like Docker Hub and GitHub do."""

    def __init__(self):
        self.images = {"drumsergio/demo:1.2.0": ["amd64", "arm64"]}
        self.releases, self.git_tags = ["v1.2.0"], ["v1.2.0", "demo-9.0.0", "v2.0.0-rc1"]
        self.prereleases, self.odd = [], {}  # odd: part of a URL -> a 200 with this body
        self.broken = {}  # part of a URL -> a status, or an exception to raise

    def __call__(self, url, headers):
        for part, failure in self.broken.items():
            if part in url:
                if isinstance(failure, Exception):
                    raise failure
                return failure, {}, b"<html>an error page</html>"
        for part, body in self.odd.items():
            if part in url and ("Authorization" in (headers or {}) or "/v2/drumsergio" not in url):
                return 200, {}, json.dumps(body).encode()
        return self.answer(url, headers or {})

    def answer(self, url, headers):
        def reply(status, body, **more):
            return status, more, json.dumps(body).encode()

        if url.startswith("https://auth.example/token"):
            return reply(200, {"token": "t"})
        if url == check_apps.PUBLISHED_SCHEMA:
            return 200, {}, (STORE / "apps/app-info-schema.json").read_bytes()
        if "api.github.com" in url:
            if "/releases" in url:
                return reply(200, [{"tag_name": t, "prerelease": t in self.prereleases, "draft": False}
                                   for t in self.releases + self.prereleases])
            return reply(200, [{"name": t} for t in self.git_tags])
        if "Authorization" not in headers:
            return reply(401, {}, **{"WWW-Authenticate": 'Bearer realm="https://auth.example/token"'})
        name, tag = re.fullmatch(r"https://[^/]+/v2/(.+)/(?:manifests/|tags/)(.+)", url).groups()
        if tag.startswith("list"):
            return reply(200, {"tags": [i.split(":")[1] for i in self.images if i.startswith(name)]})
        if f"{name}:{tag}" not in self.images:
            return reply(404, {"errors": [{"code": "MANIFEST_UNKNOWN"}]})
        return reply(200, {"manifests": [{"platform": {"os": "linux", "architecture": a}}
                                         for a in self.images[f"{name}:{tag}"]]})


class CheckTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.web = Path(folder.name), FakeWeb()
        (self.root / "apps/demo/metadata").mkdir(parents=True)
        (self.root / "scripts").mkdir()
        shutil.copy(STORE / "apps/app-info-schema.json", self.root / "apps")
        shutil.copy(STORE / "apps/akou/metadata/logo.jpg", self.root / "apps/demo/metadata")
        self.write("apps/demo/metadata/description.md", "Demo")
        self.write(EXCEPTIONS, "[]")
        self.write(COMPOSE, DEMO_COMPOSE)
        self.config()

    def write(self, path, text):
        (self.root / path).write_text(text)

    def config(self, **changes):
        self.write(CONFIG, json.dumps({**DEMO_CONFIG, **changes}))

    def compose(self, old, new):
        self.assertIn(old, DEMO_COMPOSE)
        self.write(COMPOSE, DEMO_COMPOSE.replace(old, new))

    def expect(self, code, *texts, staleness=False):
        check = check_apps.Check(self.root, check_apps.Web(self.web, sleep=lambda _: None))
        check.run(staleness)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(check.report(), code, output.getvalue())
        for text in texts:
            self.assertIn(text, output.getvalue())
        return output.getvalue()

    # Green

    def test_a_correct_app_passes(self):
        self.expect(0, "OK: every check ran and passed")
        self.expect(0, staleness=True)

    # Schema and consistency

    def test_schema(self):
        self.config(categories=["nonsense"])
        self.expect(1, "[schema] categories/0: 'nonsense' is not one of")

    def test_unknown_key(self):
        self.config(colour="red")
        self.expect(1, "[schema]", "'colour' was unexpected")

    def test_broken_json_and_yaml(self):
        self.write(CONFIG, "{")
        self.expect(1, "[files] config.json")
        self.config()
        self.write(COMPOSE, "services: [")
        self.expect(1, "[files] docker-compose.yml")

    def test_folder_and_id_differ(self):
        self.config(id="other")
        self.expect(1, "[id]")

    def test_future_date(self):
        self.config(updated_at=99999999999999)
        self.expect(1, "updated_at is in the future")

    def test_missing_metadata(self):
        (self.root / "apps/demo/metadata/logo.jpg").unlink()
        (self.root / "apps/demo/metadata/description.md").unlink()
        self.expect(1, "logo.jpg is missing", "description.md is missing")

    def test_shared_port(self):
        shutil.copytree(self.root / "apps/demo", self.root / "apps/zwei")
        self.write("apps/zwei/config.json", json.dumps({**DEMO_CONFIG, "id": "zwei"}))
        self.expect(1, "zwei [unique] port 8600 is also used by demo")

    def test_tag_differs_from_version(self):
        self.config(version="1.3.0")
        self.expect(1, "[tag] drumsergio/demo:1.2.0 does not match version 1.3.0")

    def test_tag_with_a_v(self):
        self.web.images["drumsergio/demo:v1.2.0"] = ["amd64", "arm64"]
        self.compose("demo:1.2.0", "demo:v1.2.0")
        self.expect(1, "[tag-prefix]")

    def test_latest_and_no_tag(self):
        for image in ("drumsergio/demo:latest", "drumsergio/demo"):
            self.compose("drumsergio/demo:1.2.0", image)
            self.expect(1, "is not pinned to a version")

    def test_main_service(self):
        self.compose("is_main: true, ", "")
        self.expect(1, "0 main services, expected 1")
        self.compose(", internal_port: 80", "")
        self.expect(1, "without internal_port")

    def test_variables(self):
        self.compose("${DEMO_KEY}", "${DEMO_KEY:-${TYPO}}")
        self.expect(1, "${TYPO} is set by no form field")
        self.compose("${DEMO_KEY}", "x")
        self.expect(1, "the form field DEMO_KEY is not used")

    # Images

    def test_missing_image(self):
        self.web.images = {}
        self.expect(1, "[image] drumsergio/demo:1.2.0 cannot be pulled: HTTP 404 MANIFEST_UNKNOWN")

    def test_missing_architecture(self):
        self.web.images["drumsergio/demo:1.2.0"] = ["amd64"]
        self.expect(1, "[platform] drumsergio/demo:1.2.0 has no arm64 build, only amd64")

    # Staleness

    def test_a_newer_release_fails_only_the_staleness_run(self):
        self.web.releases.append("v1.10.0")
        self.expect(0)
        self.expect(1, "[stale] 1.10.0 is out, the store has 1.2.0", staleness=True)

    def test_a_newer_image_without_a_github_release_is_noticed(self):
        self.web.images["drumsergio/demo:1.2.1"] = []
        self.expect(1, "[stale] 1.2.1 is out", staleness=True)

    def test_a_prerelease_stays_out_when_its_image_is_already_there(self):
        self.web.prereleases = ["v1.3.0"]
        self.web.images["drumsergio/demo:1.3.0"] = []
        self.expect(0, staleness=True)
        self.web.images["drumsergio/demo:1.3.1"] = []
        self.expect(1, "[stale] 1.3.1 is out", staleness=True)

    def test_four_part_versions(self):
        self.assertEqual(check_apps.newest_version(["1.2.16.9", "1.2.16.11", "v1.2.16"]), "1.2.16.11")

    # Exceptions

    def exception(self, **keys):
        self.write(EXCEPTIONS, json.dumps([{"app": "demo", "reason": "because", **keys}]))

    def test_a_stale_exception_ends_with_the_next_release(self):
        self.web.releases.append("v1.3.0")
        self.exception(rule="stale", newest="1.3.0")
        self.expect(0, "Exception: because", staleness=True)
        self.web.releases.append("v1.3.1")
        self.expect(1, "[stale] 1.3.1 is out", staleness=True)

    def test_an_exception_covers_its_architecture_only(self):
        self.exception(rule="platform", arch="arm64", image="drumsergio/demo")
        self.web.images["drumsergio/demo:1.2.0"] = ["amd64"]
        self.expect(0)
        self.web.images["drumsergio/demo:1.2.0"] = []
        self.expect(1, "has no amd64 build")

    def test_an_exception_covers_its_image_only(self):
        self.exception(rule="platform", arch="arm64", image="drumsergio/demo")
        self.web.images["drumsergio/demo:1.2.0"] = ["amd64"]
        self.web.images["drumsergio/other:1.2.0"] = ["amd64"]
        self.compose("services:\n", "services:\n  other: {image: 'drumsergio/other:1.2.0'}\n")
        self.expect(1, "Exception: because", "[platform] drumsergio/other:1.2.0 has no arm64 build")

    def test_an_unused_exception_fails(self):
        self.exception(rule="tag-prefix")
        self.expect(1, "no longer matches anything")

    # The network

    def test_no_answer_is_neither_success_nor_a_missing_image(self):
        for failure in (TimeoutError("timed out"), 429, 500, 503, 404, 403):
            with self.subTest(failure=failure):
                self.web.broken = {"/v2/": failure}
                output = self.expect(2, "COULD NOT CHECK", "INCOMPLETE")
                self.assertNotIn("PROBLEMS", output)

    def test_a_token_that_ran_out_is_renewed(self):
        answer, issued = self.web.answer, []

        def once(url, headers):  # every token works for one request only
            if url.startswith("https://auth.example/token"):
                issued.append(f"t{len(issued)}")
                return 200, {}, json.dumps({"token": issued[-1]}).encode()
            if "/v2/" in url and headers.get("Authorization") not in (None, *spare(issued)):
                return (401, {"WWW-Authenticate": 'Bearer realm="https://auth.example/token"'},
                        json.dumps({"errors": [{"code": "UNAUTHORIZED"}]}).encode())
            return answer(url, headers)

        used = set()

        def spare(tokens):
            fresh = [f"Bearer {t}" for t in tokens if t not in used]
            used.update(tokens)
            return fresh

        self.web.answer = once
        self.expect(0, staleness=True)
        self.assertGreater(len(issued), 1)

    def test_an_answer_of_another_shape_is_not_an_empty_list(self):
        sorry = {"message": "temporarily unavailable"}
        for part in ("/tags/list", "api.github.com", "auth.example"):
            with self.subTest(part=part):
                self.web.odd = {part: sorry}
                self.expect(2, "COULD NOT CHECK", staleness=True)
        self.web.odd = {"/tags/list": {"tags": None}}
        self.expect(0, staleness=True)
        self.web.broken = {"registry-1.docker.io": 429}
        self.web.odd = {"hub.docker.com": sorry}
        self.assertNotIn("PROBLEMS", self.expect(2, "COULD NOT CHECK"))

    def test_github_without_an_answer(self):
        self.web.broken = {"api.github.com": 503}
        self.expect(0)
        self.expect(2, "newest release", staleness=True)

    def test_a_problem_outranks_a_network_failure(self):
        self.web.broken = {"/v2/": 503}
        self.config(version="1.3.0")
        self.expect(1, "COULD NOT CHECK", "does not match version 1.3.0")

    def test_docker_hub_answers_for_its_own_pull_limit(self):
        self.web.broken = {"registry-1.docker.io": 429}
        website = [200, {"images": [{"os": "linux", "architecture": "amd64"}]}]
        answer = self.web.answer
        self.web.answer = lambda url, headers: (
            (website[0], {}, json.dumps(website[1]).encode()) if "hub.docker.com" in url
            else answer(url, headers))
        self.expect(1, "has no arm64 build, only amd64")
        website[:] = 404, {"message": "tag '1.2.0' not found", "errinfo": {}}
        self.expect(1, "[image] drumsergio/demo:1.2.0 cannot be pulled")
        website[:] = 404, {}
        self.expect(2, "COULD NOT CHECK")

    # The tag list, when Docker Hub limits the registry

    def website_tags(self, pages):
        """hub.docker.com answers page n with pages[n], and always names a next one until the last."""
        self.web.releases = self.web.git_tags = ["v1.2.0"]
        self.web.broken = {"registry-1.docker.io": 429}
        answer, self.asked = self.web.answer, []

        def website(url, headers):
            if "hub.docker.com" not in url:
                return answer(url, headers)
            if "/tags/" in url:
                images = [{"os": "linux", "architecture": a} for a in ("amd64", "arm64")]
                return 200, {}, json.dumps({"images": images}).encode()
            self.asked.append(url)
            number = int((re.search(r"[?&]page=(\d+)", url) or [0, 1])[1])
            page = {"results": [{"name": name} for name in pages(number)], "next": None}
            if pages(number + 1) is not None:
                page["next"] = f"{url.split('?')[0]}?page={number + 1}"
            return 200, {}, json.dumps(page).encode()

        self.web.answer = website

    def test_docker_hub_lists_tags_past_its_own_pull_limit(self):
        self.website_tags({1: ["1.2.0"], 2: ["1.4.0"]}.get)
        self.expect(1, "[stale] 1.4.0 is out", staleness=True)
        self.assertEqual(len(self.asked), 2)

    def test_a_tag_list_without_an_end_is_not_a_success(self):
        self.website_tags(lambda number: ["1.2.0"])
        self.expect(2, "COULD NOT CHECK", "more than", staleness=True)

    def test_a_newest_that_is_no_version_is_named(self):
        self.web.releases.append("v1.3.0")
        for newest in ("soon", "1.0.0-rc1", 1.1):
            with self.subTest(newest=newest):
                self.exception(rule="stale", newest=newest)
                with self.assertRaises(SystemExit) as stop:
                    self.expect(1, staleness=True)
                self.assertIn("check-exceptions.yml", str(stop.exception))
                self.assertIn("newest", str(stop.exception))


if __name__ == "__main__":
    unittest.main()
