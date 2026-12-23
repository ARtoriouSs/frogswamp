{ pkgs, ... }:
pkgs.runCommand "test-coffee-history"
  {
    nativeBuildInputs = [ pkgs.nodejs ];
  }
  ''
    cp ${../modules/services/home-assistant/config/www/coffee-history.js} coffee-history.js
    cp ${../modules/services/home-assistant/config/www/coffee-history.test.mjs} coffee-history.test.mjs
    node --test coffee-history.test.mjs
    touch $out
  ''
