{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.frogswamp.mediaJanitor;
  arr = config.frogswamp.arr;
  settings = pkgs.writeText "media-janitor.json" (
    builtins.toJSON (
      {
        watched_after_h = cfg.watchedAfterHours;
        qbittorrent = {
          url = "http://127.0.0.1:8090";
          username = config.frogswamp.adminUser;
          password_file = cfg.qbittorrentPasswordFile;
        };
        jellyfin = {
          url = "http://127.0.0.1:8096";
          key_file = cfg.jellyfinApiKeyFile;
        };
        radarr = {
          url = "http://127.0.0.1:${toString arr.ports.radarr}/api/v3";
          key_file = arr.apiKeyFiles.radarr;
        };
        sonarr = {
          url = "http://127.0.0.1:${toString arr.ports.sonarr}/api/v3";
          key_file = arr.apiKeyFiles.sonarr;
        };
        start_timeout_min = cfg.startTimeoutMinutes;
        stall_timeout_h = cfg.stallTimeoutHours;
        state_file = "/var/lib/media-janitor/progress.json";
      }
      // lib.optionalAttrs (cfg.haTokenFile != null) {
        ha = {
          url = "http://127.0.0.1:8123";
          token_file = cfg.haTokenFile;
        };
      }
    )
  );
in
{
  options.frogswamp.mediaJanitor = {
    enable = lib.mkEnableOption "watched-media cleanup";
    dryRun = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Only log what would be deleted";
    };
    watchedAfterHours = lib.mkOption {
      type = lib.types.int;
      default = 48;
    };
    startTimeoutMinutes = lib.mkOption {
      type = lib.types.int;
      default = 5;
      description = "A download with no data after this many active minutes is replaced by the next release";
    };
    stallTimeoutHours = lib.mkOption {
      type = lib.types.int;
      default = 2;
      description = "A started download with no new data for this many hours is replaced";
    };
    haTokenFile = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "HA long-lived token, for the Download replaced notification";
    };
    qbittorrentPasswordFile = lib.mkOption { type = lib.types.str; };
    jellyfinApiKeyFile = lib.mkOption { type = lib.types.str; };
  };

  config = lib.mkIf cfg.enable {
    systemd.services.media-janitor = {
      description = "Remove finished torrents, delete watched titles, replace dead downloads";
      after = [
        "qbittorrent.service"
        "jellyfin.service"
        "radarr.service"
        "sonarr.service"
      ];
      serviceConfig = {
        Type = "oneshot";
        # the progress of unfinished downloads between runs
        StateDirectory = "media-janitor";
        # root: it must stat media files and read the API key files
        ExecStart = "${pkgs.python3}/bin/python3 ${./janitor.py} --config ${settings}${lib.optionalString cfg.dryRun " --dry-run"}";
      };
    };
    systemd.timers.media-janitor = {
      wantedBy = [ "timers.target" ];
      timerConfig = {
        # often, so a finished title shows only once in Jellyfin after a few minutes
        OnCalendar = "*:0/5";
        Persistent = true;
      };
    };
  };
}
