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
  test-ha-no-device-ids = call ./ha-no-device-ids.nix;
  test-ha-coffee-drinks = call ./ha-coffee-drinks.nix;
  test-ha-blind-slats = call ./ha-blind-slats.nix;
  test-ha-shower = call ./ha-shower.nix;
  test-ha-tv-library = call ./ha-tv-library.nix;
  test-ha-seerr = call ./ha-seerr.nix;
  test-ha-custom-sentences = call ./ha-custom-sentences.nix;
  test-jellyfin = call ./jellyfin.nix;
  test-qbittorrent = call ./qbittorrent.nix;
  test-arr = call ./arr.nix;
  test-seerr = call ./seerr.nix;
  test-media-provision = call ./media-provision.nix;
  test-media-janitor = call ./media-janitor.nix;
  test-media-notify = call ./media-notify.nix;
  test-work-calendar = call ./work-calendar.nix;
  test-work-calendar-service = call ./work-calendar-service.nix;
  test-twinkly-stream = call ./twinkly-stream.nix;
  test-music-feed = call ./music-feed.nix;
  test-nutrition = call ./nutrition.nix;
  test-nutrition-service = call ./nutrition-service.nix;
  test-car-log = call ./car-log.nix;
  test-car-log-service = call ./car-log-service.nix;
  test-wellness-charts = call ./wellness-charts.nix;
  test-car-log-card = call ./car-log-card.nix;
  test-coffee-history = call ./coffee-history.nix;
  test-slider-card = call ./slider-card.nix;
  test-robot-map-card = call ./robot-map-card.nix;
  test-tree-card = call ./tree-card.nix;
  test-notification-settings = call ./notification-settings.nix;
  test-notification-history = call ./notification-history.nix;
  test-notification-catalog = call ./notification-catalog.nix;
  test-satellite-lights = call ./satellite-lights.nix;
  test-football-unit = call ./football-unit.nix;
  test-voice-bridge-unit = call ./voice-bridge-unit.nix;
  test-telegram-bot-unit = call ./telegram-bot-unit.nix;
  test-ambilight-unit = call ./ambilight-unit.nix;
  test-telegram-bot = call ./telegram-bot.nix;
  test-voice = call ./voice.nix;
  test-voice-integration = call ./voice-integration.nix;
  test-football = call ./football.nix;
  test-samba = call ./samba.nix;
  test-homepage = call ./homepage.nix;
  test-monitoring = call ./monitoring.nix;
  test-backup = call ./backup.nix;
}
