# 🐸 frogswamp

Home server as code. A GMKtec NucBox G3 (N100, 16 GB, 512 GB NVMe) runs NixOS 26.05 with Home Assistant, Zigbee2MQTT, Jellyfin, a media download stack (qBittorrent, Radarr, Sonarr, Prowlarr, Bazarr), a Samba media share, an Ace Stream engine with a "Football" page that plays matches on the TV, a Homepage dashboard, and a Russian/English voice assistant (local speech, Claude for the rest). It is reachable from anywhere via Tailscale.

Everything about the server is declared in this repo. Its state (HA integrations, Zigbee pairings, Jellyfin users and watched status, Arr settings and indexers) is backed up every night to a USB SSD (Kingston A400) and to Backblaze B2. Media files are **not** backed up.

| Service | URL |
|---|---|
| Dashboard | http://192.168.101.10:8082 |
| Home Assistant | http://192.168.101.10:8123 |
| Zigbee2MQTT | http://192.168.101.10:8080 |
| Jellyfin | http://192.168.101.10:8096 |
| qBittorrent | http://192.168.101.10:8090 |
| Radarr / Sonarr | http://192.168.101.10:7878 / :8989 |
| Jellyseerr (requests) | http://192.168.101.10:5055 |
| Prowlarr / Bazarr | http://192.168.101.10:9696 / :6767 |
| Grafana (server metrics) | http://192.168.101.10:3000 |
| Football (Ace Stream → TV) | http://192.168.101.10:8093 |
| Media share | `smb://frogswamp.local/media` |

The same URLs work away from home when the Tailscale app is on.

More detail: [hosts](hosts/README.md) · [modules](modules/README.md) · [Home Assistant](modules/services/home-assistant/README.md) · [media](modules/services/media/README.md) · [football](modules/services/football/README.md) · [voice](modules/services/voice/README.md) · [secrets](secrets/README.md) · [scripts](scripts/README.md)

**Reinstalling the server?** Follow the checklist in [RESET.md](RESET.md).

## 1. Initial setup (first time, no backup yet)

Do these steps in order. Steps 1–3 are done once per router, account or PC.

### 1.1 Router DHCP pool

The server gives itself the fixed address `192.168.101.10`. The router must never hand that address to another device:

1. Open `http://192.168.101.1` → LAN / DHCP server settings.
2. Set the DHCP pool (start–end address) to **`192.168.101.100` – `192.168.101.254`**. Addresses `.2–.99` are then free for static hosts. Leave the static-IP list empty.
3. Devices currently on `.2–.99` move into the new range at their next lease renewal. Nothing breaks meanwhile, and rebooting a device moves it at once.
4. Check that `.10` is free: `ping -c 3 192.168.101.10` must show `100% packet loss`, and nothing is listed on `.10` in the router's client list.

If you replace the router or reset it to factory settings, do this again. A pool that covers the whole subnet would let another device take `.10`, and the server would lose its network.

Port forwarding (51413 for torrents, 8621 for Ace Stream) only helps with a public IPv4 address. The current provider uses CGNAT (the router's WAN address isn't public and changes), so it's not set up; downloads and streams still work, with fewer peers.

Fixed addresses below `.100`, set on the device itself and outside the pool, so they need no reservation. A new one must be free and below `.100`:

