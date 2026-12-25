Pumperly shows fuel prices and EV charging stations on a map, in most of Europe, Turkey, Argentina, Mexico, Australia and Taiwan. It downloads the prices from public sources by itself. Connect your own Valhalla and Photon servers and it also plans routes and finds the cheapest stop along the way.

## What works without extra servers

The map, the fuel prices and the station details work as soon as the first download ends. Two features need a server of your own, because their data is too big to ship with the app:

- **Route planning** needs [Valhalla](https://geiserx.github.io/Pumperly/configuration/routing-valhalla/). Set **Valhalla URL**.
- **Address search** needs [Photon](https://geiserx.github.io/Pumperly/configuration/geocoding-photon/). Set **Photon URL**.

Leave a field empty and that feature stays off.

Two sources need a free API key: [Tankerkoenig](https://creativecommons.tankerkoenig.de) for fuel prices in Germany, and [Open Charge Map](https://openchargemap.org) for EV chargers in most countries.

The app runs on amd64 only, because its PostGIS database image has no arm64 build.
