{ pkgs, ... }:
pkgs.runCommand "test-telegram-bot-unit"
  {
    nativeBuildInputs = [
      (pkgs.python3.withPackages (ps: [ ps.pytest ]))
    ];
  }
  ''
    cp ${../modules/services/telegram-bot}/*.py .
    python -m pytest -q -p no:cacheprovider
    touch $out
  ''
