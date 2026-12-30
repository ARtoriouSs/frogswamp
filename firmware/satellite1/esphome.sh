#!/usr/bin/env bash
# Runs ESPHome in its pinned container on this config, e.g. `esphome.sh compile satellite1.yaml`
set -euo pipefail
image="ghcr.io/esphome/esphome:2026.10.2@sha256:4a918585150e95e7675be84a347384ff308fde1bd32d0e4472666e1252cc0e8f"
cache="${XDG_CACHE_HOME:-$HOME/.cache}/satellite1-firmware"
runtime="$(command -v podman || command -v docker)"
mkdir -p "$cache/config"
cp "$(dirname "$0")"/{satellite1.yaml,light_signals.h} "$cache/config/"
exec "$runtime" run --rm --network host -u "$(id -u):$(id -g)" \
  -e HOME=/cache -e PLATFORMIO_CORE_DIR=/cache/platformio \
  -v "$cache:/cache" -v "$cache/config:/config" "$image" "$@"
