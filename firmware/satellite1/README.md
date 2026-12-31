# Satellite1 firmware

The living room voice satellite ([Satellite1](https://docs.futureproofhomes.net/)) with the official firmware plus our changes. `satellite1.yaml` pulls the official packages at the tag in `stock_version`, nothing is forked.

| Change | Why |
|---|---|
| The wake word stops the answer, or a listening that already runs, and listens again at once | The official firmware only stops. The word "stop" still only stops, a ringing timer is only turned off |

| Light signals from HA (`light_signals.h`): two actions, `show_light_signal` (effect, seconds) and `stop_light_signal` | HA can only colour the whole ring by itself. Used by the **Sat. light** column of the Notifications tab |
| The assistant's waiting tasks and a countdown: `show_tasks` (seconds left for each task, seconds to the next timed one, quiet) | A yellow LED for each task, breathing in its last hour, and a green countdown in the last minute, also of the device's own timer |
| The unread messages of the inbox: `show_inbox` (how many) | A green LED for each. Tasks have every second LED, messages the ones between them, 12 of each at most |
| A drawing on the ring: `draw_ring` (24 LEDs, RGB in hex) and `clear_ring_drawing`, and what the ring shows in HA (`Ring`, `Ring drawing`, `Ring pixels`) | The ring card on the Light & media tab. The pixels are sent only for some seconds after `watch_ring`, which the open card repeats |

**Which light wins.** The official actions pick the device's own light first, `light_signal_wins` runs after them. A signal shows only while the device is idle, or while it says an announcement, so the light and the voice come together. Listening, thinking, an answer to someone, a timer, muted microphones, the volume and so on hide it, and it shows again after them. Several signals at once: the newest shows, the older one comes back. Under the signals come the countdown, the drawing, and the waiting tasks with the inbox, in this order. Any other light, also HA's LED Ring turned on, a new task or a new message, removes a drawing for good. The LED Ring hides the tasks and the inbox, not the countdown.

**A new signal:** a name in `NAMES` and its drawing in `draw()` (24 LEDs, any colour each), the same name in `presets` in `home-assistant/config/www/notification-settings.js` and the same drawing in `www/ring.js` (the previews), then build and flash. `test-satellite-lights` tests both.

## Commands

- `just satellite-build`: check and compile on the PC (the first build takes a while, the cache is `~/.cache/satellite1-firmware`)
- `just satellite-flash [address]`: send the last build over Wi-Fi. Settings, Wi-Fi and the pairing with HA stay

## Updates

There is no update button in HA with our build. HA checks the official releases twice a day and shows a notice (the bell in the sidebar) when a newer one is out. For a new official version change `stock_version`, check the [release notes](https://github.com/FutureProofHomes/Satellite1-ESPHome/releases) and whether `on_wake_word_detected` in their `config/common/voice_assistant.yaml` or the states in `control_leds` (`config/common/led_ring.yaml`, copied in `light_signal_wins`) changed, then build and flash. A newer `min_version` there needs a newer image in `esphome.sh`.

## Back to the official firmware

Connect USB-C to the `CORE/ESP` port and use the [web flasher](https://docs.futureproofhomes.net/satellite1-flash-via-usb-c/).
