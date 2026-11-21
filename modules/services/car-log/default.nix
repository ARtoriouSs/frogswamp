{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.frogswamp.carLog;
  uid = 8132;
  python = pkgs.python3.withPackages (ps: [ ps.tzdata ]);
  src = pkgs.runCommand "car-log-sync-src" { } ''
    mkdir $out
    cp ${./car_log_sync.py} $out/car_log_sync.py
    cp ${./car_log_core.py} $out/car_log_core.py
    cp ${../notion-api/notion_api.py} $out/notion_api.py
  '';
in
{
  options.frogswamp.carLog = {
    enable = lib.mkEnableOption "the car Maintenance log from Notion for HA, see modules/services/car-log";
    port = lib.mkOption {
      type = lib.types.port;
      default = 8132;
    };
    interval = lib.mkOption {
      type = lib.types.ints.positive;
      default = 900;
      description = "Seconds between Notion reads";
    };
    notionTokenFile = lib.mkOption {
      type = lib.types.str;
      description = "Notion internal integration token";
    };
    notionSourceFile = lib.mkOption {
      type = lib.types.str;
      description = "Data source id of the Maintenance log database";
    };
    # Only the VM test points this at a fake
    notionUrl = lib.mkOption {
      type = lib.types.str;
      default = "https://api.notion.com";
    };
  };

  config = lib.mkIf cfg.enable {
    users.users.car-log-sync = {
      inherit uid;
      isSystemUser = true;
      group = "car-log-sync";
    };
    users.groups.car-log-sync.gid = uid;

    systemd.services.car-log-sync = {
      description = "Car Maintenance log from Notion for Home Assistant";
      wantedBy = [ "multi-user.target" ];
      wants = [ "network-online.target" ];
      after = [ "network-online.target" ];
      serviceConfig = {
        ExecStart = lib.escapeShellArgs [
          "${python}/bin/python3"
          "${src}/car_log_sync.py"
          "--credentials"
          "%d"
          "--state-dir"
          "/var/lib/car-log-sync"
          "--port"
          (toString cfg.port)
          "--timezone"
          config.time.timeZone
          "--interval"
          (toString cfg.interval)
          "--notion-url"
          cfg.notionUrl
        ];
        LoadCredential = [
          "notion_token:${cfg.notionTokenFile}"
          "notion_source:${cfg.notionSourceFile}"
        ];
        User = "car-log-sync";
        Group = "car-log-sync";
        StateDirectory = "car-log-sync";
        Restart = "always";
        RestartSec = 30;
        CapabilityBoundingSet = "";
        NoNewPrivileges = true;
        PrivateDevices = true;
        PrivateTmp = true;
        ProtectHome = true;
        ProtectSystem = "strict";
        ProtectKernelTunables = true;
        ProtectControlGroups = true;
        RestrictAddressFamilies = [
          "AF_INET"
          "AF_INET6"
        ];
      };
    };
  };
}
