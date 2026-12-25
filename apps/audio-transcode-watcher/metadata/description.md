Keeps one music library in several formats. Drop a FLAC into the source folder and ALAC, MP3, AAC and Opus copies appear in their own folders. It watches for new, changed, renamed and deleted files, keeps tags and cover art, fetches synced lyrics online, writes atomically and removes copies whose source is gone.

## First use

The first start writes `config.yaml` into the app's data folder, under `data/config/`, and creates these folders under `data/music/`:

| Folder | What it holds |
|--------|---------------|
| `flac` | Your originals. Put your music here. |
| `alac` | ALAC copies |
| `mp3` | MP3 copies at 256k |
| `aac` | AAC copies at 256k |
| `opus` | Opus copies at 128k |

To change the formats, bitrates or folders, edit `config.yaml` and restart the app. The app never overwrites your file.

A lossy source (MP3, AAC, Ogg, Opus or WMA) is copied unchanged into the lossless folders. A source that does not decode cleanly gets no copy, and the log says so.

The image exists for amd64 only.

Configuration reference: https://github.com/GeiserX/audio-transcode-watcher/blob/main/docs/configuration.md
