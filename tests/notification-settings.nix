{ pkgs, ... }:
pkgs.runCommand "test-notification-settings"
  {
    nativeBuildInputs = [ pkgs.nodejs ];
  }
  ''
    cp ${../modules/services/home-assistant/config/www/notification-settings.js} notification-settings.js
    cp ${../modules/services/home-assistant/config/www/notification-settings.test.mjs} notification-settings.test.mjs
    node --test notification-settings.test.mjs
    touch $out
  ''
