# Satellite1 firmware

The living room voice satellite ([Satellite1](https://docs.futureproofhomes.net/)) with the official firmware plus our changes. `satellite1.yaml` pulls the official packages at the tag in `stock_version`, nothing is forked.

| Change | Why |
|---|---|
| The wake word stops the answer, or a listening that already runs, and listens again at once | The official firmware only stops. The word "stop" still only stops, a ringing timer is only turned off |

## Commands

- `just satellite-build`: check and compile on the PC (the first build takes a while, the cache is `~/.cache/satellite1-firmware`)
- `just satellite-flash [address]`: send the last build over Wi-Fi. Settings, Wi-Fi and the pairing with HA stay

## Updates

There is no update button in HA with our build. HA checks the official releases twice a day and shows a notice (the bell in the sidebar) when a newer one is out. For a new official version change `stock_version`, check the [release notes](https://github.com/FutureProofHomes/Satellite1-ESPHome/releases) and whether `on_wake_word_detected` in their `config/common/voice_assistant.yaml` changed, then build and flash. A newer `min_version` there needs a newer image in `esphome.sh`.

## Back to the official firmware

Connect USB-C to the `CORE/ESP` port and use the [web flasher](https://docs.futureproofhomes.net/satellite1-flash-via-usb-c/).
