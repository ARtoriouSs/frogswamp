# PS5-MQTT

The `ps5-mqtt` container (`ghcr.io/funkeyflo/ps5-mqtt`, version and digest in `image.nix`) wakes the PS5 and puts it in rest mode, and reports its state to HA through MQTT discovery. The game being played comes from the PlayStation Network integration in HA, not from here.

- **Address:** it asks the console directly at `192.168.101.132` (`DEVICE_DISCOVERY_BROADCAST_ADDRESS`), because the firewall drops the replies to a broadcast. That is a DHCP reservation for the PS5's **cable** MAC; on Wi-Fi the reservation needs the Wi-Fi MAC (root README).
- **MQTT:** user `ps5` on the local broker, its password in the sops template `ps5-mqtt.env` (`MQTT_PASSWORD`).
- **State:** `/var/lib/ps5-mqtt` (the pairing, in the backup). The container runs as its own user (uid 8645) on the host network.
- **Pairing, once** (and after a console reset): `ssh -L 8645:localhost:8645 pupsich@192.168.101.10`, open http://localhost:8645 and follow it. The page has no login, so the firewall keeps it off the LAN.
- **Update:** change the version and digest in `image.nix` (`podman pull` the new tag and take its digest), `just check`, `just deploy`.

**When it doesn't work:** `journalctl -u podman-ps5-mqtt` (the debug namespaces that print passwords and keys are off). The console must be in rest mode, not fully off, to be woken.
