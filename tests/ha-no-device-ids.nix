{ pkgs, ... }:
pkgs.runCommand "test-ha-no-device-ids" { } ''
  # YAML only: the JavaScript cards and their tests use device_id as an object key
  if grep -rnE --include='*.yaml' '(^|[[:space:]])device_id:' ${../modules/services/home-assistant/config}; then
    echo "Repo HA config uses device_id (random per install). Use entity_id instead, see the HA README." >&2
    exit 1
  fi
  touch $out
''
