{ pkgs, ... }:
pkgs.runCommand "test-car-log"
  {
    nativeBuildInputs = [
      (pkgs.python3.withPackages (ps: [
        ps.pytest
        ps.tzdata
      ]))
    ];
  }
  ''
    cp ${../modules/services/car-log}/*.py .
    cp ${../modules/services/notion-api/notion_api.py} notion_api.py
    python -m pytest -q -p no:cacheprovider test_*.py
    touch $out
  ''
