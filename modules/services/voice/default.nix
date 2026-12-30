{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.frogswamp.voice;
  stateDir = "/var/lib/voice-agent";
  credentials = "/run/credentials/voice-bridge.service";
  # the bridge's Unix socket; only its own user, the voice-bridge group (the Telegram bot) and root
  # (HA's container) can open it
  socketDir = "/run/voice-agent";
  sileroPort = 10202;
  recorderPort = 10301;
  recorderHttpPort = 10302;

  claudeSettings = pkgs.writeText "claude-settings.json" (
    builtins.toJSON {
      permissions = {
        allow = [
          "mcp__homeassistant"
          "WebSearch"
          "WebFetch"
          # the topic rules in ./skills, loaded only when a request needs them
          "Skill"
        ];
        deny = [
          "Bash"
          "Edit"
          "Write"
          "NotebookEdit"
          # no reading files, so the tokens in its environment and credentials stay out of reach
          "Read"
          "Glob"
          "Grep"
          "Task"
          "Agent"
        ]
        # VW Group Connect adds these to HA's Assist API by itself, past the exposure settings
        ++ map (tool: "mcp__homeassistant__vag_connect__${tool}") [
          "skoda_ask_assistant"
          "skoda_send_destination"
          "skoda_set_location_target_soc"
        ];
      };
      # keep home data off the web, see web_guard.py
      hooks.PreToolUse =
        lib.mapAttrsToList
          (matcher: mode: {
            inherit matcher;
            hooks = [
              {
                type = "command";
                command = "${pkgs.python3}/bin/python3 ${./web_guard.py} ${mode}";
              }
            ];
          })
          {
            WebFetch = "fetch";
            "mcp__homeassistant__.*" = "home";
          };
    }
  );
  # ${HA_TOKEN} is filled in by Claude Code from the environment, so no token is in the store
  mcpConfig = pkgs.writeText "mcp.json" (
    builtins.toJSON {
      mcpServers.homeassistant = {
        type = "http";
        url = "http://127.0.0.1:8123/api/mcp";
        headers.Authorization = "Bearer \${HA_TOKEN}";
      };
    }
  );
  bridgeConfig = pkgs.writeText "voice-bridge.json" (
    builtins.toJSON {
      listen = "unix:${socketDir}/bridge.sock";
      socket_group = "voice-bridge";
      backend = "claude-code";
      # web search plus reading a page takes 10-15 s; a job can take 20 s of thinking; HA waits 45 s
      timeout = 40;
      # the bot may ask for a longer wait than HA's voice pipeline allows
      max_timeout = 90;
      people = config.frogswamp.people;
      inherit (import ./scopes.nix) role_scopes scopes;
      # one Claude session per person, forgotten after 6 hours of silence
      # HA starts new sessions every morning (claude_bridge.new_session), this only ends one that wasn't reset
      session_ttl = 30 * 3600;
      debug_log = cfg.debugLog;
      system_prompt_file = "${./system-prompt.md}";
      # the weekly report (report.py), asked for by HA's claude_bridge.weekly_report
      report_prompt_file = "${./report-prompt.md}";
      reports_dir = "${stateDir}/reports";
      # token use per source and person, GET /usage serves it to HA's sensors
      usage_file = "${stateDir}/usage.json";
      report_timeout = 600;
      # the home's name and place come from HA's general settings, the repo is public
      ha_config_url = "http://127.0.0.1:8123/api/config";
      # a template helper made in HA's UI, the street address is kept out of the repo
      ha_address_url = "http://127.0.0.1:8123/api/states/sensor.home_address";
      ha_token_file = "${credentials}/ha_token";
      claude-code = {
        claude = lib.getExe' cfg.claudePackage "claude";
        inherit (cfg) model;
        report_model = cfg.reportModel;
        mcp_config = "${mcpConfig}";
        settings = "${claudeSettings}";
        workdir = "${stateDir}/work";
        config_dir = "${stateDir}/claude";
        home = stateDir;
        credentials_dir = credentials;
      };
    }
  );
  bridgeSource = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.unions [
      ./bridge.py
      ./report.py
      ./sentences.py
      ./usage.py
      ./warm.py
    ];
  };
  integration = lib.fileset.toSource {
    root = ./claude_bridge;
    fileset = lib.fileset.difference ./claude_bridge (
      lib.fileset.fileFilter (file: lib.hasPrefix "test_" file.name) ./claude_bridge
    );
  };
  sileroSource = lib.fileset.toSource {
    root = ./silero;
    fileset = lib.fileset.difference ./silero (
      lib.fileset.fileFilter (file: lib.hasPrefix "test_" file.name) ./silero
    );
  };
  recorderSource = lib.fileset.toSource {
    root = ./recorder;
    fileset = lib.fileset.unions [
      ./recorder/recorder.py
      ./recorder/phrases.json
    ];
  };
  sileroModel = pkgs.fetchurl {
    url = "https://models.silero.ai/models/tts/ru/v5_6_ru.pt";
    hash = "sha256-BMybHQjOOLyqnQLEiNgNPmgG0X9+qnyVmC82o8v1Cy4=";
  };
  sileroPython = pkgs.python3.withPackages (ps: [
    ps.torch
    ps.numpy
    ps.wyoming
    ps.num2words
  ]);
