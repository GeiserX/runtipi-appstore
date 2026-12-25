GenieACS is the most popular open-source TR-069 (CWMP) auto-configuration server. Manage routers, ONTs, and IoT devices remotely: firmware upgrades, configuration changes, monitoring, and diagnostics. Includes a modern web UI, NBI API, and MongoDB backend. The original and most popular container image with 270K+ Docker pulls.

## Updating from 1.2.16.0

This update also moves the database from MongoDB 8.0 to 9.0. MongoDB 9.0 opens your data as it is, so you do not have to do anything. Keep the backup switch on when you update.

You can finish the database upgrade later, once you have checked that your devices are all there. This is optional, and after it only a backup brings you back to 8.0:

`docker exec genieacs-mongo mongosh --quiet --eval 'db.adminCommand({setFeatureCompatibilityVersion: "9.0", confirm: true})'`

MongoDB 8.0 and later do not run on Linux kernels from 6.19 to 7.0.13. If the database does not start there, update the kernel to 7.0.14 or newer.
