{ pkgs, ... }:
pkgs.runCommand "test-media-notify"
  {
    nativeBuildInputs = [ (pkgs.python3.withPackages (ps: [ ps.pytest ])) ];
  }
  ''
    cp ${../modules/services/media-notify/media_notify.py} media_notify.py
    cp ${../modules/services/media-notify/test_media_notify.py} test_media_notify.py
    python -m pytest -q -p no:cacheprovider test_media_notify.py
    touch $out
  ''
