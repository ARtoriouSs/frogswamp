{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.frogswamp.monitoring;
  exporters = config.services.prometheus.exporters;

  # "Node Exporter Full" from grafana.com: CPU, memory, disks, network, temperatures
  nodeDashboard = pkgs.fetchurl {
    name = "node-exporter-full.json";
    url = "https://grafana.com/api/dashboards/1860/revisions/46/download";
    hash = "sha256-5Y3cXcU11MkB+U2pZIvD49Wue2946Y4YW86LKJlhzqM=";
  };

  timeseries =
    {
      id,
      title,
      unit,
      expr,
      legend,
      y,
      x ? 0,
      w ? 12,
    }:
    {
      inherit id title;
      type = "timeseries";
      gridPos = {
        h = 9;
        inherit w x y;
      };
      fieldConfig.defaults = {
        inherit unit;
        custom.fillOpacity = 10;
      };
      options = {
        legend = {
          displayMode = "table";
          placement = "right";
          calcs = [
            "max"
            "lastNotNull"
          ];
          sortBy = "Max";
          sortDesc = true;
        };
        tooltip = {
          mode = "multi";
          sort = "desc";
        };
      };
      targets = [
        {
          refId = "A";
          inherit expr;
          legendFormat = legend;
        }
      ];
    };

  stat =
    {
      id,
      title,
      expr,
      x,
      unit ? "none",
      # a count: green at 0, red from `red` on
      red ? 1,
      steps ? [
        {
          color = "green";
          value = null;
        }
        {
          color = "red";
          value = red;
        }
      ],
    }:
    {
      inherit id title;
      type = "stat";
      gridPos = {
        h = 4;
        w = 6;
        inherit x;
        y = 0;
      };
      fieldConfig.defaults = {
        inherit unit;
        thresholds = {
          mode = "absolute";
          inherit steps;
        };
      };
      targets = [
        {
          refId = "A";
          inherit expr;
        }
      ];
    };

  # Per unit, so a memory spike (like a nix build before an OOM kill) shows who caused it
  servicesDashboard = pkgs.writeText "services.json" (
    builtins.toJSON {
      uid = "frogswamp-services";
      title = "Services";
      tags = [ "frogswamp" ];
      timezone = "browser";
      refresh = "1m";
      time = {
        from = "now-24h";
        to = "now";
      };
      schemaVersion = 39;
      panels = [
        (stat {
          id = 1;
          title = "Failed units";
          expr = ''count(systemd_unit_state{state="failed"} == 1) or vector(0)'';
          x = 0;
        })
        (stat {
          id = 2;
          title = "OOM kills (24 h)";
          expr = "round(increase(node_vmstat_oom_kill[24h]))";
          x = 6;
        })
        (stat {
          id = 3;
          title = "Service restarts (24 h)";
          expr = "round(sum(increase(systemd_service_restart_total[24h]))) or vector(0)";
          x = 12;
          red = 5;
        })
        (stat {
          id = 4;
          title = "Memory available";
          expr = "node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes * 100";
          x = 18;
          unit = "percent";
          steps = [
            {
              color = "red";
              value = null;
            }
            {
              color = "orange";
              value = 10;
            }
            {
              color = "green";
              value = 25;
            }
          ];
        })
        # anon only: page cache (type="file") is given back when memory runs low
        (timeseries {
          id = 5;
          title = "Memory by service (top 15)";
          unit = "bytes";
          expr = ''topk(15, frogswamp_cgroup_memory_bytes{type="anon"})'';
          legend = "{{name}}";
          y = 4;
          w = 24;
        })
        (timeseries {
          id = 6;
          title = "CPU by service (top 10)";
          unit = "percentunit";
          expr = "topk(10, rate(frogswamp_cgroup_cpu_seconds_total[$__rate_interval]))";
          legend = "{{name}}";
          y = 13;
          w = 24;
        })
        (timeseries {
          id = 9;
          title = "OOM kills by service";
          unit = "none";
          expr = "increase(frogswamp_cgroup_oom_kills_total[$__rate_interval]) > 0";
          legend = "{{name}}";
          y = 31;
          w = 24;
        })
        (timeseries {
          id = 7;
          title = "Failed units";
          unit = "none";
          expr = ''systemd_unit_state{state="failed"} == 1'';
          legend = "{{name}}";
          y = 22;
        })
        (timeseries {
          id = 8;
          title = "Service restarts";
          unit = "none";
          expr = "increase(systemd_service_restart_total[$__rate_interval]) > 0";
          legend = "{{name}}";
          y = 22;
          x = 12;
        })
      ];
    }
  );

  dashboards = pkgs.linkFarm "grafana-dashboards" {
    "node-exporter-full.json" = nodeDashboard;
    "services.json" = servicesDashboard;
  };
in
{
  options.frogswamp.monitoring = {
    enable = lib.mkEnableOption "Prometheus and Grafana for server metrics";
    port = lib.mkOption {
      type = lib.types.port;
      default = 3000;
      description = "Grafana web UI port on the LAN";
    };
    retention = lib.mkOption {
      type = lib.types.str;
      default = "365d";
      description = "How long Prometheus keeps metrics";
    };
    adminUserFile = lib.mkOption {
      type = lib.types.str;
      description = "Runtime path of the Grafana admin login, readable by the grafana user";
    };
    adminPasswordFile = lib.mkOption {
      type = lib.types.str;
      description = "Runtime path of the Grafana admin password, readable by the grafana user";
    };
    secretKeyFile = lib.mkOption {
      type = lib.types.str;
      description = "Runtime path of Grafana's secret_key, readable by the grafana user";
    };
  };

  config = lib.mkIf cfg.enable {
    services.prometheus = {
      enable = true;
      listenAddress = "127.0.0.1";
      port = 9090;
      retentionTime = cfg.retention;
      globalConfig.scrape_interval = "15s";

      exporters = {
        node = {
          enable = true;
          listenAddress = "127.0.0.1";
          extraFlags = [ "--collector.textfile.directory=/run/cgroup-metrics" ];
        };
        systemd = {
          enable = true;
          listenAddress = "127.0.0.1";
          extraFlags = [ "--systemd.collector.enable-restart-count" ];
        };
      };

      scrapeConfigs =
        map
          (job: {
            job_name = job;
            static_configs = [
              {
                targets = [ "127.0.0.1:${toString exporters.${job}.port}" ];
                labels.instance = config.networking.hostName;
              }
            ];
          })
          [
            "node"
            "systemd"
          ];
    };

    services.grafana = {
      enable = true;
      settings = {
        server = {
          http_addr = "0.0.0.0";
          http_port = cfg.port;
        };
        security = {
          admin_user = "$__file{${cfg.adminUserFile}}";
          admin_password = "$__file{${cfg.adminPasswordFile}}";
          secret_key = "$__file{${cfg.secretKeyFile}}";
        };
        analytics = {
          reporting_enabled = false;
          check_for_updates = false;
          check_for_plugin_updates = false;
          feedback_links_enabled = false;
        };
        # no Loki, Pyroscope and other app plugins downloaded on start
        plugins.preinstall_disabled = true;
        users.default_theme = "dark";
        dashboards.default_home_dashboard_path = "${servicesDashboard}";
      };
      provision = {
        enable = true;
        datasources.settings.datasources = [
          {
            name = "Prometheus";
            uid = "prometheus";
            type = "prometheus";
            url = "http://127.0.0.1:${toString config.services.prometheus.port}";
            isDefault = true;
            editable = false;
          }
        ];
        dashboards.settings.providers = [
          {
            name = "frogswamp";
            # dashboards come from the repo, edits in the UI are not kept
            allowUiUpdates = false;
            options.path = dashboards;
          }
        ];
      };
    };

    systemd.services.cgroup-metrics = {
      description = "Memory, CPU and OOM kills per service for Prometheus";
      wantedBy = [ "multi-user.target" ];
      serviceConfig = {
        ExecStart = "${
          pkgs.writeShellApplication {
            name = "cgroup-metrics";
            runtimeInputs = [
              pkgs.coreutils
              pkgs.gawk
            ];
            text = builtins.readFile ./cgroup-metrics.sh;
          }
        }/bin/cgroup-metrics /run/cgroup-metrics/cgroups.prom 15";
        RuntimeDirectory = "cgroup-metrics";
        RuntimeDirectoryMode = "0755";
        Restart = "always";
        # root only to read /run/<container>/ctr-id, otherwise read-only
        ProtectSystem = "strict";
        ProtectHome = true;
        PrivateNetwork = true;
        NoNewPrivileges = true;
        CapabilityBoundingSet = "";
      };
    };

    networking.firewall.allowedTCPPorts = [ cfg.port ];
  };
}
