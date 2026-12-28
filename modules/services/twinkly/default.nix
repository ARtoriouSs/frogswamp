{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.frogswamp.twinkly;
  musicPort = 8135;
  musicState = "/var/lib/music-feed";
  uid = 8096;
in
{
  options.frogswamp.twinkly = {
    enable = lib.mkEnableOption "live effects on the Twinkly string, controlled by Home Assistant";
    host = lib.mkOption {
      type = lib.types.str;
      default = "192.168.101.143";
      description = "The string's IP, a DHCP reservation (README)";
    };
    port = lib.mkOption {
      type = lib.types.port;
      default = 8133;
      description = "HTTP API on localhost for HA (packages/twinkly.yaml)";
    };
    music = {
      enable = lib.mkEnableOption "the spectrum and beats of Music Assistant's music for the equalizer";
      delayMs = lib.mkOption {
        type = lib.types.int;
        default = 0;
        description = "Moves the tree against the sound, higher makes the tree later. May be negative";
      };
    };
  };

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = cfg.music.enable -> config.frogswamp.musicAssistant.enable;
        message = "frogswamp.twinkly.music needs frogswamp.musicAssistant";
      }
    ];

    users = lib.mkIf cfg.music.enable {
      users.music-feed = {
        inherit uid;
        isSystemUser = true;
        group = "music-feed";
      };
      groups.music-feed.gid = uid;
    };

    # Music Assistant's own image, so its client library always matches the server (music_feed/music_feed.py)
    virtualisation.oci-containers = lib.mkIf cfg.music.enable {
      backend = "podman";
      containers.music-feed = {
        inherit (config.frogswamp.musicAssistant) image autoStart;
        entrypoint = "/app/venv/bin/python";
        cmd = [
          "/feed/music_feed.py"
          "--state-dir"
          "/data"
          "--port"
          (toString musicPort)
          "--delay-ms"
          (toString cfg.music.delayMs)
        ];
        environment.PYTHONDONTWRITEBYTECODE = "1";
        volumes = [
          "${./music_feed}:/feed:ro"
          "${musicState}:/data"
        ];
        extraOptions = [
          "--network=host"
          "--user=${toString uid}:${toString uid}"
          "--cap-drop=ALL"
          "--security-opt=no-new-privileges"
        ];
      };
    };

    systemd = {
      tmpfiles.settings = lib.mkIf cfg.music.enable {
        "10-music-feed".${musicState}.d = {
          mode = "0700";
          user = "music-feed";
          group = "music-feed";
        };
      };

      services.podman-music-feed = lib.mkIf cfg.music.enable {
        after = [ "podman-music-assistant.service" ];
      };

      services.twinkly-stream = {
        description = "Live effects on the Twinkly string";
        wantedBy = [ "multi-user.target" ];
        wants = [ "network-online.target" ];
        after = [ "network-online.target" ];
        serviceConfig = {
          ExecStart = lib.escapeShellArgs [
            "${pkgs.python3}/bin/python3"
            "${./twinkly_stream.py}"
            "--host"
            cfg.host
            "--port"
            (toString cfg.port)
            "--music-port"
            (toString musicPort)
            "--state-dir"
            "%S/twinkly-stream"
          ];
          Restart = "always";
          RestartSec = 10;
          DynamicUser = true;
          StateDirectory = "twinkly-stream";
          CapabilityBoundingSet = "";
          NoNewPrivileges = true;
          PrivateDevices = true;
          ProtectHome = true;
          ProtectKernelTunables = true;
          ProtectControlGroups = true;
          RestrictAddressFamilies = [
            "AF_INET"
            "AF_INET6"
          ];
        };
      };
    };
  };
}
