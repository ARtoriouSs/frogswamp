"""Stub of the Marketplace integration Powercalc for `just ha-check`

The real one is installed on the server only, so without this stub check_config fails with
"Integration 'powercalc' not found". It accepts any `powercalc:` config and checks nothing in it
"""

import voluptuous as vol

DOMAIN = "powercalc"

CONFIG_SCHEMA = vol.Schema({DOMAIN: dict}, extra=vol.ALLOW_EXTRA)


async def async_setup(hass, config):
    return True
