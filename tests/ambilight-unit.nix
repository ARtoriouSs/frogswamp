{ pkgs, ... }:
pkgs.runCommand "test-ambilight-unit"
  {
    nativeBuildInputs = [ (pkgs.python3.withPackages (ps: [ ps.pytest ])) ];
  }
  ''
    cp ${../modules/services/ambilight}/*.py .
    python -m pytest -q -p no:cacheprovider
    touch $out
  ''
