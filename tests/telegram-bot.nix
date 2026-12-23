{ pkgs, ... }:
let
  token = "123:fake-token";
  owner = "111";
  voiceOgg = pkgs.runCommand "voice.oga" { nativeBuildInputs = [ pkgs.ffmpeg-headless ]; } ''
    ffmpeg -loglevel error -f lavfi -i sine=duration=1 -c:a libopus -f ogg $out
  '';
  photo = "${pkgs.cups}/share/cups/ipptool/color.jpg";
  # asks CUPS which color mode the bot's job got
  jobColor = pkgs.writeText "job-color.test" ''
    {
      NAME "color mode of job 1"
      OPERATION Get-Job-Attributes
      GROUP operation-attributes-tag
      ATTR charset attributes-charset utf-8
      ATTR naturalLanguage attributes-natural-language en
      ATTR uri printer-uri $uri
      ATTR integer job-id 1
      ATTR name requesting-user-name root
      ATTR keyword requested-attributes print-color-mode
      STATUS successful-ok
      DISPLAY print-color-mode
    }
  '';
  # asks CUPS what the queue does with a job when the printer doesn't answer
  errorPolicy = pkgs.writeText "error-policy.test" ''
    {
      NAME "error policy of the queue"
      OPERATION Get-Printer-Attributes
      GROUP operation-attributes-tag
      ATTR charset attributes-charset utf-8
      ATTR naturalLanguage attributes-natural-language en
      ATTR uri printer-uri $uri
      ATTR keyword requested-attributes printer-error-policy
      STATUS successful-ok
      EXPECT printer-error-policy WITH-VALUE abort-job
    }
  '';
  # stands in for Whisper: counts the audio bytes it got and always hears the same phrase
  fakeWyoming = pkgs.writeText "fake-wyoming.py" ''
    import json
    import socketserver

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            total = 0
            while True:
                line = self.rfile.readline()
                if not line:
                    return
                event = json.loads(line)
                total += len(self.rfile.read(event.get("payload_length", 0)))
                if event["type"] == "audio-stop":
                    break
            with open("/var/lib/fake-wyoming/bytes", "w") as out:
                out.write(str(total))
            self.wfile.write(json.dumps({"type": "transcript", "data": {"text": "привет"}}).encode() + b"\n")

    socketserver.TCPServer.allow_reuse_address = True
    socketserver.TCPServer(("127.0.0.1", 10399), Handler).serve_forever()
  '';
  # stands in for api.telegram.org: records every call, hands out updates the test queues
  fakeApi = pkgs.writeText "fake-telegram.py" ''
    import json
    import threading
    import time
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    LOG = "/var/lib/fake-telegram/requests.jsonl"
    updates, lock = [], threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def answer(self, result, raw=None):
            data = raw if raw is not None else json.dumps({"ok": True, "result": result}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/file/bot${token}/docs/note.txt":
                return self.answer(None, b"hello")
            if self.path == "/file/bot${token}/docs/page.jpg":
                with open("${photo}", "rb") as page:
                    return self.answer(None, page.read())
            if self.path == "/file/bot${token}/voice/v.oga":
                with open("${voiceOgg}", "rb") as voice:
                    return self.answer(None, voice.read())
            self.send_response(404)
            self.end_headers()

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path == "/test/update":
                with lock:
                    updates.append(dict(body, update_id=len(updates) + 1))
                return self.answer(True)
            prefix, _, method = self.path.rpartition("/")
            with open(LOG, "a") as log:
                log.write(json.dumps({"token": prefix == "/bot${token}", "method": method, "body": body}) + "\n")
            if method == "getUpdates":
                with lock:
                    ready = [u for u in updates if u["update_id"] >= body.get("offset", 0)]
                if not ready:
                    time.sleep(1)
                return self.answer(ready)
            if method == "getFile" and body["file_id"] == "img":
                return self.answer({"file_id": "img", "file_path": "docs/page.jpg"})
            if method == "getFile" and body["file_id"] == "v":
                return self.answer({"file_id": "v", "file_path": "voice/v.oga"})
            if method == "getFile":
                return self.answer({"file_id": body["file_id"], "file_path": "docs/note.txt", "file_size": 5})
            if method == "sendMessage":
                return self.answer({"message_id": 1, "chat": {"id": body["chat_id"]}, "text": body["text"]})
            self.answer(True)

        def log_message(self, *args):
            pass

    ThreadingHTTPServer(("127.0.0.1", 8081), Handler).serve_forever()
  '';
  fakeClaude = pkgs.writeShellScriptBin "claude" ''
    ${pkgs.coreutils}/bin/cat > /dev/null
    echo '{"type":"result","is_error":false,"result":"Готово.","session_id":"s1"}'
  '';
in
pkgs.testers.runNixOSTest {
  name = "telegram-bot";
  nodes.server =
    { lib, ... }:
    {
      imports = [ ../modules ];
      frogswamp = {
        adminUser = "pupsich";
        telegram = {
          enable = true;
          tokenFile = toString (pkgs.writeText "tg-token" token);
          ownerIdFile = toString (pkgs.writeText "tg-owner" owner);
          partnerIdFile = toString (pkgs.writeText "tg-partner" "222");
          haTokenFile = toString (pkgs.writeText "ha-token" "ha-secret");
          apiBase = "http://127.0.0.1:8081";
          sttUri = "tcp://127.0.0.1:10399";
        };
        voice = {
          enable = true;
          claudePackage = fakeClaude;
          claudeTokenFile = toString (pkgs.writeText "claude-token" "claude-secret");
          haTokenFile = toString (pkgs.writeText "ha-token" "ha-secret");
          silero.enable = false;
        };
        printing = {
          enable = true;
          uri = "ipp://127.0.0.1:8631/ipp/print";
        };
        mediaJanitor = {
          enable = true;
          qbittorrentPasswordFile = "/dev/null";
          jellyfinApiKeyFile = "/dev/null";
        };
        arr.apiKeyFiles = {
          radarr = "/dev/null";
          sonarr = "/dev/null";
        };
      };
      services.wyoming.faster-whisper.servers = lib.mkForce { };
      systemd = {
        # the janitor fails while this flag file exists; no timer, the test starts it by hand
        timers.media-janitor.enable = false;
        services = {
          media-janitor.serviceConfig.ExecStart = lib.mkForce "${pkgs.bash}/bin/bash -c '! test -e /run/janitor-fail'";
          fake-wyoming = {
            wantedBy = [ "multi-user.target" ];
            before = [ "telegram-bot.service" ];
            serviceConfig = {
              ExecStart = "${pkgs.python3}/bin/python3 ${fakeWyoming}";
              StateDirectory = "fake-wyoming";
            };
          };
          # stands in for the Tango: an IPP Everywhere printer that keeps every job it gets
          fake-printer = {
            wantedBy = [ "multi-user.target" ];
            before = [ "ensure-printers.service" ];
            serviceConfig = {
              ExecStart = "${pkgs.cups}/bin/ippeveprinter -p 8631 -r off -k -d /var/lib/fake-printer -f image/jpeg,image/pwg-raster,application/pdf -v \"Fake Tango\"";
              StateDirectory = "fake-printer";
            };
          };
          # the fake printer may come up a moment after the first try
          ensure-printers.serviceConfig.RestartSec = lib.mkForce "2s";
          fake-telegram = {
            wantedBy = [ "multi-user.target" ];
            before = [ "telegram-bot.service" ];
            serviceConfig = {
              ExecStart = "${pkgs.python3}/bin/python3 ${fakeApi}";
              StateDirectory = "fake-telegram";
            };
          };
        };
      };
    };
  testScript = ''
    import json

    def calls(method="sendMessage"):
        raw = server.succeed("cat /var/lib/fake-telegram/requests.jsonl 2>/dev/null || true")
        found = [json.loads(line) for line in raw.splitlines()]
        assert all(c["token"] for c in found), found
        return [c["body"] for c in found if c["method"] == method]

    def wait_messages(count):
        server.wait_until_succeeds(
            f"test $(grep -c '\"method\": \"sendMessage\"' /var/lib/fake-telegram/requests.jsonl) -ge {count}",
            timeout=120,
        )
        return calls()

    def push(update):
        server.succeed(f"curl -sf -X POST 127.0.0.1:8081/test/update -d '{json.dumps(update)}'")

    # a finished oneshot instance is unloaded, so its runs are counted in the journal
    def finished(unit):
        return int(server.succeed(f"journalctl -b -u '{unit}' -o cat | grep -c '^Finished' || true").strip())

    server.wait_for_unit("telegram-bot.service", timeout=600)
    server.wait_for_unit("voice-bridge.service", timeout=600)
    server.wait_until_succeeds("grep -q getUpdates /var/lib/fake-telegram/requests.jsonl", timeout=120)
    assert calls("setMyCommands"), "the bot sets its command list"

    with subtest("HA alerts on the notify port reach the owner"):
        server.succeed("curl -sf -X POST 127.0.0.1:8132/notify -d '{\"audience\":\"system\",\"title\":\"t\",\"message\":\"m\"}'")
        sent = wait_messages(1)
        assert len(sent) == 1 and sent[0]["chat_id"] == ${owner} and sent[0]["text"] == "t\nm", sent

    with subtest("failure hooks"):
        out = server.succeed("systemctl show -p OnFailure media-janitor.service")
        assert "telegram-alert@media-janitor.service" in out, out
        assert "telegram-alert-ok@" in server.succeed("systemctl show -p OnSuccess media-janitor.service")
        assert "telegram-alert-ok@" in server.succeed("systemctl show -P ExecStartPost voice-bridge.service")
        assert server.succeed("systemctl show -P OnFailure telegram-alert@x.service").strip() == ""

    with subtest("one alert per unit while the guard holds"):
        before = len(calls())
        server.succeed("systemctl start telegram-alert@media-janitor.service")
        server.succeed("systemctl start telegram-alert@media-janitor.service")
        sent = calls()
        assert len(sent) == before + 1, sent
        assert "media-janitor" in sent[-1]["text"] and sent[-1]["chat_id"] == ${owner}, sent

    with subtest("a clean restart sends nothing"):
        before, done = len(calls()), finished("telegram-alert-ok@voice-bridge.service.service")
        server.succeed("systemctl restart voice-bridge.service")
        server.wait_until_succeeds(
            f"test $(journalctl -b -u telegram-alert-ok@voice-bridge.service.service -o cat | grep -c '^Finished') -gt {done}",
            timeout=120,
        )
        assert len(calls()) == before, calls()

    def run_janitor(fail):
        alert_unit = "telegram-alert@media-janitor.service.service" if fail else "telegram-alert-ok@media-janitor.service.service"
        done = finished(alert_unit)
        if fail:
            server.succeed("touch /run/janitor-fail")
            server.fail("systemctl start media-janitor.service")
            server.succeed("rm /run/janitor-fail")
        else:
            server.succeed("systemctl start media-janitor.service")
        server.wait_until_succeeds(
            f"test $(journalctl -b -u {alert_unit} -o cat | grep -c '^Finished') -gt {done}", timeout=120
        )

    with subtest("a real failure alerts, the next good run says recovered"):
        server.succeed("rm -f /var/lib/telegram-alert/media-janitor.service.*")
        before = len(calls())
        run_janitor(fail=True)
        sent = wait_messages(before + 1)
        assert "media-janitor.service" in sent[-1]["text"] and "упал" in sent[-1]["text"], sent
        run_janitor(fail=False)
        sent = wait_messages(before + 2)
        assert "media-janitor.service" in sent[-1]["text"] and "снова работает" in sent[-1]["text"], sent

    with subtest("a unit that keeps failing and recovering alerts once per 6 h"):
        before = len(calls())
        for _ in range(2):
            run_janitor(fail=True)
            run_janitor(fail=False)
        assert len(calls()) == before, calls()[before:]

    with subtest("/status says since when HA is down"):
        server.succeed("mkdir -p /var/lib/telegram-alert && echo 1800000000 > /var/lib/telegram-alert/ha.down_since")
        before = len(calls())
        push({"message": {"chat": {"id": ${owner}, "type": "private"}, "from": {"id": ${owner}}, "text": "/status"}})
        sent = wait_messages(before + 1)
        assert sent[-1]["text"].startswith("Home Assistant: not responding since "), sent

    with subtest("the bridge socket is open to the bot's group only"):
        found = server.succeed("stat -L -c %a:%G /run/voice-agent/bridge.sock /run/voice-agent").split()
        assert found == ["660:voice-bridge", "750:voice-bridge"], (found, server.succeed("ls -la /run/voice-agent/; journalctl -b -u voice-bridge | tail -n 20"))
        server.fail("runuser -u nobody -- curl -sf --unix-socket /run/voice-agent/bridge.sock http://localhost/converse -d '{}'")

    with subtest("the bot talks to the assistant through the bridge"):
        before = len(calls())
        push({"message": {"chat": {"id": ${owner}, "type": "private"}, "from": {"id": ${owner}, "first_name": "O"}, "text": "привет"}})
        sent = wait_messages(before + 1)
        assert sent[-1]["chat_id"] == ${owner} and "Готово" in sent[-1]["text"], sent

    with subtest("/file saves into the inbox, group-writable for Samba"):
        assert server.succeed("stat -c %a:%U:%G /srv/media/inbox").strip() == "2775:root:media"
        before = len(calls())
        push({"message": {"chat": {"id": ${owner}, "type": "private"}, "from": {"id": ${owner}}, "caption": "/file",
              "document": {"file_id": "f1", "file_name": "note.txt", "mime_type": "text/plain", "file_size": 5}}})
        sent = wait_messages(before + 1)
        assert sent[-1]["text"].startswith("Сохранено: inbox/"), sent
        saved = server.succeed("ls /srv/media/inbox/*/note.txt").strip()
        assert server.succeed(f"cat {saved}") == "hello"
        assert server.succeed(f"stat -c %a:%G {saved}").strip() == "664:media"

    with subtest("a voice message is heard and answered, /file as a reply saves it"):
        voice = {"chat": {"id": ${owner}, "type": "private"}, "from": {"id": ${owner}, "first_name": "O"},
                 "voice": {"file_id": "v", "duration": 1, "mime_type": "audio/ogg"}}
        before = len(calls())
        push({"message": voice})
        sent = wait_messages(before + 1)
        assert sent[-1]["chat_id"] == ${owner} and "Готово" in sent[-1]["text"], sent
        assert "Распознано" not in sent[-1]["text"]
        # ffmpeg ran inside the bot's sandbox: one second of 16 kHz mono s16le
        heard = int(server.succeed("cat /var/lib/fake-wyoming/bytes"))
        assert 30000 <= heard <= 34000, heard
        before = len(calls())
        push({"message": {"chat": {"id": ${owner}, "type": "private"}, "from": {"id": ${owner}}, "text": "/file",
              "reply_to_message": voice}})
        sent = wait_messages(before + 1)
        assert sent[-1]["text"].startswith("Сохранено: inbox/"), sent
        saved = server.succeed("ls /srv/media/inbox/*/file-*.oga").strip()
        assert server.succeed(f"stat -c %G {saved}").strip() == "media"

    with subtest("/print sends a monochrome job to the queue"):
        server.wait_for_unit("ensure-printers.service", timeout=120)
        assert "ipp://127.0.0.1:8631/ipp/print?contimeout=120" in server.succeed("lpstat -v tango")
        server.succeed("${pkgs.cups}/bin/ipptool -t ipp://localhost/printers/tango ${errorPolicy}")
        before = len(calls())
        push({"message": {"chat": {"id": ${owner}, "type": "private"}, "from": {"id": ${owner}}, "caption": "/print",
              "photo": [{"file_id": "img", "width": 64, "height": 64}]}})
        sent = wait_messages(before + 1)
        assert sent[-1]["text"] == "На печать: photo.jpg, ч/б", sent
        server.wait_until_succeeds("find /var/lib/fake-printer -type f | grep -q .", timeout=120)
        mode = server.succeed("${pkgs.cups}/bin/ipptool -t ipp://localhost/printers/tango ${jobColor}")
        assert "monochrome" in mode, mode

    with subtest("CUPS is local only and keeps no documents"):
        server.fail("iptables -S nixos-fw | grep -q 631")
        listening = [line.split()[3] for line in server.succeed("ss -ltnH").splitlines() if line.split()[3].endswith(":631")]
        assert listening and all(addr.startswith(("127.0.0.1:", "[::1]:")) for addr in listening), listening
        server.succeed("grep -q '^PreserveJobFiles No' /etc/cups/cupsd.conf")

    with subtest("no open port, no token in the journal"):
        server.fail("iptables -S nixos-fw | grep -q 8132")
        assert "127.0.0.1:8132" in server.succeed("ss -ltn")
        server.fail("journalctl -b | grep -q fake-token")
  '';
}
