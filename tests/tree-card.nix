{ pkgs, ... }:
pkgs.runCommand "test-tree-card"
  {
    nativeBuildInputs = [ pkgs.nodejs ];
  }
  ''
    cp ${../modules/services/home-assistant/config/www/tree-card.js} tree-card.js
    cp ${../modules/services/home-assistant/config/www/tree-card.test.mjs} tree-card.test.mjs
    node --test tree-card.test.mjs
    touch $out
  ''
