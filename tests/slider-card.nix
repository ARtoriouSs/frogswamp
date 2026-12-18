{ pkgs, ... }:
pkgs.runCommand "test-slider-card"
  {
    nativeBuildInputs = [ pkgs.nodejs ];
  }
  ''
    cp ${../modules/services/home-assistant/config/www/slider-card.js} slider-card.js
    cp ${../modules/services/home-assistant/config/www/slider-card.test.mjs} slider-card.test.mjs
    node --test slider-card.test.mjs
    touch $out
  ''
