{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.frogswamp.mediaNotify;
  arr = config.frogswamp.arr;
  settings = pkgs.writeText "media-notify.json" (
    builtins.toJSON {
      radarr = "http://127.0.0.1:${toString arr.ports.radarr}/api/v3";
      sonarr = "http://127.0.0.1:${toString arr.ports.sonarr}/api/v3";
      seerr = "http://127.0.0.1:${toString config.frogswamp.seerr.port}/api/v1";
      qbittorrent = "http://127.0.0.1:8090";
      qbittorrent_user = config.frogswamp.adminUser;
      ha = "http://127.0.0.1:8123";
      state_file = "/var/lib/media-notify/state.json";
    }
  );
in
{
  options.frogswamp.mediaNotify = {
    enable = lib.mkEnableOption "notifications about requested, downloading, ready, stuck and missing titles";
    haTokenFile = lib.mkOption { type = lib.types.str; };
    seerrApiKeyFile = lib.mkOption { type = lib.types.str; };
    qbittorrentPasswordFile = lib.mkOption { type = lib.types.str; };
  };

  config = lib.mkIf cfg.enable {
    systemd.services.media-notify = {
      description = "Notifications about movies and shows from Radarr, Sonarr, Seerr and qBittorrent";
      after = [
        "radarr.service"
        "sonarr.service"
        "seerr.service"
        "qbittorrent.service"
      ];
      serviceConfig = {
        Type = "oneshot";
        DynamicUser = true;
        StateDirectory = "media-notify";
        LoadCredential = [
          "radarr:${arr.apiKeyFiles.radarr}"
          "sonarr:${arr.apiKeyFiles.sonarr}"
          "seerr:${cfg.seerrApiKeyFile}"
          "qbittorrent:${cfg.qbittorrentPasswordFile}"
          "ha:${cfg.haTokenFile}"
        ];
        ExecStart = "${pkgs.python3}/bin/python3 -I ${./media_notify.py} --config ${settings}";
        TimeoutStartSec = "5min";
        ProtectHome = true;
        NoNewPrivileges = true;
        IPAddressDeny = "any";
        IPAddressAllow = "localhost";
      };
    };
    systemd.timers.media-notify = {
      wantedBy = [ "timers.target" ];
      timerConfig.OnCalendar = "*:0/2";
    };
  };
}
