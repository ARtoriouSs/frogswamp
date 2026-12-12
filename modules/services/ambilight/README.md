# Ambilight

> **Not used yet and not finished.** Nothing on the server runs it, and it can't read our TV now: the TV (65PUS7956, Android TV) has the JointSpace ports 1925 and 1926 closed, also after the `5646877223` code typed on the remote on the Watch TV input and a restart. Checked again through ADB on 2026-12-12: no JointSpace package on the TV (only `org.droidtv.ambisvc`, which takes internal broadcasts only), and nothing listens on 1925/1926; the other open ports (54077 "Core Playback SDK", 56789, 56790) answer 404 to the JointSpace paths. Kept for a later try. The other way to get the colours is the TV's Ambilight + Hue setting with an emulated Hue Bridge (diyHue) that drives WLED.

Reads the Philips TV's Ambilight colours live (`ambilight/processed` of the JointSpace API, through `ha-philipsjs`). It's a test for now. Later the colours go to WLED lights over DDP.

The TV is an Android TV, so the API needs a login made by pairing. The TV shows a PIN for it:

```
just ambilight pair          # the TV shows a PIN
just ambilight pair 1234     # saves the login in ~/.config/frogswamp/ambilight.json (mode 600)
just ambilight watch         # colours per side, fps and request time; Ctrl+C prints a summary
just ambilight watch --seconds 30 --fps 30
```

The TV must be on, and Ambilight must be on for the colours to follow the picture. `watch` shows the first layer's colour per side and the average of all sides. The summary tells how many frames had new colours and how long a request takes.
