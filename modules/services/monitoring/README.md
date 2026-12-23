# Monitoring: Prometheus and Grafana

Grafana on `http://192.168.101.10:3000`, login from `just secret grafana/username` and `just secret grafana/password`. Prometheus listens on localhost only (`:9090`) and keeps 1 year of metrics (`frogswamp.monitoring.retention`).

## What is collected

Every 15 s, from localhost:

| Job | What | From |
|---|---|---|
| `node` | CPU, memory, disks, network, temperatures of the server | node exporter |
| `node` (textfile) | Memory, CPU and OOM kills per service, container and login user: `frogswamp_cgroup_memory_bytes`, `frogswamp_cgroup_cpu_seconds_total`, `frogswamp_cgroup_oom_kills_total` | `cgroup-metrics.service` (`cgroup-metrics.sh`), which reads `/sys/fs/cgroup` every 15 s, because systemd_exporter no longer reports processes. Containers are named from `/run/<name>/ctr-id` |
| `systemd` | Unit states and restart counts | systemd exporter |
| `hass` (every 60 s) | HA states, as `homeassistant_*` metrics with `entity` and `friendly_name` labels | HA's `prometheus:` integration at `/api/prometheus`, with the token of the non-admin, local-only HA user `prometheus` (sops `prometheus/ha_token`) |

HA sends only what its filter lets through: `prometheus: filter:` in `home-assistant/config/configuration.yaml` (domains, entity globs and single entities). An HA entity that isn't in the filter has no metric.

## Dashboards

All three come from the repo, and edits in the UI aren't kept (`allowUiUpdates = false`). Change the Nix files and deploy.

| Dashboard | File | What |
|---|---|---|
| Services (the home page) | `dashboards/services.nix` | Failed units, restarts, OOM kills, memory available, memory (top 15) and CPU (top 10) by service and container |
| Node Exporter Full | downloaded from grafana.com (dashboard 1860, revision 46, pinned by hash) | The server's hardware |
| Home | `dashboards/home.nix` | HA: room temperatures, targets, heating hours, humidity, windows, fridge and freezer, power and cost by device, server power, Speedtest, qBittorrent, who is home, blinds, offline today, batteries, assistant tokens |

`dashboards/panels.nix` has the small builders the dashboards share (`pos`, `query`, `instant`, timeseries and stat panels, thresholds).

## Adding an HA chart to Home

1. Add the entity to HA's `prometheus:` filter, unless a glob already covers it, and deploy. After a minute, the metric shows in Grafana's Explore: `homeassistant_<domain or unit>{entity="sensor.x"}` (for example `homeassistant_sensor_temperature_celsius`, `homeassistant_binary_sensor_state`).
2. Add a panel to `dashboards/home.nix`: the `ha` helper builds the selector (`ha "sensor_temperature_celsius" (entity "sensor.x")`, `entities "regex"` for several).
3. `just check`, then `just deploy`.

Queries use entity ids. **When an HA entity is renamed, change its query here and the filter in `configuration.yaml`**, or its panel goes empty. History under the old id stays in Prometheus but isn't joined to the new one.

## When something is wrong

- A Home panel is empty: check the entity is in the filter, then `curl -s -H "Authorization: Bearer $(just secret home_assistant/api_token)" http://192.168.101.10:8123/api/prometheus | grep <entity>`.
- Prometheus targets: `ssh -L 9090:localhost:9090 pupsich@192.168.101.10`, then http://localhost:9090/targets.
- Logs: `journalctl -u prometheus`, `journalctl -u grafana`, `journalctl -u cgroup-metrics`.
