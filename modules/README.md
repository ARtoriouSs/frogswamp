# modules

Each module does one thing and is switched on in `hosts/frogswamp/default.nix` (`frogswamp.<name>.enable`). Modules take secret **file paths** as options. The host points them at sops secrets, and tests use plain files.

| Module | What it does | Port |
|---|---|---|
| `options.nix` | Shared host settings (`frogswamp.adminUser`, `lan`, `disk`, …) | |
| `base/` | Nix settings, boot, static IP, SSH (keys only), users, firewall, mDNS, Bluetooth, Intel GPU | 22 |
| `tailscale.nix` | Remote access; advertises the LAN to your tailnet | |
| `backup.nix` | Nightly restic to the USB disk + B2; `frogswamp-restore`. Mounts the disk labelled `frogbackup` whenever it is plugged in; publishes the backup state to HA for the dashboard's Backups tile | |
| `services/home-assistant/` | HA container + repo-owned YAML ([README](services/home-assistant/README.md)) | 8123 |
| `services/mqtt.nix` | Mosquitto (localhost) + Zigbee2MQTT. Wi-Fi devices log in on the LAN port as one user per firmware family (`mqtt.lanClients`) | 8080, 1884 |
| `services/jellyfin.nix` | Jellyfin, QuickSync, `/srv/media` folders | 8096 |
| `services/samba.nix` | `media` network share | 445 |
| `services/printing.nix` | CUPS on localhost with an IPP Everywhere queue for the HP Tango X, used by the Telegram bot's `/print`. The queue is made at deploy by asking the printer, so a sleeping printer makes `ensure-printers` fail and retry every 10 min | 631 (localhost) |
| `services/work-calendar/` | Accepted work meetings from a secret calendar link, for HA ([README](services/work-calendar/README.md)) | 8129 (localhost) |
| `services/twinkly/` | Live effects and event animations on the Twinkly string, for HA, and the music feed for its equalizer ([README](services/twinkly/README.md)) | 8133, 8135/udp (localhost) |
| `services/nutrition/` | Meals from the Notion log (written by Claude) for the Wellness charts and Google Health ([README](services/nutrition/README.md)) | 8131 (localhost) |
| `services/car-log/` | The car Maintenance log in Notion for the Maintenance tab: read every 15 min, add and delete from HA ([README](services/car-log/README.md)) | 8134 (localhost) |
| `services/notion-api/` | Notion API calls shared by nutrition-sync and car-log-sync | |
| `services/homepage.nix` | Start page with links and widgets | 8082 |
| `services/monitoring/` | Prometheus (1 year of metrics) with node and systemd exporters, plus memory, CPU and OOM kills per service and container read from cgroups. Grafana shows the "Services", "Node Exporter Full" and "Home" dashboards, all set up from the repo (`dashboards/`). "Home" charts HA states that HA's `prometheus:` integration exposes (its filter in `configuration.yaml` lists them; Prometheus reads them with `prometheus/ha_token`, the token of the non-admin, local-only HA user `prometheus`); login in `grafana/username` and `grafana/password` ([README](services/monitoring/README.md)) | 3000; 9090, 9100, 9558 (localhost) |
| `services/qbittorrent.nix` | Torrent client: sequential downloads, stops seeding at completion | 8090, 51413 |
| `services/arr.nix` | Radarr, Sonarr, Prowlarr, Bazarr | 7878, 8989, 9696, 6767 |
| `services/seerr.nix` | Seerr (Jellyseerr): movie and show requests that go to Radarr and Sonarr. Jellyfin, Radarr and Sonarr are connected once in its setup wizard | 5055 |
| `services/media-provision/` | Sets up the media apps once (create-if-missing); the UIs own the settings after that | |
| `services/acestream/` | Ace Stream engine (`acestream-http-proxy` container), pinned by digest | 6878, 8621 |
| `services/football/` | Phone page: paste an Ace Stream match, play it on the TV through Chromecast or Kodi ([README](services/football/README.md)) | 8093 |
| `services/matter-server/` | Matter Server (`matterjs-server` container) for HA's Matter integration, pinned by digest; WebSocket on localhost only ([README](services/matter-server/README.md)) | 5580 (localhost) |
| `services/ps5-mqtt/` | PS5-MQTT container: wake and rest mode of the PS5 in HA through MQTT discovery, pinned by digest ([README](services/ps5-mqtt/README.md)) | 8645 (not on the LAN) |
| `services/telegram-bot/` | Private Telegram bot: chat with the assistant, `/status`, files into the media inbox, guest approval, failure alerts and an HA watchdog ([README](services/telegram-bot/README.md)) | 8132 (localhost) |
| `services/music-assistant/` | Music Assistant container (`just ma-bump` updates it), pinned by digest: music on the TV and other players, for HA's Music Assistant integration | 8095, 8097 |
| `services/ambilight/` | Not used yet and not finished: a `just ambilight` tool that reads the TV's Ambilight colours for WLED, but our TV's API is closed ([README](services/ambilight/README.md)) | |
| `services/media-notify/` | Notifications about requested, downloading, ready, stuck and missing titles and broken torrents, through HA (every 2 min) | |
| `services/media-janitor/` | Removes finished torrents, deletes watched titles (every 5 min) | |

How the media parts work together: [services/media/README.md](services/media/README.md).

Tests for each module live in `/tests` and run with `just check`.
