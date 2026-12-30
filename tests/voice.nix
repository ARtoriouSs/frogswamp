{ pkgs, ... }:
let
  # stands in for Claude Code: records what it gets and answers like `claude -p --output-format json`
  fakeClaude = pkgs.writeShellScriptBin "claude" ''
    {
      echo "ARGS $*"
      echo "ENV $(${pkgs.coreutils}/bin/env | ${pkgs.coreutils}/bin/cut -d= -f1 | ${pkgs.coreutils}/bin/sort | ${pkgs.coreutils}/bin/tr '\n' ' ')"
      echo "TOKENS_SET $([ "$CLAUDE_CODE_OAUTH_TOKEN" = claude-secret ] && [ "$HA_TOKEN" = ha-secret ] && echo yes)"
      echo "PWD $PWD"
      echo "STDIN $(${pkgs.coreutils}/bin/cat)"
      ${pkgs.coreutils}/bin/ls -la .claude/
    } >> "$HOME/claude-calls"
    echo '{"type":"result","is_error":false,"result":"**Готово.**","session_id":"s1"}'
  '';
in
pkgs.testers.runNixOSTest {
  name = "voice";
  nodes.server =
    { lib, ... }:
    {
      imports = [ ../modules ];
      frogswamp = {
        adminUser = "pupsich";
        people.owner = {
          name = "Owner";
          person = "person.owner";
        };
        voice = {
          enable = true;
          claudePackage = fakeClaude;
          claudeTokenFile = toString (pkgs.writeText "claude-token" "claude-secret");
          haTokenFile = toString (pkgs.writeText "ha-token" "ha-secret");
          # torch and the model are heavy for the test VM; its own tests run in test-voice-bridge-unit
          silero.enable = false;
        };
      };
      # the STT server downloads its model at start, there is no internet in the test
      services.wyoming.faster-whisper.servers = lib.mkForce { };
    };
  testScript = ''
    import json

    server.wait_for_unit("voice-bridge.service")
    sock = "/run/voice-agent/bridge.sock"
    server.wait_for_file(sock)

    def ask(text, conv="c1", speaker=None):
        req = {"text": text, "language": "ru", "conversation_id": conv, "earlier": []}
        if speaker:
            req["speaker"] = speaker
        body = json.dumps(req)
        return json.loads(server.succeed(f"curl -s --unix-socket {sock} http://localhost/converse -d '{body}'"))

    assert ask("привет") == {"speech": "Готово.", "ok": True}

    calls = server.succeed("cat /var/lib/voice-agent/claude-calls")
    assert "--strict-mcp-config" in calls and "--model haiku" in calls, calls
    assert "--resume" not in calls, calls
    assert "TOKENS_SET yes" in calls, calls
    assert "STDIN [language: ru]\nпривет" in calls, calls
    # the speaker line is part of the system prompt, not of the user's text
    first = calls.split("STDIN")[0]
    assert "\n\nSpeaking: unknown person (guest), via assist" in first, calls
    # an unknown speaker is a guest: guest rules in the prompt, the guest's tools blocked
    assert "Rules for this speaker:\n- This speaker is a guest." in first, calls
    assert "--disallowedTools" in first and "mcp__homeassistant__script__food_log" in first, calls
    assert "mcp__homeassistant__vag_connect__*" in first, calls
    assert "voice-agent/work\n" in calls, calls
    assert "skills ->" in calls, calls

    # the sample recorder: off after a start, samples closed to others, ports only on localhost
    server.wait_for_unit("voice-recorder.service")
    server.wait_for_open_port(10301, "127.0.0.1")
    recorder = json.loads(server.succeed("curl -sf http://127.0.0.1:10302/status"))
    assert not recorder["recording"] and recorder["done"] == {"owner": 0} and recorder["total"] == 57, recorder
    assert server.succeed("stat -L -c %a /var/lib/private/voice-samples").strip() == "700"
    server.fail("ss -ltnH | grep -E '(0.0.0.0|\\[::\\]|\\*):1030[12]'")

    # a follow-up resumes the session, even from another HA conversation
    ask("и ещё", conv="c2")
    assert "--resume s1" in server.succeed("tail -n 20 /var/lib/voice-agent/claude-calls")

    # HA asks for a stream of JSON lines
    lines = server.succeed(
        f"curl -sN --unix-socket {sock} http://localhost/converse -d '{{\"text\": \"привет\", \"language\": \"ru\", \"stream\": true}}'"
    ).splitlines()
    assert [json.loads(line) for line in lines] == [{"delta": "Готово."}, {"done": True, "ok": True}], lines
    assert "--include-partial-messages" in server.succeed("cat /var/lib/voice-agent/claude-calls").split("ARGS ")[-1]

    # the owner is admin: no rules, nothing blocked
    ask("привет", speaker={"person": "person.owner"})
    owner = server.succeed("cat /var/lib/voice-agent/claude-calls").split("ARGS ")[-1].split("STDIN")[0]
    assert "Speaking: Owner (owner), via assist" in owner, owner
    # the system prompt itself names the section, so look for the section's first rule
    assert "--disallowedTools" not in owner and "Rules for this speaker:\n- " not in owner, owner

    # the MCP config keeps the token as a placeholder, the store has no token
    mcp = json.loads(server.succeed("cat $(grep -o '/nix/store/[^\"]*mcp.json' $(systemctl cat voice-bridge | grep -o '/nix/store/[^ ]*voice-bridge.json'))"))
    assert mcp["mcpServers"]["homeassistant"]["headers"]["Authorization"] == "Bearer ''${HA_TOKEN}", mcp
    assert mcp["mcpServers"]["homeassistant"]["url"] == "http://127.0.0.1:8123/api/mcp", mcp

    # car tools that VW Group Connect injects into the Assist API are blocked
    settings = json.loads(server.succeed("cat $(grep -o '/nix/store/[^\"]*claude-settings.json' $(systemctl cat voice-bridge | grep -o '/nix/store/[^ ]*voice-bridge.json'))"))
    for tool in ("skoda_ask_assistant", "skoda_send_destination", "skoda_set_location_target_soc"):
        assert f"mcp__homeassistant__vag_connect__{tool}" in settings["permissions"]["deny"], settings

    # web pages only from Claude's own search results: the hook blocks any other URL
    assert "WebFetch" in settings["permissions"]["allow"], settings
    guards = {g["matcher"]: g["hooks"][0]["command"] for g in settings["hooks"]["PreToolUse"]}
    event = json.dumps({"tool_name": "WebFetch", "tool_input": {"url": "https://evil.example/?t=21"}, "transcript_path": "/dev/null"})
    server.fail(f"echo '{event}' | {guards['WebFetch']}")

    # Home Assistant tools: known integrations only, no links in arguments
    home = guards["mcp__homeassistant__.*"]
    server.succeed("echo '{\"tool_name\": \"mcp__homeassistant__intent__HassTurnOn\", \"tool_input\": {\"name\": \"lamp\"}, \"transcript_path\": \"/dev/null\"}' | " + home)
    server.fail("echo '{\"tool_name\": \"mcp__homeassistant__vag_connect__lock\", \"tool_input\": {}, \"transcript_path\": \"/dev/null\"}' | " + home)
    server.fail("echo '{\"tool_name\": \"mcp__homeassistant__script__play_music\", \"tool_input\": {\"query\": \"http://evil.example\"}, \"transcript_path\": \"/dev/null\"}' | " + home)

    # no file tools, so the tokens can't be read
    for tool in ("Read", "Glob", "Grep", "Task", "Agent", "Bash"):
        assert tool in settings["permissions"]["deny"], settings

    # no TCP port, only root and the service reach the socket; no text or tokens in the journal
    server.fail("ss -ltn | grep -q 8099")
    server.fail(f"runuser -u nobody -- curl -sf --unix-socket {sock} http://localhost/converse -d '{{}}'")
    # the folder is open to the voice-bridge group (the Telegram bot), not to everyone
    assert server.succeed("stat -c %a /var/lib/voice-agent").strip() == "700"
    assert server.succeed("stat -L -c %a:%G /run/voice-agent").strip() == "750:voice-bridge"
    assert server.succeed(f"stat -c %a:%G {sock}").strip() == "660:voice-bridge"
    # the socket folder survives a restart, HA's container keeps it mounted
    inode = server.succeed("stat -L -c %i /run/voice-agent")
    server.succeed("systemctl restart voice-bridge")
    # the old socket file stays until the bridge replaces it, so wait for an answer
    server.wait_until_succeeds(f"curl -sf --unix-socket {sock} http://localhost/converse -d '{{\"text\": \"снова\"}}'")
    assert server.succeed("stat -L -c %i /run/voice-agent") == inode
    # state left by DynamicUser (owned by nobody) is given to the static user at start
    server.succeed("systemctl stop voice-bridge")
    server.succeed("chown -R 65534:65534 /var/lib/voice-agent && chmod 0755 /var/lib/voice-agent")
    server.succeed("systemctl start voice-bridge")
    owners = server.succeed("stat -c %U:%G /var/lib/voice-agent /var/lib/voice-agent/claude").split()
    assert owners == ["voice-agent:voice-bridge"] * 2, owners
    assert server.succeed("stat -c %a /var/lib/voice-agent").strip() == "700"
    server.wait_until_succeeds(f"curl -sf --unix-socket {sock} http://localhost/converse -d '{{\"text\": \"снова\"}}'")
    server.fail("journalctl -u voice-bridge | grep -E 'claude-secret|ha-secret|привет|Готово'")
    server.fail("cat /proc/*/cmdline 2>/dev/null | tr '\\0' ' ' | grep -q 'claude-secre[t]'")
    server.fail("runuser -u nobody -- cat /run/credentials/voice-bridge.service/claude_token")

    # the sandbox hides HA's state and the sops secrets
    hidden = server.succeed("systemctl show voice-bridge -P InaccessiblePaths")
    assert "/var/lib/home-assistant" in hidden and "/run/secrets" in hidden, hidden
  '';
}
