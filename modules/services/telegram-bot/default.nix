{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.frogswamp.telegram;
  fs = config.frogswamp;
  credentials = "/run/credentials/telegram-bot.service";
  inbox = "/srv/media/inbox";
  haUrl = "http://127.0.0.1:8123";
  voiceUnits = [
    "voice-bridge.service"
    "wyoming-faster-whisper-ru.service"
  ];

  source = lib.fileset.toSource {
    root = ./.;
    fileset = lib.fileset.fileFilter (file: file.hasExt "py" && !lib.hasPrefix "test_" file.name) ./.;
  };
  python = "${pkgs.python3}/bin/python3";

  botConfig = pkgs.writeText "telegram-bot.json" (
    builtins.toJSON {
      token_file = "${credentials}/token";
      owner_id_file = "${credentials}/owner_id";
      partner_id_file = "${credentials}/partner_id";
      ha_token_file = "${credentials}/ha_token";
      ha_url = haUrl;
      bridge_socket = "/run/voice-agent/bridge.sock";
      inherit inbox;
      state_file = "/var/lib/telegram-bot/access.json";
      replies_file = "/var/lib/telegram-bot/replies.json";
      notify_listen = "127.0.0.1:${toString cfg.notifyPort}";
      debug_log = cfg.debugLog;
      api_base = cfg.apiBase;
      stt_uri = cfg.sttUri;
      ffmpeg = "${pkgs.ffmpeg-headless}/bin/ffmpeg";
      lp = if fs.printing.enable then "${pkgs.cups}/bin/lp" else null;
      printer = if fs.printing.enable then fs.printing.queue else null;
      printer_entity = if fs.printing.enable then "sensor.office_printer" else null;
    }
  );
  # relative paths: the alert units run in their own credentials folder (WorkingDirectory = %d),
  # whose name has the unit's instance in it
  alertConfig = pkgs.writeText "telegram-alert.json" (
    builtins.toJSON {
      token_file = "token";
      owner_id_file = "owner_id";
      state_dir = "/var/lib/telegram-alert";
      ha_url = haUrl;
      api_base = cfg.apiBase;
    }
  );
  alert = command: "${python} ${source}/alert.py --config ${alertConfig} ${command}";

  # systemd.services can't be asked which units exist (that is infinite recursion),
  # so the units the default list names are checked by the flags of the modules that make them
  unitExists = {
    media-janitor = fs.mediaJanitor.enable;
    media-notify = fs.mediaNotify.enable;
    media-provision = fs.mediaProvision.enable;
    podman-home-assistant = fs.homeAssistant.enable;
    voice-bridge = fs.voice.enable;
    voice-agent-state = fs.voice.enable;
    zigbee2mqtt = fs.mqtt.enable && fs.mqtt.zigbee2mqtt.enable;
    mosquitto = fs.mqtt.enable;
    telegram-bot = true;
    football = fs.football.enable;
  };
  backupJobs = lib.filter (job: fs.backup.${job}.enable) [
    "local"
    "b2"
  ];
  hooked = lib.filter (unit: unitExists.${unit} or true) cfg.alertUnits;
  # these run and exit, so a good run is a clean exit; the others are fine once started again.
  # media-provision stays active after its run and retries on failure, so it is in the second group
  isOneshot =
    unit:
    lib.elem unit [
      "media-janitor"
      "media-notify"
      "voice-agent-state"
    ]
    || lib.hasPrefix "restic-backups-" unit;

  alertUnit = command: {
    description = "Telegram alert: %i ${command}";
    serviceConfig = {
      Type = "oneshot";
      # root: it reads the unit's journal
      ExecStart = alert "${command} %i";
      WorkingDirectory = "%d";
      StateDirectory = "telegram-alert";
      LoadCredential = [
        "token:${cfg.tokenFile}"
        "owner_id:${cfg.ownerIdFile}"
      ];
      ProtectSystem = "strict";
      ProtectHome = true;
      PrivateTmp = true;
      PrivateDevices = true;
      NoNewPrivileges = true;
      ProtectKernelTunables = true;
      ProtectKernelModules = true;
      ProtectControlGroups = true;
      RestrictAddressFamilies = [
        "AF_INET"
        "AF_INET6"
        "AF_UNIX"
      ];
    };
  };
in
{
  options.frogswamp.telegram = {
    enable = lib.mkEnableOption "private Telegram bot, failure alerts and an HA watchdog";
    tokenFile = lib.mkOption {
      type = lib.types.str;
      description = "Runtime path of the bot token from BotFather";
    };
    ownerIdFile = lib.mkOption {
      type = lib.types.str;
      description = "Runtime path of the owner's numeric Telegram ID";
    };
    partnerIdFile = lib.mkOption {
      type = lib.types.str;
      description = "Runtime path of the partner's numeric Telegram ID";
    };
    haTokenFile = lib.mkOption {
      type = lib.types.str;
      description = "Runtime path of the long-lived token of the non-admin HA user voice-agent";
    };
    notifyPort = lib.mkOption {
      type = lib.types.port;
      default = 8132;
      description = "Port on 127.0.0.1 where HA posts alerts for the bot to send";
    };
    debugLog = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = "Also log message text";
    };
    sttUri = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = if fs.voice.enable then "tcp://127.0.0.1:${toString fs.voice.stt.port}" else null;
      defaultText = lib.literalMD "the local Whisper of `frogswamp.voice` when it is on, else `null`";
      description = "Wyoming Whisper server for voice messages; null answers that speech recognition is down";
    };
    alertUnits = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [
        "media-janitor"
        "media-notify"
        "media-provision"
        "podman-home-assistant"
        "voice-bridge"
        # when it fails, voice-bridge only fails as a dependency, and that does not run OnFailure
        "voice-agent-state"
        "zigbee2mqtt"
        "mosquitto"
        "telegram-bot"
        "football"
      ]
      ++ map (job: "restic-backups-${job}") backupJobs;
      description = "Services that send a Telegram alert when they fail; the default ones get it only when their module is on. Every name must be a service some module defines";
    };
    apiBase = lib.mkOption {
      type = lib.types.str;
      default = "https://api.telegram.org";
      internal = true;
      description = "Telegram Bot API address, for tests";
    };
  };

  config = lib.mkIf cfg.enable {
    # the hooks alone would make a stub unit for a name nothing defines
    assertions = map (unit: {
      assertion = config.systemd.services.${unit}.serviceConfig ? ExecStart;
      message = "frogswamp.telegram.alertUnits: ${unit} is not a service any module defines";
    }) hooked;

    users.groups = {
      voice-bridge = { };
      # the inbox is shared over Samba with the media group
      media = { };
    };

    systemd = {
      tmpfiles.settings."10-telegram-inbox".${inbox}.d = {
        # setgid, so files the bot saves stay in the media group
        mode = "2775";
        user = "root";
        group = "media";
      };

      timers.ha-watchdog = lib.mkIf fs.homeAssistant.enable {
        wantedBy = [ "timers.target" ];
        timerConfig = {
          OnBootSec = "1min";
          OnUnitActiveSec = "1min";
        };
      };

      services = lib.mkMerge [
        {
          telegram-bot = {
            description = "Private Telegram bot: chat with the assistant, files, alerts";
            wantedBy = [ "multi-user.target" ];
            # soft: while Whisper is down the bot only says speech recognition is unavailable
            after = [
              "network-online.target"
            ]
            ++ lib.optionals fs.voice.enable voiceUnits
            ++ lib.optional fs.printing.enable "cups.socket";
            wants = [
              "network-online.target"
            ]
            ++ lib.optionals fs.voice.enable voiceUnits
            ++ lib.optional fs.printing.enable "cups.socket";
            serviceConfig = {
              ExecStart = "${python} ${source}/bot.py --config ${botConfig}";
              Restart = "on-failure";
              DynamicUser = true;
              StateDirectory = "telegram-bot";
              LoadCredential = [
                "token:${cfg.tokenFile}"
                "owner_id:${cfg.ownerIdFile}"
                "partner_id:${cfg.partnerIdFile}"
                "ha_token:${cfg.haTokenFile}"
              ];
              SupplementaryGroups = [
                "voice-bridge"
                "media"
              ];
              ReadWritePaths = [ inbox ];
              # saved files are group-writable, so the admin can manage them over Samba
              UMask = "0002";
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

          # never hooked themselves, so a failing alert can't start another one
          "telegram-alert@" = alertUnit "failed";
          "telegram-alert-ok@" = alertUnit "ok";
        }

        (lib.genAttrs hooked (
          unit:
          {
            onFailure = [ "telegram-alert@%n.service" ];
          }
          // (
            if isOneshot unit then
              { onSuccess = [ "telegram-alert-ok@%n.service" ]; }
            else
              {
                # "+": run as root outside the sandbox, the service's own user can't start units
                serviceConfig.ExecStartPost = [
                  "-+${pkgs.systemd}/bin/systemctl start --no-block telegram-alert-ok@%n.service"
                ];
              }
          )
        ))

        # its first runs fail while the apps migrate their databases; "direct" restarts skip OnFailure,
        # so only giving up alerts. With RestartSec=30 the default start limit is never hit, this one is
        (lib.mkIf (lib.elem "media-provision" hooked) {
          media-provision = {
            serviceConfig.RestartMode = "direct";
            unitConfig = {
              StartLimitIntervalSec = 600;
              StartLimitBurst = 5;
            };
          };
        })

        (lib.mkIf fs.homeAssistant.enable {
          ha-watchdog = {
            description = "Telegram alert when Home Assistant is down";
            serviceConfig = (alertUnit "watchdog").serviceConfig // {
              ExecStart = alert "watchdog";
            };
          };
        })
      ];
    };
  };
}
