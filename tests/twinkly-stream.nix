{ pkgs, ... }:
pkgs.runCommand "test-twinkly-stream"
  {
    nativeBuildInputs = [ (pkgs.python3.withPackages (ps: [ ps.pytest ])) ];
  }
  ''
    cp ${../modules/services/twinkly/twinkly_stream.py} twinkly_stream.py
    cp ${../modules/services/twinkly/test_twinkly_stream.py} test_twinkly_stream.py
    python -m pytest -q -p no:cacheprovider test_twinkly_stream.py
    touch $out
  ''
