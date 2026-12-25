Automatically sync Jellyfin user access with Telegram channel membership. When members leave your Telegram channel, their Jellyfin accounts are auto-disabled. Features configurable sync intervals and a threshold to prevent accidental mass-disabling.

## Before the first start

The app needs two files in its data folder, under `data/`: a Telegram session (`session_name.session`) and a database that links Telegram ids to Jellyfin users (`jellyfin_users.db`). Without them the app cannot sync.

Create the session in the app's data folder, the one that holds `data/`. This asks for your API id, your API hash, your phone number and the code Telegram sends you:

`docker run -it --rm -v "$PWD/data:/app/data" drumsergio/jellytelegram-sync:0.0.10 python -c 'from telethon.sync import TelegramClient; TelegramClient("/app/data/session_name", int(input("API id: ")), input("API hash: ")).start()'`

For the database, follow "SQLite Database" in the [version 1.0.0 guide](https://github.com/GeiserX/jellyfin-telegram-channel-sync/tree/v1.0.0#database-and-session-setup). Do not use the session command of that guide: it does not work as written.

If the channel returns fewer than 100 members, the app skips that sync, so that a Telegram error does not disable everybody.

## Why this app stays on 0.0.10

Newer releases of the project log in to Telegram as a bot. They need a bot token, the owner's Telegram id and a login typed by hand in a terminal. Runtipi cannot do that login during an update, and the app would stop working. So the store keeps the last version that runs with your current settings. To move to a newer release, follow the [project's documentation](https://github.com/GeiserX/jellyfin-telegram-channel-sync).

The image exists for amd64 only.
