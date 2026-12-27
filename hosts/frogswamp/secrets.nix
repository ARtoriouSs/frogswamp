{ config, lib, ... }:
{
  sops = {
    defaultSopsFile = ../../secrets/frogswamp.yaml;
    templates = lib.mkMerge [
      # The Arr apps take their API key only as an environment variable
      (lib.mkIf config.frogswamp.arr.enable (
        lib.genAttrs [ "radarr" "sonarr" "prowlarr" ] (app: {
          content = "${lib.toUpper app}__AUTH__APIKEY=${config.sops.placeholder."arr/${app}_api_key"}\n";
          restartUnits = [ "${app}.service" ];
        })
      ))
      (lib.mkIf config.frogswamp.ps5Mqtt.enable {
        "ps5-mqtt.env" = {
          content = "MQTT_PASSWORD=${config.sops.placeholder."mosquitto/ps5_password"}\n";
          restartUnits = [ "podman-ps5-mqtt.service" ];
        };
      })
      # Homepage widget credentials, assembled from the single-value secrets
      (lib.mkIf config.frogswamp.homepage.enable {
        "homepage.env" = {
          content = lib.concatStrings (
            lib.mapAttrsToList (var: secret: "HOMEPAGE_VAR_${var}=${config.sops.placeholder.${secret}}\n") (
              {
                HA_TOKEN = "home_assistant/api_token";
                JELLYFIN_KEY = "jellyfin/api_key";
                RADARR_KEY = "arr/radarr_api_key";
                SONARR_KEY = "arr/sonarr_api_key";
                PROWLARR_KEY = "arr/prowlarr_api_key";
                BAZARR_KEY = "arr/bazarr_api_key";
                QBIT_PASSWORD = "arr/ui_password";
              }
              // lib.optionalAttrs config.frogswamp.seerr.enable {
                SEERR_KEY = "arr/seer_api_key";
              }
            )
          );
          restartUnits = [ "homepage-dashboard.service" ];
        };
      })
      # HA's secrets.yaml: the stored one plus the keys kept as their own secrets
      (lib.mkIf config.frogswamp.homeAssistant.enable {
        "ha-secrets.yaml" = {
          content = ''
            ${config.sops.placeholder."home_assistant/secrets_yaml"}
            govee_api_key: ${config.sops.placeholder."govee/api_key"}
          '';
          restartUnits = [ "podman-home-assistant.service" ];
        };
      })
    ];
    age.sshKeyPaths = [ "/etc/ssh/ssh_host_ed25519_key" ];
    secrets = lib.mkMerge [
      {
        "admin/password_hash".neededForUsers = true;
      }
      (lib.mkIf config.frogswamp.tailscale.enable {
        "tailscale/oauth_secret" = { };
      })
      (lib.mkIf config.frogswamp.ps5Mqtt.enable {
        "mosquitto/ps5_password" = { };
      })
      (lib.mkIf config.frogswamp.mqtt.enable {
        "mosquitto/ha_password" = { };
        "mosquitto/z2m_password" = { };
        "mosquitto/tasmota_password" = { };
        "zigbee2mqtt/mqtt_password" = {
          key = "mosquitto/z2m_password";
          owner = "zigbee2mqtt";
        };
        "zigbee2mqtt/frontend_token" = {
          owner = "zigbee2mqtt";
          restartUnits = [ "zigbee2mqtt.service" ];
        };
      })
      (lib.mkIf config.frogswamp.homeAssistant.enable {
        "home_assistant/secrets_yaml" = { };
        "govee/api_key" = { };
      })
      (lib.mkIf config.frogswamp.samba.enable {
        "samba/password".restartUnits = [ "samba-set-password.service" ];
      })
      (lib.mkIf (config.frogswamp.backup.local.enable || config.frogswamp.backup.b2.enable) {
        "restic/password" = { };
      })
      (lib.mkIf config.frogswamp.backup.b2.enable {
        "restic/b2_env" = { };
      })
      (lib.mkIf config.frogswamp.qbittorrent.enable {
        "arr/ui_password" = { };
        "qbittorrent/webui_password_hash" = {
          owner = "qbittorrent"; # read by the service's own ExecStartPre
          restartUnits = [ "qbittorrent.service" ];
        };
      })
      (lib.mkIf config.frogswamp.arr.enable {
        "arr/radarr_api_key" = { };
        "arr/sonarr_api_key" = { };
        "arr/prowlarr_api_key" = { };
        "arr/bazarr_api_key".owner = "bazarr"; # read by Bazarr's own ExecStartPre
      })
      (lib.mkIf
        (
          config.frogswamp.homeAssistant.enable
          || config.frogswamp.mediaProvision.enable
          || config.frogswamp.mediaJanitor.enable
          || config.frogswamp.mediaNotify.enable
          || config.frogswamp.football.enable
          || config.frogswamp.backup.local.enable
          || config.frogswamp.backup.b2.enable
        )
        {
          # a new key lets media-provision create the Jellyfin libraries without a reboot
          "jellyfin/api_key".restartUnits =
            lib.optional config.frogswamp.mediaProvision.enable "media-provision.service";
          "home_assistant/api_token" = { };
        }
      )
      (lib.mkIf
        (
          config.frogswamp.seerr.enable
          && (config.frogswamp.homepage.enable || config.frogswamp.mediaNotify.enable)
        )
        {
          # for the Homepage widget and media-notify, Seerr keeps its own key in its state
          "arr/seer_api_key" = { };
        }
      )
      (lib.mkIf config.frogswamp.football.enable {
        "kodi/password" = { };
      })
      (lib.mkIf config.frogswamp.voice.enable {
        "voice/claude_oauth_token".restartUnits = [ "voice-bridge.service" ];
        "voice/ha_token".restartUnits = [ "voice-bridge.service" ];
      })
      (lib.mkIf config.frogswamp.workCalendar.enable {
        "work_calendar/ical_url".restartUnits = [ "work-calendar.service" ];
        "work_calendar/email".restartUnits = [ "work-calendar.service" ];
      })
      (lib.mkIf config.frogswamp.nutrition.enable (
        lib.genAttrs
          [
            "notion/token"
            "notion/meals_source"
            "google_cloud/client_id"
            "google_cloud/client_secret"
            "google_cloud/nutrition_refresh_token"
          ]
          (_: {
            restartUnits = [ "nutrition-sync.service" ];
          })
      ))
      (lib.mkIf config.frogswamp.telegram.enable (
        # voice/ha_token too: the bot reads it even when the voice module is off
        lib.genAttrs
          [
            "telegram/bot_token"
            "telegram/owner_id"
            "telegram/partner_id"
            "voice/ha_token"
          ]
          (_: {
            restartUnits = [ "telegram-bot.service" ];
          })
      ))
      (lib.mkIf config.frogswamp.monitoring.enable {
        "grafana/username" = {
          owner = "grafana";
          restartUnits = [ "grafana.service" ];
        };
        "grafana/password" = {
          owner = "grafana";
          restartUnits = [ "grafana.service" ];
        };
        "grafana/secret_key" = {
          owner = "grafana";
          restartUnits = [ "grafana.service" ];
        };
        # its own non-admin, local-only HA user, read by Prometheus for the HA charts
        "prometheus/ha_token" = {
          owner = "prometheus";
          restartUnits = [ "prometheus.service" ];
        };
      })
      # notion/token is also in the nutrition block; the two restartUnits lists merge
      (lib.mkIf config.frogswamp.carLog.enable (
        lib.genAttrs [ "notion/token" "car_log/notion_source" ] (_: {
          restartUnits = [ "car-log-sync.service" ];
        })
      ))
      # Later tasks append blocks here, one per module:
      # (lib.mkIf config.frogswamp.<module>.enable { ... })
    ];
  };

  frogswamp = {
    adminPasswordHashFile = lib.mkDefault config.sops.secrets."admin/password_hash".path;
    tailscale.authKeyFile = lib.mkDefault config.sops.secrets."tailscale/oauth_secret".path;
    mqtt = {
      haPasswordFile = lib.mkDefault config.sops.secrets."mosquitto/ha_password".path;
      z2mPasswordFile = lib.mkDefault config.sops.secrets."mosquitto/z2m_password".path;
      lanClients.tasmota.passwordFile =
        lib.mkDefault
          config.sops.secrets."mosquitto/tasmota_password".path;
      ps5PasswordFile = lib.mkIf config.frogswamp.ps5Mqtt.enable (
        lib.mkDefault config.sops.secrets."mosquitto/ps5_password".path
      );
      zigbee2mqtt = {
        passwordFile = lib.mkDefault config.sops.secrets."zigbee2mqtt/mqtt_password".path;
        frontendTokenFile = lib.mkDefault config.sops.secrets."zigbee2mqtt/frontend_token".path;
      };
    };
    homeAssistant = {
      secretsFile = lib.mkDefault config.sops.templates."ha-secrets.yaml".path;
      haTokenFile = lib.mkDefault config.sops.secrets."home_assistant/api_token".path;
    };
    monitoring = {
      adminUserFile = lib.mkDefault config.sops.secrets."grafana/username".path;
      adminPasswordFile = lib.mkDefault config.sops.secrets."grafana/password".path;
      secretKeyFile = lib.mkDefault config.sops.secrets."grafana/secret_key".path;
      haTokenFile = lib.mkDefault config.sops.secrets."prometheus/ha_token".path;
    };
    jellyfin.apiKeyFile = lib.mkDefault config.sops.secrets."jellyfin/api_key".path;
    samba.passwordFile = lib.mkDefault config.sops.secrets."samba/password".path;
    homepage.environmentFile = lib.mkDefault config.sops.templates."homepage.env".path;
    ps5Mqtt.environmentFile = lib.mkDefault config.sops.templates."ps5-mqtt.env".path;
    backup = {
      passwordFile = lib.mkDefault config.sops.secrets."restic/password".path;
      haTokenFile = lib.mkDefault config.sops.secrets."home_assistant/api_token".path;
      # Only evaluated when B2 is enabled (the secret exists only then)
      b2.environmentFile = lib.mkDefault config.sops.secrets."restic/b2_env".path;
    };
    qbittorrent.webuiPasswordHashFile =
      lib.mkDefault
        config.sops.secrets."qbittorrent/webui_password_hash".path;
    arr = {
      environmentFiles = lib.genAttrs [ "radarr" "sonarr" "prowlarr" ] (
        app: lib.mkDefault config.sops.templates.${app}.path
      );
      apiKeyFiles = lib.genAttrs [ "radarr" "sonarr" "prowlarr" "bazarr" ] (
        app: lib.mkDefault config.sops.secrets."arr/${app}_api_key".path
      );
    };
    football = {
      kodi.passwordFile = lib.mkDefault config.sops.secrets."kodi/password".path;
      haTokenFile = lib.mkDefault config.sops.secrets."home_assistant/api_token".path;
    };
    mediaProvision = {
      uiPasswordFile = lib.mkDefault config.sops.secrets."arr/ui_password".path;
      jellyfinApiKeyFile = lib.mkDefault config.sops.secrets."jellyfin/api_key".path;
    };
    mediaJanitor = {
      qbittorrentPasswordFile = lib.mkDefault config.sops.secrets."arr/ui_password".path;
      jellyfinApiKeyFile = lib.mkDefault config.sops.secrets."jellyfin/api_key".path;
      haTokenFile = lib.mkDefault config.sops.secrets."home_assistant/api_token".path;
    };
    mediaNotify = {
      haTokenFile = lib.mkDefault config.sops.secrets."home_assistant/api_token".path;
      seerrApiKeyFile = lib.mkDefault config.sops.secrets."arr/seer_api_key".path;
      qbittorrentPasswordFile = lib.mkDefault config.sops.secrets."arr/ui_password".path;
    };
    voice = {
      claudeTokenFile = lib.mkDefault config.sops.secrets."voice/claude_oauth_token".path;
      haTokenFile = lib.mkDefault config.sops.secrets."voice/ha_token".path;
    };
    workCalendar = {
      urlFile = lib.mkDefault config.sops.secrets."work_calendar/ical_url".path;
      emailFile = lib.mkDefault config.sops.secrets."work_calendar/email".path;
    };
    nutrition = {
      notionTokenFile = lib.mkDefault config.sops.secrets."notion/token".path;
      notionMealsSourceFile = lib.mkDefault config.sops.secrets."notion/meals_source".path;
      googleClientIdFile = lib.mkDefault config.sops.secrets."google_cloud/client_id".path;
      googleClientSecretFile = lib.mkDefault config.sops.secrets."google_cloud/client_secret".path;
      googleRefreshTokenFile =
        lib.mkDefault
          config.sops.secrets."google_cloud/nutrition_refresh_token".path;
    };
    carLog = {
      notionTokenFile = lib.mkDefault config.sops.secrets."notion/token".path;
      notionSourceFile = lib.mkDefault config.sops.secrets."car_log/notion_source".path;
    };
    telegram = {
      tokenFile = lib.mkDefault config.sops.secrets."telegram/bot_token".path;
      ownerIdFile = lib.mkDefault config.sops.secrets."telegram/owner_id".path;
      partnerIdFile = lib.mkDefault config.sops.secrets."telegram/partner_id".path;
      # the bot uses the same non-admin HA user as the voice bridge
      haTokenFile = lib.mkDefault config.sops.secrets."voice/ha_token".path;
    };
    # Later tasks add their secret file options here.
  };
}
