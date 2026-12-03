"""Serves nutrition-sync's files to the Wellness charts, only to the users listed in the config.
HA serves everything in www/ as /local without a login, so the health data can't be there"""

from http import HTTPStatus
from pathlib import Path
import re

from aiohttp import web
import voluptuous as vol

from homeassistant.components.http import KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

DOMAIN = "frogswamp_files"
ROOT = Path("/nutrition")
FILE_RE = re.compile(r"(?:daily\.csv|meals\.csv|health/days\.json|health/day/\d{4}-\d{2}-\d{2}\.json)", re.ASCII)

CONFIG_SCHEMA = vol.Schema(
    {DOMAIN: vol.Schema({vol.Required("users"): vol.All(cv.ensure_list, [cv.string])})}, extra=vol.ALLOW_EXTRA
)


class NutritionFileView(HomeAssistantView):
    url = "/api/frogswamp/nutrition/{path:.+}"
    name = "api:frogswamp:nutrition"
    requires_auth = True

    def __init__(self, hass: HomeAssistant, users: list[str], root: Path = ROOT) -> None:
        self.hass = hass
        self.users = users
        self.root = root

    async def get(self, request: web.Request, path: str) -> web.Response:
        if request[KEY_HASS_USER].id not in self.users:
            return web.Response(status=HTTPStatus.FORBIDDEN)
        if not FILE_RE.fullmatch(path):
            return web.Response(status=HTTPStatus.NOT_FOUND)
        try:
            data = await self.hass.async_add_executor_job((self.root / path).read_bytes)
        except OSError:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        kind = "application/json" if path.endswith(".json") else "text/csv"
        return web.Response(body=data, content_type=kind, charset="utf-8", headers={"Cache-Control": "no-store"})


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    hass.http.register_view(NutritionFileView(hass, config[DOMAIN]["users"]))
    return True
