{ pkgs, ... }:
pkgs.runCommand "test-robot-map-card"
  {
    nativeBuildInputs = [ pkgs.nodejs ];
  }
  ''
    cp ${../modules/services/home-assistant/config/www}/{robot-map,robot-map-card,robot-errors-card}.js .
    cp ${../modules/services/home-assistant/config/www}/{robot-map-card,robot-errors-card}.test.mjs .
    cp ${../modules/services/home-assistant/config/www/browser-stubs.test-helper.mjs} browser-stubs.test-helper.mjs
    node --test robot-map-card.test.mjs robot-errors-card.test.mjs
    touch $out
  ''
