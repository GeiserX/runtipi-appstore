Automated music discovery and download via Telegram bot. Resolves metadata from Spotify, searches and downloads FLAC from Soulseek (via slskd), and organizes your library. Features auto-mode for hands-free operation, configurable search filters, and smart file naming.

The bot reads the finished downloads of slskd from its own data folder, under `data/downloads/`, and writes your library to `data/music/`. The image exists for amd64 only.

## Updating from 0.8.2

- **Allowed Telegram User IDs** is now required. The new version refuses everybody when the list is empty. If the field is empty, fill it in and save before you update. Otherwise Runtipi stops the update and names the field.
- The bot can now write to the downloads folder. It deletes the files it downloaded and you rejected, or that failed its check for real lossless audio.
- The project can also delete every other old file in the downloads folder. That is off here. **Delete leftover downloads after (hours)** turns it on. Do that only if nothing but the bot uses the folder.
- The bot keeps its history in a new folder, `data/bot/`.
