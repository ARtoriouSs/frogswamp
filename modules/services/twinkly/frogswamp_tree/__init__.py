"""Passes the tree's LED positions and live frames from the twinkly-stream service to the tree card.
The service listens only on the server itself, a browser can't reach it"""

from http import HTTPStatus

from aiohttp import ClientError, ClientTimeout, web
import voluptuous as vol

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

DOMAIN = "frogswamp_tree"
SERVICE = "http://127.0.0.1:8133"

CONFIG_SCHEMA = vol.Schema({DOMAIN: vol.Any(None, {})}, extra=vol.ALLOW_EXTRA)


class TreeLayoutView(HomeAssistantView):
    url = "/api/frogswamp/tree/layout"
    name = "api:frogswamp:tree:layout"

    def __init__(self, hass: HomeAssistant, service: str = SERVICE) -> None:
        self.hass = hass
        self.service = service

    async def get(self, request: web.Request) -> web.Response:
        try:
            async with async_get_clientsession(self.hass).get(f"{self.service}/layout", timeout=ClientTimeout(total=15)) as answer:
                return web.Response(status=answer.status, body=await answer.read(), content_type="application/json")
        except (ClientError, TimeoutError):
            return web.Response(status=HTTPStatus.BAD_GATEWAY)


class TreeFramesView(HomeAssistantView):
    url = "/api/frogswamp/tree/frames"
    name = "api:frogswamp:tree:frames"

    def __init__(self, hass: HomeAssistant, service: str = SERVICE) -> None:
        self.hass = hass
        self.service = service

    async def get(self, request: web.Request) -> web.StreamResponse:
        timeout = ClientTimeout(total=None, sock_connect=5, sock_read=10)
        response = None
        try:
            async with async_get_clientsession(self.hass).get(f"{self.service}/frames", timeout=timeout) as frames:
                response = web.StreamResponse(
                    headers={"Content-Type": "application/octet-stream", "Cache-Control": "no-store", "X-Accel-Buffering": "no"}
                )
                await response.prepare(request)
                async for chunk in frames.content.iter_any():
                    # An open card must not hold back an HA restart
                    if self.hass.is_stopping:
                        break
                    await response.write(chunk)
        # The service stopped, or the card was closed
        except (ClientError, TimeoutError, ConnectionError):
            if response is None:
                return web.Response(status=HTTPStatus.BAD_GATEWAY)
        return response


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    hass.http.register_view(TreeLayoutView(hass))
    hass.http.register_view(TreeFramesView(hass))
    return True
