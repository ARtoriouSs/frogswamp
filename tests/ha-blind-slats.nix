{ pkgs, ... }:
# The blinds' slat state machine and move planner (custom_templates/blind_slats.jinja), and its sensors package
let
  python = pkgs.python3.withPackages (p: [
    p.jinja2
    p.pyyaml
  ]);
in
pkgs.runCommand "test-ha-blind-slats" { } ''
  ${python}/bin/python3 -I ${./ha-blind-slats/check.py} ${../modules/services/home-assistant/config}
  touch $out
''
