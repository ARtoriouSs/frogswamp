{ pkgs, ... }:
pkgs.runCommand "test-car-log-card"
  {
    nativeBuildInputs = [ pkgs.nodejs ];
  }
  ''
    cp ${../modules/services/home-assistant/config/www/car-log-card.js} car-log-card.js
    cp ${../modules/services/home-assistant/config/www/car-log-card.test.mjs} car-log-card.test.mjs
    node --test car-log-card.test.mjs
    touch $out
  ''
