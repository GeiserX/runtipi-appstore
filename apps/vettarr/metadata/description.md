Someone at home asks for a film or a series in Seerr. vettarr looks the title up and checks it against the rules of your household: the age rating in your country, the genres and the keywords. Then it approves the request, declines it, or asks you first. It always shows the reason. The children's accounts can have stricter rules than the adults'.

Shadow mode decides and records without acting, so you can watch it before you trust it. The web UI has an Inbox, a one-at-a-time Review for keys or swipes, Policy, Setup and Stats, and it works from a phone. A Telegram bot can send you each request that needs you.

## What it does not do

- It does not hide titles in Seerr or Jellyfin. For what each person can watch, use Jellyfin's own parental controls.
- It does not check titles added directly in Radarr or Sonarr.
- It never sees a request that Seerr approves by itself. Take the Auto-Approve permissions away from the accounts vettarr should decide for.

## First use

The first start writes `config.yaml` from the shipped example into the app's data folder, under `data/app/`. That example runs the web UI and the policy in shadow mode. It reads no requests until you connect Seerr.

1. Set a password first. Until you do, anyone who reaches the app's port can approve and decline. This prints the line for it without echoing the password or leaving it in the shell history:

   `read -rs P && printf '%s\n' "$P" | docker exec -i vettarr vettarr web hash-password; unset P`

   Paste the line into the app's **Web password hash** setting and save it. In `config.yaml`, uncomment `auth:` and its `password_hash` line under `web:`. Restart the app and open it. Go on only when it asks for the password.

2. Connect Seerr. Set **Seerr API key** and **TMDB API key** in the app's settings. In `config.yaml`, replace `sources: []` with this:

   ```yaml
   sources:
     - {key: requests, kind: seerr}
   ```

   Under `integrations:`, set `enabled: true` for `seerr` and `tmdb`, and set the `url` of your Seerr.

3. Write your rules, in `config.yaml` or on the Policy page. The project has [a complete example with stricter rules for children](https://github.com/GeiserX/vettarr#rules-for-seerr-requests).

4. Restart the app to apply the settings, then check the file:

   `docker exec vettarr vettarr config check /data/config.yaml`

5. Read the decisions for a few days. When you agree with them, change `auto_approve: shadow` to `auto_approve: on` and restart the app. It reads the file only when it starts.

vettarr reads the pending requests every five minutes. The app settings hold the common secrets, which the file reads as `${VAR}`. Settings from an older version keep working.

The parents-guide checks use IMDb's undocumented website API, which IMDb's terms do not allow for automated use. Use them on a private, single-user instance at your own risk, or set `enabled: false` under `imdb_guide:`. The age ratings from TMDB are the licensed alternative.

Configuration reference: https://github.com/GeiserX/vettarr/blob/main/docs/CONFIG.md
