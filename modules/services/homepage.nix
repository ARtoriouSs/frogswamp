{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.frogswamp.homepage;
  addr = config.frogswamp.lan.publicAddress;
  link = port: "http://${addr}:${toString port}";
  local = port: "http://127.0.0.1:${toString port}";
  # Homepage only serves custom.css/custom.js from its config folder, so the wallpaper goes
  # into the stylesheet as a data URL, behind a dark veil that keeps the tiles readable
  wallpaper = ./homepage_frog.png;
  # newest backup time as "20.10 03:41", with a warning sign when older than 48 h
  lastBackup = repo: ''
    {% set t = as_timestamp(states('sensor.backup_last_${repo}'), none) %}
    {%- if t %}{{ t | timestamp_custom('%d.%m %H:%M') }}{{ ' ⚠' if now().timestamp() - t > 48 * 3600 }}
    {%- else %}{{ states('sensor.backup_last_${repo}') }}{% endif %}'';
in
{
  options.frogswamp.homepage = {
    enable = lib.mkEnableOption "Homepage dashboard";
    environmentFile = lib.mkOption {
      type = lib.types.str;
      description = "Runtime env file with HOMEPAGE_VAR_{HA_TOKEN,JELLYFIN_KEY,RADARR_KEY,SONARR_KEY,PROWLARR_KEY,BAZARR_KEY,QBIT_PASSWORD,SEERR_KEY}";
    };
  };

  config = lib.mkIf cfg.enable {
    environment.etc."homepage-dashboard/custom.css".source = lib.mkForce (
      pkgs.runCommand "homepage-custom.css" { } ''
        {
          cat ${pkgs.writeText "custom.css" config.services.homepage-dashboard.customCSS}
          # on #__next: Homepage paints its theme colour on html, body and #__next, which covers the page
          printf 'html body #__next { background: linear-gradient(rgb(0 0 0 / 0.45), rgb(0 0 0 / 0.6)), url("data:image/png;base64,'
          base64 -w0 ${wallpaper}
          printf '") center / cover fixed no-repeat; }\n'
        } > $out
      ''
    );

    services.homepage-dashboard = {
      enable = true;
      listenPort = 8082;
      openFirewall = true;
      inherit (cfg) environmentFile;
      allowedHosts = lib.concatStringsSep "," [
        "${addr}:8082"
        "frogswamp:8082"
        "frogswamp.local:8082"
        "localhost:8082"
      ];

      customCSS = ''
        /* dark, mostly solid tiles with the wallpaper blurred behind them, so the light text stays readable */
        .service-card { background-color: rgb(23 23 23 / 0.82); backdrop-filter: blur(6px); }
        .service-card:hover { background-color: rgb(38 38 38 / 0.9); }
        /* the same for the top bar (CPU, memory, disks) and the bookmarks at the bottom (Docs, Admin) */
        #information-widgets { background-color: rgb(23 23 23 / 0.82); backdrop-filter: blur(6px); border-radius: 0.375rem; padding: 0.5rem 0.75rem; }
        .bookmark a { background-color: rgb(23 23 23 / 0.82); backdrop-filter: blur(6px); }
        .bookmark a:hover { background-color: rgb(38 38 38 / 0.9); }
      '';

      settings = {
        title = "frogswamp";
        description = "Home server";
        theme = "dark";
        color = "neutral";
        headerStyle = "boxed";
        statusStyle = "dot";
        hideVersion = true;
        useEqualHeights = true;
        target = "_blank";
        # a list keeps this order (an attribute set would come out sorted by name).
        # The parent's columns put its untitled subgroups side by side; each lists its tiles top to bottom
        layout = [
          {
            Home = {
              style = "row";
              columns = 2;
              Hub = {
                style = "column";
                header = false;
              };
              Control = {
                style = "column";
                header = false;
              };
            };
          }
          {
            Media = {
              style = "row";
              columns = 3;
              Downloads = {
                style = "column";
                header = false;
              };
              Arr = {
                style = "column";
                header = false;
              };
              Stream = {
                style = "column";
                header = false;
              };
            };
          }
          {
            Infrastructure = {
              style = "row";
              columns = 5;
            };
          }
        ];
        quicklaunch = {
          searchDescriptions = true;
          provider = "google";
        };
      };

      widgets = [
        {
          greeting = {
            text_size = "xl";
            text = "🐸 frogswamp";
          };
        }
        {
          datetime = {
            text_size = "l";
            format = {
              dateStyle = "long";
              timeStyle = "short";
              hour12 = false;
            };
          };
        }
        {
          openmeteo = {
            label = "Home";
            # City-level only (about ±5 km): top-bar widgets don't get HOMEPAGE_VAR_* substitution
            latitude = 52.2;
            longitude = 21.1;
            timezone = config.time.timeZone;
            units = "metric";
            cache = 15;
          };
        }
        {
          resources = {
            label = "System";
            cpu = true;
            memory = true;
            cputemp = true;
            uptime = true;
            units = "metric";
          };
        }
        {
          resources = {
            label = "System disk";
            disk = "/";
            expanded = true;
          };
        }
        {
          resources = {
            label = "Media";
            disk = "/srv/media";
            expanded = true;
          };
        }
      ];

      services = [
        {
          Home = [
            {
              Hub = [
                {
                  "Home Assistant" = {
                    href = link 8123;
                    icon = "home-assistant.png";
                    description = "Automations, devices, energy";
                    siteMonitor = local 8123;
                    widget = {
                      type = "homeassistant";
                      url = local 8123;
                      key = "{{HOMEPAGE_VAR_HA_TOKEN}}";
                      custom = [
                        {
                          template = "{{ states.light | selectattr('state', 'equalto', 'on') | list | length }}";
                          label = "lights on";
                        }
                        {
                          template = "{{ states.switch | selectattr('state', 'equalto', 'on') | list | length }}";
                          label = "switches on";
                        }
                        {
                          template = "{{ states.automation | selectattr('state', 'equalto', 'on') | list | length }}";
                          label = "automations";
                        }
                      ];
                    };
                  };
                }
              ];
            }
            {
              Control = [
                {
                  Zigbee2MQTT = {
                    href = link 8080;
                    icon = "zigbee2mqtt.png";
                    description = "Zigbee devices and pairing";
                    siteMonitor = local 8080;
                  };
                }
                {
                  # The page is not on the LAN, it opens through ssh -L 8645:localhost:8645, see modules/README.md
                  PS5-MQTT = {
                    href = "http://localhost:8645/";
                    icon = "mdi-sony-playstation";
                    description = "PS5 pairing";
                    siteMonitor = local 8645;
                  };
                }
              ];
            }
          ];
        }
        {
          # untitled columns: downloads + share, the Arr apps, streaming
          Media = [
            {
              Downloads = [
                {
                  qBittorrent = {
                    href = link 8090;
                    icon = "qbittorrent.png";
                    description = "Downloads (stops seeding when done)";
                    siteMonitor = local 8090;
                    widget = {
                      type = "qbittorrent";
                      url = local 8090;
                      username = config.frogswamp.adminUser;
                      password = "{{HOMEPAGE_VAR_QBIT_PASSWORD}}";
                    };
                  };
                }
                {
                  "Media share" = {
                    icon = "mdi-folder-network"; # no Samba icon in the dashboard-icons set
                    description = "smb://frogswamp.local/media (user pupsich)";
                  };
                }
              ];
            }
            {
              Arr = [
                {
                  Radarr = {
                    href = link 7878;
                    icon = "radarr.png";
                    description = "Movies";
                    siteMonitor = local 7878;
                    widget = {
                      type = "radarr";
                      url = local 7878;
                      key = "{{HOMEPAGE_VAR_RADARR_KEY}}";
                    };
                  };
                }
                {
                  Sonarr = {
                    href = link 8989;
                    icon = "sonarr.png";
                    description = "Shows (one season at a time)";
                    siteMonitor = local 8989;
                    widget = {
                      type = "sonarr";
                      url = local 8989;
                      key = "{{HOMEPAGE_VAR_SONARR_KEY}}";
                    };
                  };
                }
                {
                  Prowlarr = {
                    href = link 9696;
                    icon = "prowlarr.png";
                    description = "Indexers";
                    siteMonitor = local 9696;
                    widget = {
                      type = "prowlarr";
                      url = local 9696;
                      key = "{{HOMEPAGE_VAR_PROWLARR_KEY}}";
                    };
                  };
                }
                {
                  Bazarr = {
                    href = link 6767;
                    icon = "bazarr.png";
                    description = "Subtitles (RU, EN, PL)";
                    siteMonitor = local 6767;
                    widget = {
                      type = "bazarr";
                      url = local 6767;
                      key = "{{HOMEPAGE_VAR_BAZARR_KEY}}";
                    };
                  };
                }
              ];
            }
            {
              Stream = [
                {
                  Jellyfin = {
                    href = link 8096;
                    icon = "jellyfin.png";
                    description = "Movies and shows";
                    siteMonitor = local 8096;
                    widget = {
                      type = "jellyfin";
                      url = local 8096;
                      key = "{{HOMEPAGE_VAR_JELLYFIN_KEY}}";
                      enableBlocks = true;
                      enableNowPlaying = true;
                      showEpisodeNumber = true;
                    };
                  };
                }
                {
                  Jellyseerr = {
                    href = link config.frogswamp.seerr.port;
                    icon = "jellyseerr.png";
                    description = "Ask for a movie or a show";
                    siteMonitor = local config.frogswamp.seerr.port;
                    widget = {
                      type = "seerr";
                      url = local config.frogswamp.seerr.port;
                      key = "{{HOMEPAGE_VAR_SEERR_KEY}}";
                      fields = [
                        "pending"
                        "processing"
                        "available"
                      ];
                    };
                  };
                }
                {
                  "Ace Stream" = {
                    href = link 8093;
                    icon = "mdi-soccer";
                    description = "Ace Stream matches → TV (Chromecast or Kodi)";
                    siteMonitor = local 8093;
                  };
                }
              ];
            }
          ];
        }
        {
          Infrastructure = [
            {
              # the backup-status job publishes these HA sensors (modules/backup.nix)
              Backups = {
                icon = "mdi-backup-restore";
                description = "A400 disk + Backblaze B2, nightly";
                widget = {
                  type = "homeassistant";
                  url = local 8123;
                  key = "{{HOMEPAGE_VAR_HA_TOKEN}}";
                  custom = [
                    {
                      template = "{% set d = states('sensor.backup_disk') %}{{ d }}{% if d == 'mounted' %} · {{ state_attr('sensor.backup_disk', 'used_percent') }}% used{% endif %}";
                      label = "A400 disk";
                    }
                    {
                      template = lastBackup "local";
                      label = "last on A400";
                    }
                    {
                      template = lastBackup "b2";
                      label = "last on B2";
                    }
                  ];
                };
              };
            }
            {
              Grafana = {
                href = link config.frogswamp.monitoring.port;
                icon = "grafana.png";
                description = "Server metrics: CPU, memory per service, disks";
                siteMonitor = local config.frogswamp.monitoring.port;
              };
            }
            {
              Router = {
                href = "http://192.168.101.1";
                icon = "router.png";
                description = "LAN, DHCP pool .100–.254";
                siteMonitor = "http://192.168.101.1";
              };
            }
            {
              Printer = {
                href = "http://192.168.101.103";
                icon = "mdi-printer";
                description = "HP Tango X, office (192.168.101.103)";
                siteMonitor = "http://192.168.101.103";
              };
            }
            {
              # the web UI asks for its password (just secret tasmota_balcony_plug_web_ui/password)
              "Balcony plug" = {
                href = "http://192.168.101.144";
                icon = "tasmota.png";
                description = "NOUS A4T, Tasmota (192.168.101.144)";
                siteMonitor = "http://192.168.101.144";
              };
            }
            {
              Tailscale = {
                href = "https://login.tailscale.com/admin/machines";
                icon = "tailscale.png";
                description = "Remote access, subnet route";
              };
            }
            {
              "Backblaze B2" = {
                href = "https://secure.backblaze.com/b2_buckets.htm";
                icon = "backblaze.png";
                description = "Off-site backups (frogswamp-backup)";
              };
            }
            {
              "Frogswamp Google Cloud" = {
                href = "https://console.cloud.google.com/welcome?authuser=1&project=frogswamp&supportedpurview=project,organizationId,folder";
                icon = "google-cloud.png";
                description = "Google Health API project";
              };
            }
            {
              "GitHub repo" = {
                href = "https://github.com/ARtoriouSs/frogswamp";
                icon = "github.png";
                description = "Infrastructure as code";
              };
            }
          ];
        }
      ];

      bookmarks = [
        {
          Documentation = [
            {
              "Home Assistant docs" = [
                {
                  abbr = "HA";
                  href = "https://www.home-assistant.io/docs/";
                }
              ];
            }
            {
              "Zigbee2MQTT devices" = [
                {
                  abbr = "Z2";
                  href = "https://www.zigbee2mqtt.io/supported-devices/";
                }
              ];
            }
            {
              "Jellyfin docs" = [
                {
                  abbr = "JF";
                  href = "https://jellyfin.org/docs/";
                }
              ];
            }
            {
              "NixOS options" = [
                {
                  abbr = "NX";
                  href = "https://search.nixos.org/options";
                }
              ];
            }
            {
              "TRaSH Guides" = [
                {
                  abbr = "TG";
                  href = "https://trash-guides.info/";
                }
              ];
            }
            {
              "Servarr wiki" = [
                {
                  abbr = "SV";
                  href = "https://wiki.servarr.com/";
                }
              ];
            }
            {
              "Homepage docs" = [
                {
                  abbr = "HP";
                  href = "https://gethomepage.dev/";
                }
              ];
            }
          ];
        }
        {
          Admin = [
            {
              "Tailscale admin" = [
                {
                  abbr = "TS";
                  href = "https://login.tailscale.com/admin";
                }
              ];
            }
            {
              "Backblaze" = [
                {
                  abbr = "B2";
                  href = "https://secure.backblaze.com/b2_buckets.htm";
                }
              ];
            }
            {
              "Google Cloud" = [
                {
                  abbr = "GC";
                  href = "https://console.cloud.google.com/welcome?authuser=1&project=frogswamp&supportedpurview=project,organizationId,folder";
                }
              ];
            }
            {
              "GitHub" = [
                {
                  abbr = "GH";
                  href = "https://github.com/ARtoriouSs/frogswamp";
                }
              ];
            }
          ];
        }
      ];
    };
  };
}
