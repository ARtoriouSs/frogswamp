{ pkgs, ... }:
# Shower detection (custom_templates/shower.jinja) on recorded humidity, and the bedtime it moves (packages/schedule.yaml)
let
  python = pkgs.python3.withPackages (p: [
    p.jinja2
    p.pyyaml
  ]);
in
pkgs.runCommand "test-ha-shower" { } ''
  ${python}/bin/python3 -I ${./ha-shower/check.py} ${../modules/services/home-assistant/config}
  touch $out
''
