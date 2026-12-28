{ pkgs, ... }:
pkgs.runCommand "test-tree-card"
  {
    nativeBuildInputs = [ pkgs.nodejs ];
  }
  ''
    cp ${../modules/services/home-assistant/config/www}/{drawing-editor,tree-card,cube-card}{.js,.test.mjs} .
    cp ${../modules/services/home-assistant/config/www/browser-stubs.test-helper.mjs} browser-stubs.test-helper.mjs
    node --test drawing-editor.test.mjs tree-card.test.mjs cube-card.test.mjs
    touch $out
  ''
