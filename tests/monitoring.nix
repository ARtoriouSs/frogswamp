{ pkgs, ... }:
pkgs.testers.runNixOSTest {
  name = "monitoring";
  nodes.server = {
    imports = [ ../modules ];
    virtualisation.memorySize = 2048;
    frogswamp = {
      adminUser = "pupsich";
      monitoring = {
        enable = true;
        adminUserFile = "/etc/grafana-test-user";
        adminPasswordFile = "/etc/grafana-test-password";
        secretKeyFile = "/etc/grafana-test-secret";
      };
    };
    environment.etc = {
      grafana-test-user.text = "pupsich";
      grafana-test-password.text = "test-password";
      grafana-test-secret.text = "test-secret-key";
    };
  };
  testScript = ''
    import json

    server.wait_for_unit("prometheus.service")
    server.wait_for_unit("grafana.service")
    server.wait_for_open_port(3000)

    # both exporters are scraped and up
    for job in ["node", "systemd"]:
        server.wait_until_succeeds(
            f"curl -sf 'http://127.0.0.1:9090/api/v1/query?query=up%7Bjob%3D%22{job}%22%7D' | grep -q '\"1\"\\]'",
            timeout=120,
        )
    # metrics the Services dashboard uses
    for metric in ["frogswamp_cgroup_memory_bytes", "frogswamp_cgroup_cpu_seconds_total", "frogswamp_cgroup_oom_kills_total", "systemd_unit_state", "node_vmstat_oom_kill"]:
        server.wait_until_succeeds(
            f"curl -sf 'http://127.0.0.1:9090/api/v1/query?query={metric}' | grep -q '\"result\":\\[{{'",
            timeout=120,
        )

    # one row per service, named after its unit
    server.succeed("grep -q 'frogswamp_cgroup_memory_bytes{name=\"prometheus\",kind=\"service\",type=\"anon\"}' /run/cgroup-metrics/cgroups.prom")

    auth = "-u pupsich:test-password"
    server.wait_until_succeeds(f"curl -sf {auth} http://127.0.0.1:3000/api/health", timeout=120)
    server.fail("curl -sf -u pupsich:wrong http://127.0.0.1:3000/api/datasources")

    # the provisioned datasource reaches Prometheus
    health = json.loads(server.succeed(f"curl -sf {auth} http://127.0.0.1:3000/api/datasources/uid/prometheus/health"))
    assert health["status"] == "OK", health

    titles = json.loads(server.succeed(f"curl -sf {auth} 'http://127.0.0.1:3000/api/search?type=dash-db'"))
    names = sorted(d["title"] for d in titles)
    assert names == ["Node Exporter Full", "Services"], names

    # Prometheus and the exporters stay on localhost
    server.fail("ss -ltnH | grep -E ':(9090|9100|9558) ' | grep -v '127.0.0.1'")
  '';
}
