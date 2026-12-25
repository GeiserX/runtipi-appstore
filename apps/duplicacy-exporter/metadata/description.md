Real-time Prometheus exporter for Duplicacy backups with live speed, progress, and completion metrics. This app follows the log of your Duplicacy container through the Docker socket. Use it for Grafana dashboards that watch your backup health.

## Settings

- **Docker Container Name** is the container whose log the exporter reads.
- **Machine name** is the machine label on every backup metric. Set it unless your logs carry `DUPLICACY_META machine=...` lines. Backup metrics are dropped until a machine is known.
- **Snapshot ID** is only for a plain `duplicacy backup` log, which does not name its snapshot.

Prometheus reads the metrics at `http://<your server>:<app port>/metrics`. The last values are kept in the app's data folder, so they survive a restart or an update.
