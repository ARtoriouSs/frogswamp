{ pkgs, ... }:
pkgs.runCommand "test-robot-map-card"
  {
    nativeBuildInputs = [ pkgs.nodejs ];
  }
  ''
    cp ${../modules/services/home-assistant/config/www/robot-map-card.js} robot-map-card.js
    cp ${../modules/services/home-assistant/config/www/robot-map-card.test.mjs} robot-map-card.test.mjs
    node --test robot-map-card.test.mjs
    touch $out
  ''
