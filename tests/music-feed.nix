{ pkgs, ... }:
pkgs.runCommand "test-music-feed"
  {
    nativeBuildInputs = [ (pkgs.python3.withPackages (ps: [ ps.pytest ])) ];
  }
  ''
    cp ${../modules/services/twinkly/music_feed/feed_core.py} feed_core.py
    cp ${../modules/services/twinkly/music_feed/test_feed_core.py} test_feed_core.py
    python -m pytest -q -p no:cacheprovider test_feed_core.py
    touch $out
  ''