in
{
  options.frogswamp.voice = {
    enable = lib.mkEnableOption "voice assistant: local STT/TTS and a bridge to Claude Code";
    model = lib.mkOption {
      type = lib.types.str;
      default = "haiku";
      description = "Claude model (alias or full name)";
    };
    claudePackage = lib.mkOption {
      type = lib.types.package;
      default = pkgs.claude-code;
      description = "Unfree: the host allows it in nixpkgs.config.allowUnfreePredicate";
    };
    claudeTokenFile = lib.mkOption {
      type = lib.types.str;
      description = "Runtime path of the token from `claude setup-token`";
    };
    haTokenFile = lib.mkOption {
      type = lib.types.str;
      description = "Runtime path of the long-lived token of the non-admin HA user voice-agent";
    };
    silero = {
      enable = lib.mkEnableOption "Silero TTS for Russian (Wyoming on ${toString sileroPort})" // {
        default = true;
      };
      voice = lib.mkOption {
        type = lib.types.enum [
          "aidar"
          "baya"
          "kseniya"
          "xenia"
          "eugene"
        ];
        default = "aidar";
        description = "Default voice; the Russian pipeline picks aidar itself";
      };
    };
    reportModel = lib.mkOption {
      type = lib.types.str;
      default = cfg.model;
      defaultText = lib.literalExpression "config.frogswamp.voice.model";
      description = "Claude model for the weekly report";
    };
    debugLog = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = "Also log request and answer text";
    };
    stt = {
      library = lib.mkOption {
        type = lib.types.str;
        default = "auto";
        description = "`auto` picks GigaAM for Russian";
      };
      model = lib.mkOption {
        type = lib.types.str;
        default = "auto";
      };
      port = lib.mkOption {
        type = lib.types.port;
        default = 10300;
        description = "Port on 127.0.0.1 of the Russian Whisper server (HA and the Telegram bot use it)";
      };
    };
  };

  config = lib.mkIf cfg.enable {
    users = {
      groups.voice-bridge = { };
      # a static user, so the socket folder can belong to the voice-bridge group
      users.voice-agent = {
        isSystemUser = true;
        group = "voice-bridge";
      };
    };

    # Russian only: English names inside Russian speech come in Cyrillic and Claude turns them back
    services.wyoming.faster-whisper.servers.ru = {
      enable = true;
      language = "ru";
      sttLibrary = cfg.stt.library;
      inherit (cfg.stt) model;
      uri = "tcp://127.0.0.1:${toString cfg.stt.port}";
      zeroconf.enable = false;
    };

    # The model is a torch package with Silero's own code inside, so it runs with no network
    # (only HA on localhost talks to it), no writable paths and a memory limit
    # the conversation agent HA uses to reach the bridge
    virtualisation.oci-containers.containers = lib.mkIf config.frogswamp.homeAssistant.enable {
      home-assistant.volumes = [
        "${integration}:/config/custom_components/claude_bridge:ro"
        # HA's config entry keeps the old path inside the container
        "${socketDir}:/run/voice-bridge"
      ];
    };

    systemd.services = {
      wyoming-silero = lib.mkIf cfg.silero.enable {
        description = "Silero TTS (Russian) for HA's voice pipeline";
        wantedBy = [ "multi-user.target" ];
        environment = {
          HOME = "/var/cache/wyoming-silero";
          TORCH_HOME = "/var/cache/wyoming-silero";
        };
        serviceConfig = {
          ExecStart = lib.escapeShellArgs [
            "${sileroPython}/bin/python3"
            "${sileroSource}/silero_wyoming.py"
            "--uri"
            "tcp://127.0.0.1:${toString sileroPort}"
            "--model"
            "${sileroModel}"
            "--voice"
            cfg.silero.voice
            "--threads"
            "4"
          ];
          Restart = "on-failure";
          DynamicUser = true;
          CacheDirectory = "wyoming-silero";
          MemoryMax = "3G";
          Nice = -5;
          IPAddressAllow = "localhost";
          IPAddressDeny = "any";
          RestrictAddressFamilies = [
            "AF_INET"
            "AF_INET6"
            "AF_UNIX"
          ];
          ProtectSystem = "strict";
          ProtectHome = true;
          PrivateTmp = true;
          PrivateDevices = true;
          NoNewPrivileges = true;
          ProtectProc = "invisible";
          ProtectKernelTunables = true;
          ProtectKernelModules = true;
          ProtectKernelLogs = true;
          ProtectControlGroups = true;
          ProtectClock = true;
          ProtectHostname = true;
          RestrictNamespaces = true;
          RestrictRealtime = true;
          RestrictSUIDSGID = true;
          LockPersonality = true;
          SystemCallArchitectures = "native";
          SystemCallFilter = [
            "@system-service"
            "~@privileged"
          ];
          CapabilityBoundingSet = "";
          UMask = "0077";
          InaccessiblePaths = [
            "-/var/lib"
            "-/run/secrets"
            "-/run/credentials"
            "-/etc/nixos"
          ];
        };
      };

      # Voice samples of the household, only on this server: not in the backup (its paths are listed one by one)
      voice-recorder = {
        description = "Voice samples from the Satellite1, only in recording mode";
        wantedBy = [ "multi-user.target" ];
        serviceConfig = {
          ExecStart = lib.escapeShellArgs (
            [
              "${pkgs.python3.withPackages (ps: [ ps.wyoming ])}/bin/python3"
              "${recorderSource}/recorder.py"
              "--uri"
              "tcp://127.0.0.1:${toString recorderPort}"
              "--http-port"
              (toString recorderHttpPort)
              "--folder"
              "/var/lib/voice-samples"
              "--phrases"
              "${recorderSource}/phrases.json"
            ]
            ++ lib.concatMap (person: [
              "--person"
              person
            ]) (lib.attrNames config.frogswamp.people)
          );
          Restart = "on-failure";
          DynamicUser = true;
          StateDirectory = "voice-samples";
          StateDirectoryMode = "0700";
          MemoryMax = "256M";
          IPAddressAllow = "localhost";
          IPAddressDeny = "any";
          RestrictAddressFamilies = [
            "AF_INET"
            "AF_INET6"
            "AF_UNIX"
          ];
          ProtectSystem = "strict";
          ProtectHome = true;
          PrivateTmp = true;
          PrivateDevices = true;
          NoNewPrivileges = true;
          ProtectProc = "invisible";
          ProtectKernelTunables = true;
          ProtectKernelModules = true;
          ProtectKernelLogs = true;
          ProtectControlGroups = true;
          ProtectClock = true;
          ProtectHostname = true;
          RestrictNamespaces = true;
          RestrictRealtime = true;
          RestrictSUIDSGID = true;
          LockPersonality = true;
          SystemCallArchitectures = "native";
          SystemCallFilter = [
            "@system-service"
            "~@privileged"
          ];
          CapabilityBoundingSet = "";
          UMask = "0077";
          InaccessiblePaths = [
            "-/var/lib/home-assistant"
            "-/var/lib/voice-agent"
            "-/run/secrets"
            "-/run/credentials"
            "-/etc/nixos"
          ];
        };
      };

      # the socket folder is made when the bridge starts; HA's container must mount it after that
      podman-home-assistant = lib.mkIf config.frogswamp.homeAssistant.enable {
        after = [ "voice-bridge.service" ];
        wants = [ "voice-bridge.service" ];
      };

      # After DynamicUser the state folder is owned by nobody, and systemd then only maps it inside
      # the unit, so even a "+" command there can't fix it. This runs outside the unit.
      voice-agent-state = {
        description = "Give the voice bridge's state folder to its static user";
        serviceConfig.Type = "oneshot";
        script = ''
          if [ -L ${stateDir} ] && [ -d /var/lib/private/voice-agent ]; then
            ${pkgs.coreutils}/bin/rm ${stateDir}
            ${pkgs.coreutils}/bin/mv /var/lib/private/voice-agent ${stateDir}
          fi
          if [ -d ${stateDir} ]; then
            ${pkgs.coreutils}/bin/chown -R voice-agent:voice-bridge ${stateDir}
            ${pkgs.coreutils}/bin/chmod 0700 ${stateDir}
          fi
        '';
      };

      voice-bridge = {
        description = "Voice bridge: HA voice requests to Claude Code";
        wantedBy = [ "multi-user.target" ];
        after = [
          "network-online.target"
          "voice-agent-state.service"
        ];
        wants = [ "network-online.target" ];
        requires = [ "voice-agent-state.service" ];
        preStart = ''
          mkdir -p ${stateDir}/work/.claude ${stateDir}/claude ${stateDir}/reports
          ln -sfn ${./skills} ${stateDir}/work/.claude/skills
        '';
        serviceConfig = {
          ExecStart = "${pkgs.python3}/bin/python3 ${bridgeSource}/bridge.py --config ${bridgeConfig}";
          Restart = "on-failure";
          User = "voice-agent";
          # the group makes the socket folder reachable for the Telegram bot
          Group = "voice-bridge";
          StateDirectory = "voice-agent";
          # Claude's transcripts are in there; the socket mode is set by the bridge itself
          StateDirectoryMode = "0700";
          UMask = "0077";
          RuntimeDirectory = "voice-agent";
          RuntimeDirectoryMode = "0750";
          # HA's container keeps the folder mounted, it must stay the same folder across restarts
          RuntimeDirectoryPreserve = true;
          LoadCredential = [
            "claude_token:${cfg.claudeTokenFile}"
            "ha_token:${cfg.haTokenFile}"
          ];
          # what DynamicUser used to give
          RemoveIPC = true;
          RestrictSUIDSGID = true;
          ProtectSystem = "strict";
          ProtectHome = true;
          PrivateTmp = true;
          NoNewPrivileges = true;
          ProtectProc = "invisible";
          ProtectKernelTunables = true;
          ProtectKernelModules = true;
          ProtectKernelLogs = true;
          ProtectControlGroups = true;
          ProtectClock = true;
          ProtectHostname = true;
          PrivateDevices = true;
          RestrictNamespaces = true;
          RestrictRealtime = true;
          LockPersonality = true;
          SystemCallArchitectures = "native";
          CapabilityBoundingSet = "";
          InaccessiblePaths = [
            "-/var/lib/home-assistant"
            "-/run/secrets"
            "-/etc/nixos"
          ];
          RestrictAddressFamilies = [
            "AF_INET"
            "AF_INET6"
            "AF_UNIX"
          ];
        };
      };
    };
  };
}
