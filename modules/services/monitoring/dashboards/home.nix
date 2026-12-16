# HA states read by Prometheus through HA's `prometheus:` integration (see its filter in configuration.yaml).
# Queries use entity ids, so a renamed entity needs its query changed here too
{ lib }:
let
  p = import ./panels.nix { inherit lib; };

  ha = metric: selector: "homeassistant_${metric}{${selector}}";
  entity = id: ''entity="${id}"'';
  entities = regex: ''entity=~"${regex}"'';
  anyOn = ids: "max(${ha "binary_sensor_state" (entities (lib.concatStringsSep "|" ids))})";
  # "sensor.office_window_offline_day" shown as "office_window"
  shortName = expr: pattern: ''label_replace(${expr}, "short", "$1", "entity", "${pattern}")'';

  rooms = [
    {
      key = "living_room";
      name = "Living room";
      heating = [
        "binary_sensor.heating_living_room_balcony_trv"
        "binary_sensor.heating_living_room_kitchen_trv"
      ];
      windows = [ "binary_sensor.window_open_living_room" ];
    }
    {
      key = "bedroom";
      name = "Bedroom";
      heating = [ "binary_sensor.heating_bedroom_trv" ];
      windows = [ "binary_sensor.bedroom_window_sensor_contact" ];
    }
    {
      key = "office";
      name = "Office";
      heating = [ "binary_sensor.heating_office_trv" ];
      windows = [ "binary_sensor.office_window_sensor_contact" ];
    }
    {
      key = "master_bathroom";
      name = "Master bathroom";
      heating = [
        "binary_sensor.heating_floor_master"
        "binary_sensor.heating_towel_master"
      ];
      windows = [ ];
    }
    {
      key = "guest_bathroom";
      name = "Guest bathroom";
      heating = [
        "binary_sensor.heating_floor_guest"
        "binary_sensor.heating_towel_guest"
      ];
      windows = [ ];
    }
  ];

  # temperature against the target, with heating and open windows as bands behind
  roomPanel =
    i: room:
    p.timeseries {
      title = room.name;
      gridPos = p.pos (if lib.mod i 2 == 0 then 0 else 12) (10 + 8 * (i / 2)) 12 8;
      unit = "celsius";
      defaults.decimals = 1;
      legendCalcs = [
        "min"
        "max"
        "lastNotNull"
      ];
      sortBy = "Last *";
      targets = [
        (p.query (ha "sensor_temperature_celsius" (entity "sensor.room_temperature_${room.key}")) "Temperature")
        (p.query (ha "sensor_temperature_celsius" (entity "sensor.room_target_now_${room.key}")) "Target")
        (p.query (anyOn room.heating) "Heating")
      ]
      ++ lib.optional (room.windows != [ ]) (p.query (anyOn room.windows) "Window open");
      overrides = [
        (p.byName "Target" {
          "custom.lineStyle" = {
            fill = "dash";
            dash = [
              6
              4
            ];
          };
          "custom.lineInterpolation" = "stepAfter";
          "custom.fillOpacity" = 0;
          color = {
            mode = "fixed";
            fixedColor = "green";
          };
        })
        (p.byName "Heating" (p.band "orange"))
        (p.byName "Window open" (p.band "blue"))
      ];
    };

  climate = [
    (p.row "Climate" 0)
    (p.timeseries {
      title = "Room temperatures";
      gridPos = p.pos 0 1 24 9;
      unit = "celsius";
      defaults.decimals = 1;
      legendCalcs = [
        "min"
        "max"
        "lastNotNull"
      ];
      targets = [
        (p.query (ha "sensor_temperature_celsius" (entities "sensor.room_temperature_.*")) "{{friendly_name}}")
        (p.query (ha "sensor_temperature_celsius" (entity "sensor.outside_temperature")) "Outside")
      ];
      overrides = [
        (p.byName "Outside" {
          "custom.axisPlacement" = "right";
          "custom.lineStyle" = {
            fill = "dash";
            dash = [
              6
              4
            ];
          };
          color = {
            mode = "fixed";
            fixedColor = "blue";
          };
        })
      ];
    })
  ]
  ++ lib.imap0 roomPanel rooms
  ++ [
    (p.timeseries {
      title = "Humidity";
      gridPos = p.pos 12 26 12 8;
      unit = "percent";
      targets = [ (p.query (ha "sensor_humidity_percent" "") "{{friendly_name}}") ];
    })
    # one bar per day: the day's last "heating today" value, which resets at midnight
    (p.timeseries {
      title = "Heating hours per day";
      gridPos = p.pos 0 34 12 8;
      unit = "h";
      legendCalcs = [
        "mean"
        "sum"
      ];
      sortBy = "Total";
      custom = {
        drawStyle = "bars";
        fillOpacity = 80;
        stacking.mode = "normal";
      };
      targets = [
        (p.query "max_over_time(${ha "sensor_duration_h" (entities "sensor.*_heating_today")}[$__interval])" "{{friendly_name}}")
      ];
      extra = {
        interval = "1d";
        timeFrom = "30d";
      };
    })
    (p.timeseries {
      title = "Fridge and freezer";
      gridPos = p.pos 12 34 12 8;
      unit = "celsius";
      targets = [
        (p.query (ha "sensor_temperature_celsius" (entities "sensor.living_room_refrigerator_.*")) "{{friendly_name}}")
      ];
      extra.options.legend = {
        displayMode = "list";
        placement = "bottom";
      };
    })
  ];

  cost = ha "sensor_unit_zu0x142";
  costByDevice = cost ''entity=~"sensor.*_cost_month", entity!~"sensor.(climate|devices|fixed)_cost_month"'';
  offlineToday =
    ha "sensor_unit_percent" ''entity=~"sensor.*_offline_day", entity!~"sensor.(pc|ps5|laptop|tv)_offline_day"''
    + " > 0";
  energy = [
    (p.row "Energy" 42)
    # the sums (heating, blinds, standby) are left out, they would count devices twice
    (p.timeseries {
      title = "Power by device";
      gridPos = p.pos 0 43 24 10;
      unit = "watt";
      legendCalcs = [
        "mean"
        "max"
      ];
      sortBy = "Mean";
      custom = {
        fillOpacity = 60;
        stacking.mode = "normal";
      };
      targets = [
        (p.query (ha "sensor_power_w" ''entity!~"sensor.(heating|blinds|all_standby)_power"'') "{{friendly_name}}")
      ];
    })
    (p.bars {
      title = "Cost this month by device";
      gridPos = p.pos 0 53 12 10;
      defaults.unit = "suffix: zł";
      defaults.decimals = 2;
      targets = [
        (p.instant "sort_desc(${shortName costByDevice "sensor\\\\.(.*)_cost_month"})" "{{short}}")
      ];
    })
    (p.stat {
      title = "This month";
      gridPos = p.pos 12 53 12 4;
      defaults = {
        unit = "suffix: zł";
        decimals = 0;
      };
      targets = [
        (p.query (cost (entity "sensor.climate_cost_month")) "Heating")
        (p.query (cost (entity "sensor.devices_cost_month")) "Devices")
        (p.query (cost (entity "sensor.fixed_cost_month")) "Fixed fees")
      ];
    })
    # the only chart that mixes HA and the server's own metrics
    (p.timeseries {
      title = "Server power and CPU";
      gridPos = p.pos 12 57 12 6;
      unit = "watt";
      targets = [
        (p.query (ha "sensor_power_w" (entity "sensor.server_power")) "Server power")
        (p.query ''(1 - avg(rate(node_cpu_seconds_total{mode="idle"}[$__rate_interval]))) * 100'' "CPU")
      ];
      overrides = [
        (p.byName "CPU" {
          unit = "percent";
          "custom.axisPlacement" = "right";
        })
      ];
    })
  ];

  network = [
    (p.row "Network and devices" 63)
    (p.timeseries {
      title = "Speedtest";
      gridPos = p.pos 0 64 12 8;
      unit = "Mbits";
      custom.showPoints = "always";
      targets = [
        (p.query (ha "sensor_data_rate_mbit_per_s" (entities "sensor.speedtest_.*")) "{{friendly_name}}")
        (p.query (ha "sensor_duration_ms" (entity "sensor.speedtest_ping")) "Ping")
      ];
      overrides = [
        (p.byName "Ping" {
          unit = "ms";
          "custom.axisPlacement" = "right";
        })
      ];
    })
    (p.timeseries {
      title = "qBittorrent";
      gridPos = p.pos 12 64 12 8;
      unit = "MBs";
      targets = [
        (p.query (ha "sensor_data_rate_mb_per_s" (entities "sensor.qbittorrent_.*")) "{{friendly_name}}")
      ];
    })
    (p.stateTimeline {
      title = "Who is home and what runs";
      gridPos = p.pos 0 72 24 7;
      targets = [
        (p.query (ha "person_state" "") "{{friendly_name}}")
        (p.query (ha "binary_sensor_state" (entities "binary_sensor.(washing_machine_running|dryer_running|ps5_online)")) "{{friendly_name}}")
      ];
      mappings = p.valueMap {
        "0" = [
          "off"
          "transparent"
        ];
        "1" = [
          "on"
          "orange"
        ];
      };
      overrides = [
        (p.byRegexp "^(Aleksander|Natallia).*" {
          mappings = p.valueMap {
            "0" = [
              "away"
              "transparent"
            ];
            "1" = [
              "home"
              "green"
            ];
          };
        })
      ];
    })
    (p.timeseries {
      title = "Blinds (open %)";
      gridPos = p.pos 0 79 12 7;
      unit = "percent";
      custom.lineInterpolation = "stepAfter";
      targets = [ (p.query (ha "cover_position" "") "{{friendly_name}}") ];
    })
    # devices that are off on purpose most of the day (PC, PS5, laptop, TV) are left out
    (p.bars {
      title = "Offline today";
      gridPos = p.pos 12 79 12 7;
      unit = "percent";
      defaults.noValue = "All online";
      steps = [
        { color = "green"; }
        {
          color = "orange";
          from = 5;
        }
        {
          color = "red";
          from = 20;
        }
      ];
      targets = [
        (p.instant "sort_desc(${shortName offlineToday "sensor\\\\.(.*)_offline_day"})" "{{short}}")
      ];
    })
    (p.timeseries {
      title = "Batteries";
      gridPos = p.pos 0 86 24 8;
      unit = "percent";
      defaults = {
        min = 0;
        max = 100;
      };
      legendCalcs = [
        "min"
        "lastNotNull"
      ];
      sortBy = "Min";
      sortDesc = false;
      targets = [ (p.query (ha "sensor_battery_percent" "") "{{friendly_name}}") ];
      extra.timeFrom = "90d";
    })
    # The voice bridge's running totals (sensor.assistant_tokens_*, sensor.assistant_cost_*), whatever metric name
    # HA gives their units. Cost is at API prices, the subscription doesn't charge it
    (p.timeseries {
      title = "Assistant tokens per day";
      gridPos = p.pos 0 94 24 8;
      unit = "short";
      custom = {
        drawStyle = "bars";
        fillOpacity = 80;
        stacking.mode = "normal";
      };
      targets = [
        (p.query ''max(increase({__name__=~"homeassistant_sensor_.*", entity=~"sensor.assistant_tokens_(assist|telegram|report)"}[$__interval])) by (friendly_name)'' "{{friendly_name}}")
        (p.query ''max(increase({__name__=~"homeassistant_sensor_.*", entity="sensor.assistant_cost"}[$__interval]))'' "Cost, USD")
      ];
      overrides = [
        (p.byName "Cost, USD" {
          unit = "currencyUSD";
          "custom.axisPlacement" = "right";
          "custom.drawStyle" = "line";
          "custom.stacking" = {
            mode = "none";
          };
        })
      ];
      extra = {
        interval = "1d";
        timeFrom = "30d";
      };
    })
  ];
in
p.dashboard {
  uid = "frogswamp-home";
  title = "Home";
  from = "now-7d";
  panels = climate ++ energy ++ network;
}