| Device | IP | MAC | How it's set |
|---|---|---|---|
| Server | `192.168.101.10` | `e0:51:d8:13:36:12` | NixOS config (`hosts/frogswamp`) |
| TV | `192.168.101.20` | `9c:95:61:90:4c:9a` | On the TV, see the [football README](modules/services/football/README.md#one-time-setup) |
| NOUS A4T plug (Tasmota, balcony; HA talks to it only over MQTT, the IP is for its web UI) | `192.168.101.44` | `9c:9c:1f:ae:03:67` | Tasmota console (web UI → Tools → Console): `Backlog IPAddress1 192.168.101.44; IPAddress2 192.168.101.1; IPAddress3 255.255.255.0; IPAddress4 192.168.101.1; Restart 1` (its IP, the gateway, the mask, the DNS). `IPAddress1 0.0.0.0` and `Restart 1` go back to DHCP |

DHCP reservations (router → DHCP → static leases), so HA finds these devices at the same address: the Tuya devices for Tuya Local, the cube and the Twinkly lights, which their integrations reach by IP, the management PC and the laptop, which HA pings for the Monitor tab, and the printer, which the server's print queue reaches by IP. They are inside the pool, the reservation keeps them there:

| Device | IP | MAC | Tuya protocol | Reservation |
|---|---|---|---|---|
| Yeelight Cube Matrix (office) | `192.168.101.121` | `c0:4e:30:ee:72:54` | not Tuya | Needed: the integration reaches it by IP, and the lamp has no static IP setting |
| Twinkly lights (living room) | `192.168.101.143` | `90:38:0c:65:4f:58` | not Tuya | Needed: the integration reaches it by IP, and the Twinkly app has no static IP setting |
| Management PC (wired) | `192.168.101.127` | `fc:9d:05:05:f4:1b` | not Tuya | Can move: a static IP on the PC (e.g. `.27`), then the ping in `packages/uptime.yaml` |
| Laptop (Wi-Fi) | `192.168.101.118` | `ac:12:03:2d:5c:a3` | not Tuya | Can move: a static IP in NetworkManager for this Wi-Fi only (e.g. `.18`), then the ping in `packages/uptime.yaml` |
| PS5 (Wi-Fi, in use now) | `192.168.101.133` | `c8:4a:a0:23:99:3c` | not Tuya | Can move: Settings → Network → Set Up Internet Connection → Advanced → IP Address Manual (e.g. `.32`), then `ps5-mqtt/default.nix` |
| PS5 (cable, not connected yet) | `192.168.101.132` | `c8:4a:a0:e6:ad:83` | not Tuya | **Not reserved now**, no free slot. Reserve it when the PS5 gets a cable or the router is replaced; `ps5-mqtt` already asks this address too |
| HP Tango X printer (office, Wi-Fi), CUPS prints to it for the Telegram bot | `192.168.101.103` | `3c:52:82:ff:84:8a` | not Tuya | Can move: a manual IPv4 in the printer's web page (e.g. `.30`), then `hosts/frogswamp/default.nix` and `homepage.nix` |
| Siemens EQ coffee machine (Home Connect Local reaches it by IP) | `192.168.101.137` | `48:26:4c:cd:5a:4e` | not Tuya | Needed: no static IP setting on the machine |
| Samsung fridge RS70F64KEFEO (living room, Wi-Fi) | `192.168.101.114` | `34:55:e5:da:dd:89` | not Tuya | Needed: LocalThings reaches it by IP, and the fridge has no static IP setting |
| Curtains | `192.168.101.101` | `bc:35:1e:d1:ff:80` | 3.5 | Needed: Tuya Local reaches it by IP, no static IP setting on Tuya devices |
| Blinds - middle | `192.168.101.104` | `80:64:7c:be:b6:fa` | 3.5 | Needed, as above |
| Thermostat - Guest | `192.168.101.110` | `bc:35:1e:19:dc:f5` | 3.5 | Needed, as above |
| Thermostat - Master | `192.168.101.111` | `bc:35:1e:19:d5:46` | 3.5 | Needed, as above |
| Blinds - left / door | `192.168.101.112` | `80:64:7c:be:d5:16` | 3.5 | Needed, as above |
| Blinds - right | `192.168.101.113` | `80:64:7c:be:d0:dd` | 3.5 | Needed, as above |
| Desk | `192.168.101.117` | `38:2c:e5:80:ba:33` | 3.4 | Not needed now: HA uses the Tuya cloud integration for it, not Tuya Local. Needed again if it moves to Tuya Local |
| Towel heat - guest | `192.168.101.108` | `80:64:7c:46:81:20` | 3.5 | Not needed now: on the Tuya cloud integration, like the desk |

The router takes only 16 reservations, all used now (the PS5's cable address waits for a free one). 10 devices need one: they have no static IP setting, and an integration reaches them by IP. The desk and the guest towel heat don't need theirs while they are on the Tuya cloud integration, so their slots are the first to free. The other 4 can take a static IP on the device itself, like the plug above. The files in the Reservation column need the new IP

A device that gets a new Wi-Fi module (repair), or a PC a new motherboard, gets a new MAC: update its row and the reservation.

### 1.2 Accounts

- **Tailscale:** paste [`docs/tailscale-acl.hujson`](docs/tailscale-acl.hujson) into *Access controls*. Then create an OAuth client (scope *Auth Keys: write*, tag `tag:homelab`). Its secret goes into `tailscale/oauth_secret` (step 1.4).
- **Backblaze B2:** create a private bucket (now: `frogswamp-backup`, region `eu-central-003`) and an application key limited to it. The key goes into `restic/b2_env` (step 1.4).

### 1.3 Management PC (Linux Mint / Ubuntu)

```bash
git clone git@github.com:ARtoriouSs/frogswamp.git && cd frogswamp
bash scripts/bootstrap-local.sh      # Nix (asks for sudo), direnv, age + SSH keys, Tailscale (off)
# open a new terminal, then:
cd frogswamp && direnv allow
just                                  # lists all commands
```

The shell helpers (`ts-up` / `ts-down` for reaching the server through Tailscale away from home, Nix and direnv loading) live in the [dotfiles repo](https://github.com/ARtoriouSs/dotfiles/tree/master/frogswamp), which should be cloned to `~/dotfiles`. Its `bin/bootstrap_frogswamp.sh` runs this script from GitHub.

**Store `~/.config/sops/age/keys.txt` in your password manager.** It decrypts every secret in this repo. Without it (and without the server) the secrets can't be recovered. On a second PC, copy it from the password manager instead of creating a new one.

Optional, makes `just check` much faster: let Nix's test VMs use hardware virtualization (KVM). Without it the VM tests still pass, only several times slower:

```bash
echo 'KERNEL=="kvm", GROUP="kvm", MODE="0666", OPTIONS+="static_node=kvm"' | sudo tee /etc/udev/rules.d/99-kvm.rules && sudo udevadm control --reload-rules && sudo udevadm trigger --name-match=kvm && ls -l /dev/kvm
```

It should print `crw-rw-rw-`. Any local user can then start VMs, which is fine on a single-user PC.

### 1.4 Secrets (only if `secrets/` doesn't exist yet)

```bash
just gen-host-key     # the server's SSH host key = its sops identity, plus .sops.yaml
just secrets          # opens the encrypted file in $EDITOR
```

Fill in these values (see also [secrets/README.md](secrets/README.md)):

| Secret | Value |
|---|---|
| `admin/password_hash` | `mkpasswd -m yescrypt` output for the `pupsich` user (sudo, console login) |
| `tailscale/oauth_secret` | OAuth client secret from step 1.2 |
| `mosquitto/ha_password`, `mosquitto/z2m_password`, `mosquitto/ps5_password` | random, e.g. `openssl rand -base64 24` |
| `home_assistant/secrets_yaml` | content of HA's `secrets.yaml` (keys used in `config/`), without the keys below that are added to it |
| `govee/api_key` | Govee API key for the balcony lights (they work only through it), added to HA's `secrets.yaml` as `govee_api_key`. Govee Home app → Profile → Settings → *Apply for API Key*, it comes by email |
| `home_assistant/api_token` | leave empty for now, filled in step 1.7 |
| `samba/password` | password for the media share |
| `restic/password` | random, long. Store a copy in your password manager too |
| `restic/b2_env` | `AWS_ACCESS_KEY_ID=<keyID>` and `AWS_SECRET_ACCESS_KEY=<applicationKey>`, one per line |
| `arr/ui_password` | random. Login for qBittorrent and (outside home) Radarr/Sonarr/Prowlarr |
| `arr/radarr_api_key`, `arr/sonarr_api_key`, `arr/prowlarr_api_key`, `arr/bazarr_api_key` | 32 hex characters each, `openssl rand -hex 16`. Each must contain at least one letter (Bazarr breaks on an all-digit key) |
| `qbittorrent/webui_password_hash` | hash of `arr/ui_password`, see below |
| `jellyfin/api_key` | leave empty for now, filled in step 1.7 |
| `kodi/password` | random, e.g. `openssl rand -hex 5`. Typed into Kodi on the TV (step 1.7) |

The qBittorrent hash, computed from the saved password without showing it:

```bash
hash=$(just secret arr/ui_password | python3 -c 'import sys,os,hashlib,base64; pw=sys.stdin.read().strip().encode(); s=os.urandom(16); print("@ByteArray(%s:%s)" % (base64.b64encode(s).decode(), base64.b64encode(hashlib.pbkdf2_hmac("sha512", pw, s, 100000)).decode()))')
sops set secrets/frogswamp.yaml '["qbittorrent"]["webui_password_hash"]' "\"$hash\""; unset hash
```

### 1.5 Install the server

1. `just iso`, then write `result/iso/*.iso` to a USB stick (Mint: right-click the file → *Make bootable USB stick*). The stick has your SSH key built in, so make a new one when `keys/admin.pub` changes.
2. NUC BIOS (monitor + keyboard, once): *Restore on AC power loss* = on, Secure Boot = off.
3. Plug in Ethernet and the stick. Boot the stick via the one-time boot menu (press `F7` right after power-on).
4. On the PC: `just install frogswamp-installer.local`. **This erases the NUC's disk.** It shows the disk and asks you to type `wipe`.
5. When it says *Installed*, **pull out the stick**. The NUC reboots into the new system on `192.168.101.10` (2–3 minutes). Check with `just ssh uptime`.
6. Commit `hosts/frogswamp/facter.json` (the hardware report, created by the install) after a quick look at it.

### 1.6 Backup disk

1. Plug the A400 (USB-SATA case) into the NUC.
2. Find it: `ssh root@192.168.101.10 lsblk` (the ~224 GB disk, usually `/dev/sda`).
3. `just init-backup-disk /dev/sdX`. **This erases that disk.** Type `wipe`.
4. `just backup-now`. It ends with a list of snapshots.

The server mounts the disk at `/mnt/backup` by its label `frogbackup`, at boot and also whenever it is plugged in later. Other USB sticks or disks are never mounted, and `init-backup-disk` refuses the system disk. If the disk is missing, nothing breaks: the server boots normally, the nightly local backup fails (and writes nothing), and the B2 backup still runs.

The dashboard's **Backups** tile shows whether the A400 is mounted (and how full it is) and the time of the newest backup on the A400 and on B2. A ⚠ means that backup is older than 36 h. It's updated every hour, after each backup, and when the disk is plugged in.

### 1.7 Apps, in the browser

1. **Home Assistant** (`:8123`): onboarding (create your user), then add the **MQTT** integration: broker `127.0.0.1`, port `1883`, user `ha`, password from `just secret mosquitto/ha_password`.
   Then *Profile → Security → Long-lived access tokens → Create*, and save it: `just secrets` → `home_assistant/api_token`.
2. **Zigbee2MQTT** (`:8080`): *Permit join*, then pair the devices. Give them readable names (see the [HA rules](modules/services/home-assistant/README.md#rules-for-automations-kept-in-git)).
3. **Jellyfin** (`:8096`): setup wizard: create your user. **Skip adding libraries.** The server creates *Movies* and *Shows* by itself once it has an API key. *Dashboard → Playback → Transcoding* → **Intel QuickSync**.
   Then *Dashboard → API Keys → +* (name `frogswamp`), and save it: `just secrets` → `jellyfin/api_key`.
   *Dashboard → Plugins → Catalog* → install **Kodi Sync Queue**, then restart Jellyfin.
4. `just deploy`. This passes the two new keys to Homepage, the media setup and the cleanup job. Check that the Homepage widgets show numbers.
5. **Prowlarr** (`:9696`): add indexers (*Indexers → Add*). They are synced to Radarr and Sonarr by themselves. Download clients, the `frogswamp` quality profile, folders and Bazarr were already set up by the server.
6. **Radarr / Sonarr:** optional, *Settings → Indexers → (each) → Minimum Seeders* = 3.
7. **Phone:** Tailscale app (always-on VPN), HA Companion app (`http://192.168.101.10:8123`), Jellyfin app.
   To start Tailscale with the phone (Android): *Settings → Network & internet → VPN → Tailscale ⚙ → Always-on VPN* on.
   Leave *Block connections without VPN* off, or the phone has no internet while Tailscale is down.
   Then *Apps → Tailscale → Battery → Unrestricted*, so Android doesn't stop it.
   HA Companion app location, so home and the Gym zone (both 30 m, 97 m apart) don't mix up. In *Settings → Companion app → Manage sensors*:
   - *Background location*: on, *Minimum accuracy* 50 m (stricter loses indoor updates, which are often 20–40 m), *High accuracy mode* off.
   - *Zone based tracking*: on, *Minimum accuracy* 50 m.
   - *Single accurate location*: on, *Minimum accuracy* 30 m, *Minimum time between updates* 60 s, *Include in sensor update* on (one GPS fix about every 15 min).
   - *Apps → Home Assistant → Battery → Unrestricted*, and *Location → Google Location Accuracy* on.
   If the history of `device_tracker.pixel_7` still shows false Gym stays, turn on *High accuracy mode* only in the home and Gym zones, every 30 s.
8. **TV:** see [4. TV set up](#4-tv-set-up).
9. `just backup-now`, so the backup contains all of the above.

## 2. Making changes

```bash
# edit files
just check     # tests + HA config check
just deploy    # apply to the server (shows the diff first)
```

| Task | How |
|---|---|
| Risky change (network, SSH) | `just try`: active now, a reboot undoes it. Then `just deploy` |
| Undo the last deploy | `just rollback` (or pick an older generation in the boot menu) |
| Update NixOS + packages | `just update` → `just check` → `just deploy` |
| Update Home Assistant | `just ha-bump` → `just check` → `just deploy` |
| Updates are late | On Mondays the Telegram bot reminds the owner when nixpkgs is older than 30 days (`hosts/frogswamp/update-reminder.nix`) |
| Add or rotate a secret | `just secrets` → `just deploy` ([details](secrets/README.md)) |
| Add an HA automation in git | see the [Home Assistant README](modules/services/home-assistant/README.md) |
| Save UI-made automations into git | `just ha-pull` → review the diff → commit ([details](modules/services/home-assistant/README.md#ui-automations-in-git-just-ha-pull)) |
| Download a movie or show | see the [media README](modules/services/media/README.md) |
| Back up now | `just backup-now` |
| Extra backup copy on this PC | `just backup-pull` (to `~/frogswamp-backup`) |
| Try the config locally | `just vm`, then `ssh -p 2222 pupsich@localhost` |
| NixOS 26.11 upgrade | change `nixos-26.05` → `nixos-26.11` in `flake.nix`, read the release notes, `just update` → `just try` → `just deploy` |

## 3. Resetting from scratch (reinstall or new hardware)

One command reinstalls the server and restores its state:

```bash
just rebuild-from-scratch frogswamp-installer.local
```

It wipes the NUC's disk, installs the system from this repo, waits for the server, then restores the latest backup from the USB SSD (or from B2 if the SSD is missing). Afterwards everything is back as it was at the last backup: HA, Zigbee devices, Tailscale, Jellyfin users and watched status, Arr settings and indexers. Only media files are lost.

**Follow [RESET.md](RESET.md) step by step**: what to prepare, what to do at the NUC, what to check after, and what to do when a step fails.

| Situation | Do |
|---|---|
| New hardware with another disk name | set `frogswamp.disk` in `hosts/frogswamp/default.nix` first |
| New or reset router | redo the [DHCP pool](#11-router-dhcp-pool) first |
| USB SSD lost or broken | `just rebuild-from-scratch` uses B2 by itself; later `just init-backup-disk` a new disk |
| Only restore (system fine, app state broken) | `just restore local --force` (or `b2`) |
| Lost the admin age key | see [secrets/README.md](secrets/README.md#recovery) |

## 4. TV set up

For the first setup, a factory reset or a new TV. HA, the Football page and Kodi find the TV by fixed entity ids and a fixed IP, so a new TV has to get the same ones. The current TV is a Philips 65PUS7956 (Android TV).

1. **Network and ADB:** give the TV the static IP `192.168.101.20` on the TV itself, see step 1 of the [football README](modules/services/football/README.md#one-time-setup). Wi-Fi and a cable have separate IP settings. Turn on *Switch on with Chromecast* (or the TV's similar setting), so casting can wake it. For the voice command that plays library titles, HA opens Kodi through ADB: *Settings → Device preferences → About → Build*, press it 7 times; then *Developer options*: *USB debugging* on and *Network debugging* on (other TVs: *Wireless debugging*).
2. **Kodi:** install Kodi from Google Play on the TV. Then:
   - the Jellyfin add-on (or JellyCon) and the languages, see [On the TV (Kodi)](modules/services/media/README.md#on-the-tv-kodi) in the media README
   - remote control for the Football page (user `kodi`, password from `just secret kodi/password`), see step 2 of the [football README](modules/services/football/README.md#one-time-setup)
3. **Home Assistant:** for a new TV, first delete the old TV's devices (*Settings → Devices*), so their entity ids are free. Then add:
   - **Android TV Remote**: HA shows the TV, confirm with the code on the TV screen. It makes `remote.living_room_philips_tv` and `media_player.living_room_philips_tv`.
   - **Google Cast**: found by itself. It makes `media_player.philips_tv_google_cast`.
   - **Kodi**: host `192.168.101.20`, port `8080`, user `kodi`, the password from `just secret kodi/password` (Kodi must be open, with *Allow remote control from applications on other systems* on, see step 2). It makes `media_player.hall_kodi`.
   - **Android Debug Bridge**: host `192.168.101.20`, port `5555`, no ADB server. Accept the prompt on the TV with *Always allow*. It makes `media_player.living_room_philips_tv_adb`; HA uses it only to open Kodi (`packages/voice_tv_library.yaml`). Without it the voice command still plays when Kodi is already open.

   Rename the new entities to exactly these ids (entity → ⚙ → *Entity ID*). Automations, scripts, the Football page (`football.tvRemoteEntity`, `football.tvCastEntity` in `hosts/frogswamp/default.nix`), the YouTube and TV library voice commands, the TV's power estimate and its uptime rows all use them. If the ids come out the same, nothing in the repo changes.
4. **A different model:** set its power in `packages/powercalc.yaml` (the `media_player.living_room_philips_tv` entry, about 100 W now) and the model name in this section.
5. **Check:** the TV turns off and on from HA (`remote.living_room_philips_tv`), the Football page plays a match with *Chromecast to TV* and with *Play in Kodi*, a new title appears in Kodi, "включи «Один дома»" (or any library title) plays in Kodi with the TV off and Kodi closed, and the TV row on the Monitor tab is green.

## 5. Firewall

The firewall is on (`networking.firewall.enable` in `modules/base/default.nix`) and blocks every incoming port that is not opened on purpose. Tailscale (`tailscale0`) is trusted, so everything is open over Tailscale.

To open a port, add it in the module of the service that needs it, not in `base`, so the port goes away with the service:

```nix
networking.firewall.allowedTCPPorts = [ 8123 ];
networking.firewall.allowedUDPPorts = [ 8621 ];
```

If the NixOS module of the service has `openFirewall = true`, use it instead. Then `just deploy` and check on the server: `ssh root@192.168.101.10 iptables -S nixos-fw | grep <port>` (the firewall uses iptables, `nft` is not installed).

Notes:

- Home Assistant, Matter Server and Music Assistant run with `--network=host`, so the host firewall applies to them directly. Their ports are opened on the host, not with `-p`
- Replies to a request the server sent come in without an open port, but only when the reply comes from the same address and port. Replies to a multicast or broadcast scan come from each device's own address, so the firewall drops them. Discovery by such a scan needs its reply port opened
- **Govee lights local** isn't used, so UDP `4002` is closed. It finds Govee lights with a multicast scan to `239.255.255.250:4001`, and they answer on UDP `4002`, so using it needs that port opened in the HA module. The balcony string lights (H702A) use the Govee cloud API instead
- mDNS (`5353`) is opened by Avahi in `base`, so integrations that find devices with zeroconf need nothing more
- Port forwarding on the router is a different thing, see [1.1](#11-router-dhcp-pool)

## 6. Network

- **Router:** Huawei EchoLife (the provider's fibre box) at `http://192.168.101.1`, it also does Wi-Fi and DHCP. The admin login is on its label unless it was changed. Its client list is under **Terminal management** ("terminal" is Huawei's word for a connected device), with each device's name, IP, MAC and band. HA reads its WAN state over UPnP (the *Internet was down* alert).
- **Wi-Fi:** `pupsich-network-2G` is 2.4 GHz. The Tasmota plugs, Tuya devices and most small devices have no 5 GHz, so they join the 2G network.
- **Addresses:** `192.168.101.0/24`. `.2–.99` are fixed IPs set on the devices, `.100–.254` the DHCP pool. See [1.1](#11-router-dhcp-pool) for both tables.
- **Reservations:** the router takes only **16**, and all are used. Before adding a device that needs one, free a slot: the desk or the guest towel heat (not needed on the Tuya cloud), or move a device that can take a static IP to `.2–.99` (the Reservation column says how).
- **More reservations:** with DHCP off on the Huawei, another router behind it, or the server, could hand out addresses with no such limit. On the server it would be dnsmasq or Kea in the NixOS config, so the reservations would live in the repo instead of the router, but devices couldn't renew a lease while the server is down (leases last hours, so a reboot is fine). Not done.
- **Finding a device:** the router's client list, or from the PC `nmap -sn 192.168.101.0/24` and the MAC vendor. Some devices don't answer ping from Wi-Fi clients but do from the server (the fridge did).

## Troubleshooting

- Service logs: `ssh root@192.168.101.10 journalctl -u <unit> -e`. Units: `podman-home-assistant`, `zigbee2mqtt`, `mosquitto`, `jellyfin`, `samba-smbd`, `homepage-dashboard`, `qbittorrent`, `radarr`, `sonarr`, `prowlarr`, `bazarr`, `media-provision`, `media-janitor`, `restic-backups-local`, `restic-backups-b2`
- HA container: `ssh root@192.168.101.10 podman logs -f home-assistant`
- Failed units: `ssh root@192.168.101.10 systemctl --failed`
- `just check` very slow: KVM isn't available to Nix builds, see the optional KVM step in [1.3](#13-management-pc-linux-mint--ubuntu)
- Local backup failed, the Backups tile says `missing`, or `/mnt/backup` is empty: the A400 wasn't detected. `ssh root@192.168.101.10 lsblk` shows no `frogbackup` disk, and `dmesg` shows `device not accepting address … error -62`. Its USB-SATA case sometimes doesn't answer at a cold start. Unplug its cable, wait 5 seconds, plug it back in; it is mounted by itself. If it happens often, use another port (a USB 2 port is enough) or another cable
- Zigbee2MQTT UI down or restarting: the dongle was unplugged (`/dev/zigbee` missing). Plug it back into any USB port. Z2M resumes the same network by itself
- A new download doesn't show up in Kodi: Jellyfin add-on → *Manage libraries → Update libraries*, or start a library scan in Jellyfin (*Dashboard → Libraries → Scan all libraries*)
