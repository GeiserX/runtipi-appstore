## CashPilotClub

CashPilotClub runs passive income services on your own server and shows what they earn in one web dashboard. It covers bandwidth sharing, DePIN, storage and GPU compute. You start a service from the catalog with a guided setup, so you write no compose file for it. Balances are read into an earnings history, and one dashboard can manage several servers.

CashPilot is now CashPilotClub. Only the name changed: the app id, the containers and the data stay the same.

### First run

1. Open the app and go to the logs of the `cashpilot-ui` container in Runtipi.
2. Copy the setup token from the line that starts with `FIRST-RUN SETUP`.
3. Enter it on the welcome page to create the owner account. Then follow the setup wizard.

### Security

The app runs four containers:

- `cashpilot-ui` is the dashboard.
- `cashpilot-worker` starts and stops the earning services.
- `cashpilot-socket-proxy` mounts the Docker socket read-only and filters the worker's Docker calls. It refuses requests such as a privileged container or a bind of the host's root folder.
- `cashpilot-migrate` labels older containers and volumes before the proxy starts. It sleeps with the Docker socket still mounted because Runtipi treats an exited service as a stopped app. It runs with no network or added capabilities. Its state lives in a named volume; on the first update from 3.0.0 it copies any old state from `data/migrate` into that volume once so an unfinished migration still completes, after which `data/migrate` can be deleted. A large volume copy can exceed Runtipi's default 5-minute start timeout; raise Runtipi's event timeout beforehand or let Runtipi sync the running state once Compose finishes.

The earning containers are fenced off your LAN, this server and your tailnet by default. An install from before 3.0 keeps its earners where they are until you turn isolation on from the Fleet page.

The dashboard can command the worker, so keep it on your LAN or VPN. This app does not offer Runtipi's expose switch for that reason. Open the dashboard at your server's address on the app port.

Did you open the dashboard through a Runtipi domain before you updated from 1.x? That domain no longer works. Turn on **Open port** in the app's settings, then open the dashboard on the app port.

The worker and the dashboard keep separate data folders on purpose. The dashboard's folder holds the encrypted credential store and its key, and the worker never sees it. Back up `data/ui/.fernet_key` in the app's data folder: without it the stored credentials cannot be decrypted.

### Updating from 3.2.1

3.6.0 moves the socket proxy to sockguard 3.0.0. If you set `CASHPILOT_PROXY_BIND_MOUNTS`, write each path exactly, with no trailing slash, `//`, `.` or `..`: `/mnt/storj/identity`, not `/mnt/storj/identity/`. The proxy refuses to start on any other spelling.

### Links

- Documentation: https://geiserx.github.io/CashPilot/
- Isolation: https://geiserx.github.io/CashPilot/isolation/
- Source: https://github.com/GeiserX/CashPilot
