# shellcheck shell=bash
# Writes memory, CPU and OOM kills of every service, container and login user for
# node_exporter's textfile collector. systemd_exporter no longer reports processes
# usage: cgroup-metrics <output file> <interval in seconds>
set -euo pipefail

out=$1
interval=$2
cg=/sys/fs/cgroup

# podman containers live in machine.slice/libpod-<id>.scope, the id is in /run/<name>/ctr-id
declare -A containers
load_containers() {
  containers=()
  local f id
  for f in /run/*/ctr-id; do
    [ -r "$f" ] || continue
    id=$(<"$f")
    [ -n "$id" ] && containers[$id]=$(basename "$(dirname "$f")")
  done
}

emit() {
  local dir=$1 name=$2 kind=$3
  [ -r "$dir/memory.stat" ] || return 0
  # -v also decodes escapes, so a unit name like dev-disk-by\x2duuid becomes a clean label
  awk -v name="$name" -v kind="$kind" '
    FILENAME ~ /memory.stat$/ && ($1 == "anon" || $1 == "file") {
      printf "frogswamp_cgroup_memory_bytes{name=\"%s\",kind=\"%s\",type=\"%s\"} %s\n", name, kind, $1, $2
    }
    FILENAME ~ /cpu.stat$/ && $1 == "usage_usec" {
      printf "frogswamp_cgroup_cpu_seconds_total{name=\"%s\",kind=\"%s\"} %.3f\n", name, kind, $2 / 1e6
    }
    FILENAME ~ /memory.events$/ && $1 == "oom_kill" {
      printf "frogswamp_cgroup_oom_kills_total{name=\"%s\",kind=\"%s\"} %s\n", name, kind, $2
    }
  ' "$dir/memory.stat" "$dir/cpu.stat" "$dir/memory.events"
}

while true; do
  load_containers
  {
    echo "# TYPE frogswamp_cgroup_memory_bytes gauge"
    echo "# TYPE frogswamp_cgroup_cpu_seconds_total counter"
    echo "# TYPE frogswamp_cgroup_oom_kills_total counter"
    for dir in "$cg"/system.slice/*.service; do
      [ -d "$dir" ] && emit "$dir" "$(basename "$dir" .service)" service
    done
    for dir in "$cg"/machine.slice/libpod-*.scope; do
      [ -d "$dir" ] || continue
      id=$(basename "$dir" .scope)
      id=${id#libpod-}
      emit "$dir" "${containers[$id]:-${id:0:12}}" container
    done
    # interactive logins and `systemd-run --user` builds
    for dir in "$cg"/user.slice/user-*.slice; do
      [ -d "$dir" ] && emit "$dir" "$(basename "$dir" .slice)" user
    done
  } >"$out.tmp"
  mv "$out.tmp" "$out"
  sleep "$interval"
done
