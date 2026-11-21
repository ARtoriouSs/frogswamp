{ pkgs, ... }:
let
  # Plays Notion: two rows in the log, every request is logged to /srv/requests
  fake = pkgs.writeText "fake-notion.py" ''
    import http.server, json

    def row(page_id, part, date, km):
        return {"id": page_id, "created_time": "2026-11-01T10:00:00.000Z", "properties": {
            "Part": {"select": {"name": part}}, "Date": {"date": {"start": date}},
            "Km": {"number": km}, "Note": {"rich_text": [{"plain_text": "Secret note"}]}}}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
            with open("/srv/requests", "a") as log:
                log.write(json.dumps({"path": self.path, "auth": self.headers.get("Authorization"), "body": raw}) + "\n")
            if self.path == "/v1/data_sources/log-id/query":
                body = {"results": [row("a", "Oil and Oil filter", "2026-05-05", 180000), row("b", "Inspection", "2026-10-08", None)], "has_more": False}
            elif self.path == "/v1/pages":
                body = {"id": "new-page"}
            else:
                self.send_error(404)
                return
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    http.server.HTTPServer(("127.0.0.1", 9100), Handler).serve_forever()
  '';
in
pkgs.testers.runNixOSTest {
  name = "car-log-service";
  nodes.server = _: {
    imports = [ ../modules ];
    environment.etc = {
      "nt-token".text = "secret-notion-token\n";
      "nt-source".text = "log-id\n";
    };
    frogswamp = {
      adminUser = "pupsich";
      carLog = {
        enable = true;
        notionTokenFile = "/etc/nt-token";
        notionSourceFile = "/etc/nt-source";
        notionUrl = "http://127.0.0.1:9100";
      };
    };
  };
  testScript = ''
    import json

    server.succeed("mkdir -p /srv && systemd-run --unit=fake-notion ${pkgs.python3}/bin/python3 ${fake}")
    server.wait_for_open_port(9100)
    server.systemctl("restart car-log-sync.service")
    server.wait_for_unit("car-log-sync.service")
    server.wait_for_open_port(8132)
    server.wait_until_succeeds("curl -fs http://127.0.0.1:8132/car/log | grep -q '\"ok\": true'", timeout=60)

    log = json.loads(server.succeed("curl -fs http://127.0.0.1:8132/car/log"))
    assert len(log["records"]) == 2, log
    assert log["latest"]["oil"]["km"] == 180000, log

    answer = json.loads(server.succeed("curl -fs -X POST -H 'Content-Type: application/json' -d '{\"part\": \"inspection\"}' http://127.0.0.1:8132/car/log"))
    assert answer == {"ok": True, "id": "new-page"}, answer
    requests = [json.loads(line) for line in server.succeed("cat /srv/requests").splitlines()]
    creates = [r for r in requests if r["path"] == "/v1/pages"]
    assert len(creates) == 1, creates
    assert all(r["auth"] == "Bearer secret-notion-token" for r in requests)

    # Only on localhost, not as root, no token or notes in the log, the last read survives a restart
    server.fail("ss -ltn | grep ':8132' | grep -v '127.0.0.1'")
    server.succeed("test \"$(systemctl show -p MainPID --value car-log-sync | xargs ps -o user= -p)\" = car-log-sync")
    for leak in ["secret-notion-token", "Secret note"]:
        server.fail(f"journalctl -u car-log-sync | grep -q '{leak}'")
    server.succeed("test -s /var/lib/car-log-sync/last.json")
  '';
}
