# Twinkly: live effects on the tree

`twinkly-stream.service` (`twinkly_stream.py`) draws live effects and short event animations on the Twinkly string (TWS400STP, the tree in the living room). It uses the LED positions from the camera scan, so a wave goes up the tree and a beam turns around it. HA picks the effect and plays events through `packages/twinkly.yaml` (see [Lights](../home-assistant/docs/lights.md) and the Notifications tab, Tree column).

- **Address:** the string at `192.168.101.143` (`frogswamp.twinkly.host`, a DHCP reservation in the router). A new IP needs this option changed.
- **API:** HTTP on `127.0.0.1:8133`, for HA's `rest_command` and rest sensor:
  - `GET /status`: what plays now, the lists of effects and events
  - `GET /layout`: every LED's position, `GET /frames`: the colours on the string now, 12.5 times a second (a byte 1 and RGB per LED, or a single byte 0 while the string isn't streamed to)
  - `GET /preview/<event>`: how an event looks, 5 s of frames at 10 a second, for the effects pop-up of the Notifications tab. The integration below passes it on, and the cube's presets too (`/api/frogswamp/cube/preview/<preset>`)
  - `POST /effect {"effect": "fire", "speed": 1}`: `off` gives the string back to its own mode
  - `POST /event {"event": "pulse", "color": [255, 0, 0], "duration": 5}`: `"while"` plays until `/event/stop` (1 h at most)
  - `POST /event/stop {"event": "water_leak"}`: ends that event, or any event without a name
    - `new_year` comes first: another event can't replace or stop it, one that still runs shows before and after it
  - `POST /drawing {"leds": "ff0000…"}`: a drawing in hex, RGB for every LED in the wire's order. It hides the effect until 20 min after the last one sent, or for `"minutes"` (1 to 1440) when given, events play over it. `GET /drawing` gives it back, `POST /drawing/clear` ends it
  - `POST /music {"on": true}`: Music time, the equalizer over the effect. The effect goes on under it, drawings and events play over it. A restart ends it
- **Music:** `music-feed` (`music_feed/`, option `frogswamp.twinkly.music.enable`) is a Sendspin client without sound, named *Twinkly tree* in Music Assistant. It joins the group that plays, gets the spectrum and the beats ahead of time and sends each one when it is heard, over UDP to `127.0.0.1:8135`. No microphone, no token. It runs from Music Assistant's own image, so its library always matches the server after `just ma-bump`. Without its data (a player that isn't Sendspin, like the TV) the levels are made up. Tree ahead of or behind the sound: `frogswamp.twinkly.music.delayMs`, higher makes it later. When Music time starts and ends is up to HA ([Lights](../home-assistant/docs/lights.md))
- **Tree card:** `frogswamp_tree/` is a small HA integration that passes `/layout`, `/frames` and `/drawing` on to logged-in browsers at `/api/frogswamp/tree/`, for `www/tree-card.js` on the Light & media tab.
- **Protocol:** not documented by Twinkly, it follows the xled project: a login over HTTP (the token lasts 4 h, renewed before), the mode set to `rt`, then frames over UDP 7777.
- **State:** `/var/lib/twinkly-stream`: the running effect, its speed, a drawing with its end time and the string's own mode, so they come back after a restart.
- **Tests:** `test_twinkly_stream.py`, run by `just check` (`tests/twinkly-stream.nix`), and `music_feed/test_feed_core.py` (`tests/music-feed.nix`).

**When it doesn't work:** `journalctl -u twinkly-stream`, for the music `journalctl -u podman-music-feed` (`music_playing` in the status); `curl -s http://127.0.0.1:8133/status` on the server. The Twinkly integration in HA (on/off, brightness, the string's own effects) talks to the string directly and works without this service.
