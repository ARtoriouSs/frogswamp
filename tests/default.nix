{
  pkgs,
  self,
  inputs,
}:
let
  call = file: import file { inherit pkgs self inputs; };
in
{
  test-check-secrets = call ./check-secrets.nix;
  test-base = call ./base.nix;
  eval = call ./eval.nix;
  test-mqtt = call ./mqtt.nix;
  test-home-assistant = call ./home-assistant.nix;
  test-cubematrix-presets = call ./cubematrix-presets.nix;
  test-ha-no-device-ids = call ./ha-no-device-ids.nix;
  test-ha-custom-sentences = call ./ha-custom-sentences.nix;
  test-jellyfin = call ./jellyfin.nix;
  test-qbittorrent = call ./qbittorrent.nix;
  test-arr = call ./arr.nix;
  test-media-provision = call ./media-provision.nix;
  test-media-janitor = call ./media-janitor.nix;
  test-work-calendar = call ./work-calendar.nix;
  test-work-calendar-service = call ./work-calendar-service.nix;
  test-nutrition = call ./nutrition.nix;
  test-nutrition-service = call ./nutrition-service.nix;
  test-car-log = call ./car-log.nix;
  test-car-log-service = call ./car-log-service.nix;
  test-wellness-charts = call ./wellness-charts.nix;
  test-car-log-card = call ./car-log-card.nix;
  test-football-unit = call ./football-unit.nix;
  test-voice-bridge-unit = call ./voice-bridge-unit.nix;
  test-voice = call ./voice.nix;
  test-voice-integration = call ./voice-integration.nix;
  test-football = call ./football.nix;
  test-samba = call ./samba.nix;
  test-homepage = call ./homepage.nix;
  test-backup = call ./backup.nix;
}
