{ pkgs, ... }:
pkgs.runCommand "test-notification-catalog"
  {
    nativeBuildInputs = [ pkgs.python3 ];
  }
  ''
    python3 ${./notification-catalog/check.py} ${../modules/services/home-assistant/config}
    touch $out
  ''
