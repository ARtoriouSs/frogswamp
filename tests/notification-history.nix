{ pkgs, ... }:
pkgs.runCommand "test-notification-history"
  {
    nativeBuildInputs = [ pkgs.nodejs ];
  }
  ''
    cp ${../modules/services/home-assistant/config/www/notification-history.js} notification-history.js
    cp ${../modules/services/home-assistant/config/www/notification-history.test.mjs} notification-history.test.mjs
    node --test notification-history.test.mjs
    touch $out
  ''
