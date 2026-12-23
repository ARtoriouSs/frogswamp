{ config, lib, ... }:
let
  cfg = config.frogswamp.seerr;
in
{
  options.frogswamp.seerr = {
    enable = lib.mkEnableOption "Seerr (Jellyseerr), movie and show requests for Radarr and Sonarr";
    port = lib.mkOption {
      type = lib.types.port;
      default = 5055;
      readOnly = true;
    };
  };

  # Jellyfin, Radarr and Sonarr are connected once in its setup wizard, the settings live in its state
  config = lib.mkIf cfg.enable {
    services.seerr = {
      enable = true;
      openFirewall = true;
      inherit (cfg) port;
    };
  };
}
