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

  toFile = name: file: pkgs.writeText name (builtins.toJSON (import file { inherit lib; }));
  servicesDashboard = toFile "services.json" ./dashboards/services.nix;

  dashboards = pkgs.linkFarm "grafana-dashboards" (
    {
      "node-exporter-full.json" = nodeDashboard;
      "services.json" = servicesDashboard;
    }
    // lib.optionalAttrs (cfg.haTokenFile != null) {
      "home.json" = toFile "home.json" ./dashboards/home.nix;
    }
  );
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
    haTokenFile = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "Runtime path of an HA long-lived token, readable by the prometheus user; when set, HA states feed the Home dashboard";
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
          ]
        ++ lib.optional (cfg.haTokenFile != null) {
          job_name = "hass";
          scrape_interval = "60s";
          metrics_path = "/api/prometheus";
          authorization.credentials_file = cfg.haTokenFile;
          static_configs = [ { targets = [ "127.0.0.1:8123" ]; } ];
        };
      # the HA token file exists only on the server, not in the build sandbox
      checkConfig = "syntax-only";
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
