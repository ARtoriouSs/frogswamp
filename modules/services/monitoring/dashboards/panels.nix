# Small builders for Grafana dashboard JSON, shared by the dashboards in this folder
{ lib }:
let
  refIds = lib.stringToCharacters "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
  withRefIds = lib.imap0 (i: t: { refId = builtins.elemAt refIds i; } // t);

  thresholdSteps = steps: {
    mode = "absolute";
    steps = map (s: {
      inherit (s) color;
      value = s.from or null;
    }) steps;
  };
in
rec {
  pos = x: y: w: h: {
    inherit
      x
      y
      w
      h
      ;
  };

  # `legend` is a Grafana legend template like "{{friendly_name}}"
  query = expr: legend: {
    inherit expr;
    legendFormat = legend;
  };
  instant = expr: legend: (query expr legend) // { instant = true; };

  # one series picked by its display name, for overrides
  byName = name: properties: {
    matcher = {
      id = "byName";
      options = name;
    };
    properties = lib.mapAttrsToList (id: value: { inherit id value; }) properties;
  };
  byRegexp = regexp: properties: {
    matcher = {
      id = "byRegexp";
      options = regexp;
    };
    properties = lib.mapAttrsToList (id: value: { inherit id value; }) properties;
  };

  # a 0/1 series drawn as a shaded band behind the other lines
  band = color: {
    "custom.axisPlacement" = "hidden";
    "custom.lineWidth" = 0;
    "custom.fillOpacity" = 20;
    "custom.lineInterpolation" = "stepAfter";
    "custom.axisSoftMax" = 1;
    min = 0;
    max = 1;
    unit = "none";
    color = {
      mode = "fixed";
      fixedColor = color;
    };
  };

  row = title: y: {
    type = "row";
    inherit title;
    gridPos = pos 0 y 24 1;
    collapsed = false;
    panels = [ ];
  };

  timeseries =
    {
      title,
      gridPos,
      targets,
      unit ? "none",
      defaults ? { },
      custom ? { },
      overrides ? [ ],
      legendCalcs ? [
        "max"
        "lastNotNull"
      ],
      sortBy ? "Max",
      sortDesc ? true,
      extra ? { },
    }:
    {
      inherit title gridPos;
      type = "timeseries";
      fieldConfig = {
        defaults = {
          inherit unit;
          custom = {
            fillOpacity = 10;
          }
          // custom;
        }
        // defaults;
        inherit overrides;
      };
      options = {
        legend = {
          displayMode = "table";
          placement = "right";
          calcs = legendCalcs;
          inherit sortBy sortDesc;
        };
        tooltip = {
          mode = "multi";
          sort = "desc";
        };
      };
      targets = withRefIds targets;
    }
    // extra;

  stat =
    {
      title,
      gridPos,
      targets,
      unit ? "none",
      steps ? [ { color = "green"; } ],
      defaults ? { },
      extra ? { },
    }:
    {
      inherit title gridPos;
      type = "stat";
      fieldConfig = {
        defaults = {
          inherit unit;
          thresholds = thresholdSteps steps;
        }
        // defaults;
        overrides = [ ];
      };
      options = {
        reduceOptions.calcs = [ "lastNotNull" ];
        # names only when there are several series
        textMode = "auto";
        colorMode = "value";
      };
      targets = withRefIds targets;
    }
    // extra;

  # horizontal bars of the latest value per series, in the order the query returns them
  bars =
    {
      title,
      gridPos,
      targets,
      unit ? "none",
      steps ? [ { color = "green"; } ],
      defaults ? { },
      extra ? { },
    }:
    {
      inherit title gridPos;
      type = "bargauge";
      fieldConfig = {
        defaults = {
          inherit unit;
          min = 0;
          thresholds = thresholdSteps steps;
        }
        // defaults;
        overrides = [ ];
      };
      options = {
        orientation = "horizontal";
        displayMode = "basic";
        showUnfilled = true;
        reduceOptions.calcs = [ "lastNotNull" ];
      };
      targets = withRefIds targets;
    }
    // extra;

  stateTimeline =
    {
      title,
      gridPos,
      targets,
      mappings,
      overrides ? [ ],
    }:
    {
      inherit title gridPos;
      type = "state-timeline";
      fieldConfig = {
        defaults = {
          inherit mappings;
          custom.fillOpacity = 80;
          color.mode = "fixed";
        };
        inherit overrides;
      };
      options = {
        showValue = "never";
        mergeValues = true;
        rowHeight = 0.8;
        legend.showLegend = false;
      };
      targets = withRefIds targets;
    };

  # 0/1 values shown as text and colour, e.g. valueMap { "0" = ["away" "transparent"]; "1" = ["home" "green"]; }
  valueMap = values: [
    {
      type = "value";
      options = lib.mapAttrs (_: v: {
        text = builtins.elemAt v 0;
        color = builtins.elemAt v 1;
      }) values;
    }
  ];

  dashboard =
    {
      uid,
      title,
      panels,
      from ? "now-24h",
      refresh ? "1m",
    }:
    {
      inherit uid title refresh;
      tags = [ "frogswamp" ];
      timezone = "browser";
      time = {
        inherit from;
        to = "now";
      };
      schemaVersion = 39;
      panels = lib.imap1 (i: p: p // { id = i; }) panels;
    };
}
