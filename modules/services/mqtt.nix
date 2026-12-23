{
  config,
  lib,
  pkgs,
  utils,
  ...
}:
let
  cfg = config.frogswamp.mqtt;
  z2m = cfg.zigbee2mqtt;
  # systemd unit of the dongle (needs TAG+="systemd" in its udev rule), e.g. dev-zigbee.device
  dongleUnit = "${utils.escapeSystemdPath z2m.serialPort}.device";
in
{
  options.frogswamp.mqtt = {
    enable = lib.mkEnableOption "Mosquitto MQTT broker (+ Zigbee2MQTT)";
    haPasswordFile = lib.mkOption { type = lib.types.str; };
    z2mPasswordFile = lib.mkOption { type = lib.types.str; };
    ps5PasswordFile = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
    };
    lanPort = lib.mkOption {
      type = lib.types.port;
      default = 1884;
      description = "Port of the LAN listener for Wi-Fi devices. 1883 stays on localhost for HA and Z2M";
    };
    lanClients = lib.mkOption {
      default = { };
      description = "MQTT users for Wi-Fi devices (Tasmota, Shelly...), one per firmware family. Opens lanPort when not empty";
      type = lib.types.attrsOf (
        lib.types.submodule {
          options = {
            passwordFile = lib.mkOption { type = lib.types.str; };
            acl = lib.mkOption {
              type = lib.types.listOf lib.types.str;
              description = "Mosquitto ACL lines, e.g. \"readwrite tele/#\". Keep them to the family's own topics";
            };
          };
        }
      );
    };
    zigbee2mqtt = {
      enable = lib.mkOption {
        type = lib.types.bool;
        default = true;
      };
      package = lib.mkOption {
        type = lib.types.package;
        default = pkgs.zigbee2mqtt;
      };
      serialPort = lib.mkOption {
        type = lib.types.str;
        default = "";
        description = "Stable /dev/serial/by-id/... path of the Zigbee dongle.";
      };
      passwordFile = lib.mkOption {
        type = lib.types.str;
        default = cfg.z2mPasswordFile;
        description = "Copy of the z2m MQTT password readable by the zigbee2mqtt user.";
      };
      frontendTokenFile = lib.mkOption {
        type = lib.types.str;
        description = "Runtime path of the web UI token (readable by the zigbee2mqtt user); the UI asks for it once per browser";
      };
    };
  };

  config = lib.mkIf cfg.enable (
    lib.mkMerge [
      {
        services.mosquitto = {
          enable = true;
          listeners = [
            {
              address = "127.0.0.1";
              port = 1883;
              users = {
                ha = {
                  passwordFile = cfg.haPasswordFile;
                  acl = [ "readwrite #" ];
                };
                z2m = {
                  passwordFile = cfg.z2mPasswordFile;
                  acl = [ "readwrite #" ];
                };
              }
              // lib.optionalAttrs (cfg.ps5PasswordFile != null) {
                ps5 = {
                  passwordFile = cfg.ps5PasswordFile;
                  acl = [
                    "readwrite ps5-mqtt/#"
                    "readwrite homeassistant/#"
                  ];
                };
              };
            }
          ]
          # Separate listener: users are per listener, so ha and z2m can't log in from the LAN
          ++ lib.optional (cfg.lanClients != { }) {
            port = cfg.lanPort;
            users = lib.mapAttrs (_: client: { inherit (client) passwordFile acl; }) cfg.lanClients;
          };
        };
        networking.firewall.allowedTCPPorts = lib.optional (cfg.lanClients != { }) cfg.lanPort;
      }
      (lib.mkIf z2m.enable {
        services.zigbee2mqtt = {
          enable = true;
          inherit (z2m) package;
          settings = {
            homeassistant.enabled = true;
            # Without it a dead device keeps its last state in HA. Mains devices are pinged after 10 min of silence,
            # battery ones count as offline after 25 h without a message
            availability.enabled = true;
            # 11 sits under a neighbour's Wi-Fi channel 1. 25 is above our own Wi-Fi (fixed at 10, 20 MHz)
            advanced.channel = 25;
            serial = {
              port = z2m.serialPort;
              adapter = "ember";
            };
            mqtt = {
              server = "mqtt://127.0.0.1:1883";
              user = "z2m";
              password = "!secret.yaml mqtt_password";
            };
            frontend = {
              enabled = true;
              port = 8080;
              # without it anyone on the LAN can control every device and open pairing
              auth_token = "!secret.yaml frontend_token";
            };
          };
        };
        # Z2M reads `!secret.yaml` from its data dir; render it from the password file on every start
        # Wait for the dongle instead of crash-looping without it: start when it appears, stop when unplugged
        systemd.services.zigbee2mqtt = {
          bindsTo = [ dongleUnit ];
          wantedBy = [ dongleUnit ];
          after = [
            "mosquitto.service"
            dongleUnit
          ];
          serviceConfig.SupplementaryGroups = [ "dialout" ];
          preStart = lib.mkBefore ''
            # an empty token would leave the web UI open, so refuse to start
            token=$(cat ${z2m.frontendTokenFile})
            [ -n "$token" ] || { echo "empty frontend token" >&2; exit 1; }
            printf 'mqtt_password: "%s"\nfrontend_token: "%s"\n' "$(cat ${z2m.passwordFile})" "$token" \
              > ${config.services.zigbee2mqtt.dataDir}/secret.yaml
            chmod 600 ${config.services.zigbee2mqtt.dataDir}/secret.yaml
          '';
        };
        networking.firewall.allowedTCPPorts = [ 8080 ];
      })
    ]
  );
}
