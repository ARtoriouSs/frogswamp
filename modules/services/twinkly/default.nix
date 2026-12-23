{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.frogswamp.twinkly;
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
  };

  config = lib.mkIf cfg.enable {
    systemd.services.twinkly-stream = {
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
}
