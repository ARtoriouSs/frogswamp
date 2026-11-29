{ pkgs, ... }:
# The coffee drink list (input_select.coffee_beverage) and its program map (coffee_machine.jinja) must name the
# same drinks in the same order, or a drink picked on the dashboard or by voice has no program
let
  python = pkgs.python3.withPackages (p: [ p.pyyaml ]);
  check = pkgs.writeText "ha-coffee-drinks.py" ''
    import re, sys, yaml
    config = sys.argv[1]
    listed = yaml.safe_load(open(f"{config}/packages/coffee_machine.yaml"))["input_select"]["coffee_beverage"]["options"]
    jinja = open(f"{config}/custom_templates/coffee_machine.jinja").read()
    block = jinja[jinja.index("{% macro program(name)"):]
    block = block[: block.index("endmacro")]
    mapped = re.findall(r'^\s*"([^"]+)":', block, re.M)
    if listed != mapped:
        print("input_select.coffee_beverage:", listed, file=sys.stderr)
        print("program map in coffee_machine.jinja:", mapped, file=sys.stderr)
        print("only in one:", sorted(set(listed) ^ set(mapped)) or "same drinks, other order", file=sys.stderr)
        sys.exit(1)
  '';
in
pkgs.runCommand "test-ha-coffee-drinks" { } ''
  ${python}/bin/python3 -I ${check} ${../modules/services/home-assistant/config}
  touch $out
''
