# Matter Server

The `matter-server` container (`ghcr.io/matter-js/matterjs-server`, version and digest in `image.nix`) is the Matter controller for HA's Matter integration. matterjs-server replaced python-matter-server, with the same WebSocket API for HA (the python image stopped at 8.1.0).

- **API:** WebSocket on `ws://127.0.0.1:5580/ws`, localhost only: only HA on the same host uses it. Matter itself (mDNS, device traffic) still uses the LAN through the host network.
- **State:** `/var/lib/matter-server`, the fabric with the keys of every paired device. It is in the backup: losing it means pairing every Matter device again.
- **User:** its own (`matter-server`), not the image's default 1000, which is the admin user on the host.
- **Pairing:** in HA, Settings → Devices & services → Add device → Matter, with the device's code.
- **Update:** change the version and digest in `image.nix`, `just check`, `just deploy`.

No device uses Matter now: the Govee balcony lights have Matter off (in Matter mode they take cloud commands but don't report back), and Samsung appliances can't be shared to HA over Matter.

**When it doesn't work:** `journalctl -u podman-matter-server`; HA's Matter integration card shows whether it reaches the server.
