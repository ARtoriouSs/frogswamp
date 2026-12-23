# Per unit, so a memory spike (like a nix build before an OOM kill) shows who caused it
{ lib }:
let
  p = import ./panels.nix { inherit lib; };

  # a count: green at 0, red from `red` on
  count =
    title: x: expr: red:
    p.stat {
      inherit title;
      gridPos = p.pos x 0 6 4;
      targets = [ (p.query expr "") ];
      steps = [
        { color = "green"; }
        {
          color = "red";
          from = red;
        }
      ];
    };

  byUnit =
    title: gridPos: unit: expr:
    p.timeseries {
      inherit title gridPos unit;
      targets = [ (p.query expr "{{name}}") ];
    };
in
p.dashboard {
  uid = "frogswamp-services";
  title = "Services";
  panels = [
    (count "Failed units" 0 ''count(systemd_unit_state{state="failed"} == 1) or vector(0)'' 1)
    (count "OOM kills (24 h)" 6 "round(increase(node_vmstat_oom_kill[24h]))" 1)
    (count "Service restarts (24 h)" 12
      "round(sum(increase(systemd_service_restart_total[24h]))) or vector(0)"
      5
    )
    (p.stat {
      title = "Memory available";
      gridPos = p.pos 18 0 6 4;
      unit = "percent";
      targets = [ (p.query "node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes * 100" "") ];
      steps = [
        { color = "red"; }
        {
          color = "orange";
          from = 10;
        }
        {
          color = "green";
          from = 25;
        }
      ];
    })
    # anon only: page cache (type="file") is given back when memory runs low
    (byUnit "Memory by service (top 15)" (p.pos 0 4 24
      9
    ) "bytes" ''topk(15, frogswamp_cgroup_memory_bytes{type="anon"})'')
    (byUnit "CPU by service (top 10)" (p.pos 0 13 24
      9
    ) "percentunit" "topk(10, rate(frogswamp_cgroup_cpu_seconds_total[$__rate_interval]))")
    (byUnit "Failed units" (p.pos 0 22 12 9) "none" ''systemd_unit_state{state="failed"} == 1'')
    (byUnit "Service restarts" (p.pos 12 22 12
      9
    ) "none" "increase(systemd_service_restart_total[$__rate_interval]) > 0")
    (byUnit "OOM kills by service" (p.pos 0 31 24
      9
    ) "none" "increase(frogswamp_cgroup_oom_kills_total[$__rate_interval]) > 0")
  ];
}
