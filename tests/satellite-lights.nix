{ pkgs, ... }:
# The light signals of our Satellite1 firmware, and that the Notifications tab offers the same ones
pkgs.runCommandCC "test-satellite-lights"
  {
    nativeBuildInputs = [ pkgs.python3 ];
  }
  ''
    cp ${../firmware/satellite1/light_signals.h} light_signals.h
    cp ${../firmware/satellite1/test_light_signals.cpp} test_light_signals.cpp
    $CXX -std=c++20 -Wall -Wextra -Werror test_light_signals.cpp -o test_light_signals
    ./test_light_signals
    ./test_light_signals names > names
    python3 - names ${../modules/services/home-assistant/config/www/notification-settings.js} \
      ${../modules/services/home-assistant/config/custom_templates/notifications.jinja} <<'PY'
    import re, sys
    names = open(sys.argv[1]).read().split()
    column = open(sys.argv[2]).read().split('kind: "satellite_light"', 1)[1]
    offered = re.findall(r'"([a-z_]+)"', column.split("presets: [", 1)[1].split("]", 1)[0])
    assert offered == names, set(offered) ^ set(names)
    defaults = re.findall(r'"satellite_light": "([a-z_]+):', open(sys.argv[3]).read())
    assert len(defaults) >= 3 and set(defaults) <= set(names), defaults
    PY
    touch $out
  ''
