# Media: download, watch, forget

Pick a movie or show on your phone, watch it on the TV in minutes, and it cleans itself up after you've seen it.

| App | URL | What it does |
|---|---|---|
| Radarr | http://192.168.101.10:7878 | Movies: search and add |
| Sonarr | http://192.168.101.10:8989 | Shows: search and add |
| Prowlarr | http://192.168.101.10:9696 | Torrent sites (indexers), synced to Radarr and Sonarr |
| qBittorrent | http://192.168.101.10:8090 | Downloads |
| Bazarr | http://192.168.101.10:6767 | Subtitles for finished downloads (RU, EN, PL) |
| Jellyfin | http://192.168.101.10:8096 | Libraries the TV plays from |

The same URLs work away from home with the Tailscale app on. Login: `pupsich`, password from `just secret arr/ui_password`. Every app asks for it, also on the home network (the browser remembers it).

Jellyfin's login is the same, but the repo doesn't set it: it's the admin user from Jellyfin's setup wizard. After a reinstall without backups, create it as `pupsich` with that password (Dashboard → Users). The repo services use the API key (`jellyfin/api_key`), not this login, so changing it only means logging in again in Kodi and the apps. Home Assistant's Jellyfin integration uses this login too.

## From the phone

- **Movie:** Radarr → *Add New* → search → **Quality profile `frogswamp`** → *Add + Search*.
- **Show:** Sonarr → *Add New* → search → **profile `frogswamp`**, **Monitor: Latest season** (or pick one season) → *Add + Search*. Only that season is ever grabbed. New seasons are never monitored automatically.
- The `frogswamp` profile prefers **4K**, falls back to **1080p**, never upgrades, and prefers **Russian audio** (then English, Polish).

## On the TV (Kodi)

1. Install the **Jellyfin for Kodi** add-on (or **JellyCon**) from the `https://kodi.jellyfin.org` repository and connect to `http://192.168.101.10:8096` (it finds `frogswamp` by itself). Playback mode: **Add-on**. Sync both libraries (*Movies*, *Shows*). Say yes to the **Kodi Sync Queue** server plugin (Jellyfin → Dashboard → Plugins), so Kodi catches up on changes made while the TV was off.
2. Libraries:
   - **Movies / Shows**: a title shows up here as soon as its download starts, so you can watch right away.
   - When the download finishes, the title shows **twice** for a few minutes (download copy + library copy). Then the download copy goes away. If you're watching it at that moment, it waits until you stop.
   - A new title shows up in Jellyfin about a minute after it appears on disk (`jellyfin-rescan` starts a library scan). If Kodi still doesn't show it, run *Jellyfin add-on → Manage libraries → Update libraries*.
3. Kodi → *Settings → Player → Language*: preferred audio **Russian**, subtitles **Russian**. Kodi has no "subtitles only when the audio isn't Russian" option; turn subtitles on or off per film in the player menu.
4. While a title is still downloading, Bazarr can't help. Use Kodi's subtitle search (*Subtitles → Download*) if needed.

## Cleanup

The cleanup (`media-janitor`) runs every 5 minutes:

- A **finished torrent** is removed from qBittorrent as soon as Radarr/Sonarr has imported it, together with its download copy. The library copy is a hardlink (same data on disk), so the title stays. Your watched mark and resume position move over to the library copy.
- A movie, or a **single episode**, is deleted once it's **watched** (Jellyfin *Played*: stopped past 70 %, Jellyfin's Dashboard → Playback → Resume → *Max resume percentage*, set by hand, its default is 90 %) **and** it was last played **more than 48 h** ago. Each episode counts on its own, so a season goes away episode by episode. That covers the file and the entry in Radarr/unmonitoring in Sonarr.
- **Unwatched titles are never deleted.**
- A **dead download** is replaced: no data within 5 minutes of being active, no new data for 2 hours, or a fake (a program, an archive or a disc image instead of a video). It's removed from Radarr's/Sonarr's queue with *blocklist*, so the app looks for the next release by itself, and the *Download replaced* notification says so (Notifications tab, Light & media, a row each for Radarr and Sonarr). Time paused or waiting in qBittorrent's queue doesn't count. Torrents added by hand, outside Radarr/Sonarr, are never touched. Progress between runs is in `/var/lib/media-janitor/progress.json`. The limits are `mediaJanitor.startTimeoutMinutes` and `stallTimeoutHours`
- A download whose **movie or show was deleted** (in Radarr, Sonarr or Seerr's *Remove from Radarr/Sonarr*) is removed from qBittorrent with its files, finished or not: the apps don't stop downloads of deleted titles themselves. A torrent put in the `radarr` or `sonarr` category by hand that the app can't match to a title counts as one too, so add torrents by hand without a category
- A torrent with videos that Radarr/Sonarr **didn't import** (for example a full-series pack while you follow one season) is **kept**, because removing it would delete those videos. The log says which files. Remove it in qBittorrent when you don't need them. Sample files don't count.
- Nothing is removed while someone is watching it.
- Check what it did: `just ssh journalctl -u media-janitor -n 20`. For a test mode that only logs, set `mediaJanitor.dryRun = true;` in `hosts/frogswamp/default.nix` and `just deploy`.

## Notifications

`media-notify` checks Radarr, Sonarr, Seerr and qBittorrent every 2 minutes and sends what's new through Home Assistant. Who gets each one is set on HA's Notifications tab, under Light & media:

| Row | When | Default |
|---|---|---|
| Ready to watch (movies, shows) | A finished download is in the library. Episodes of a season that arrive together are one message | Admin push |
| New episode downloading | An episode that wasn't there when its season was requested starts to download (its first download, more than 1 h after the request) | Admin push |
| Nothing to download | A released title without a file or a download for 24 h; the hours are set in the row | Admin push |
| Downloaded, not in the library | Radarr or Sonarr can't import a finished download for 15 min | Admin push |
| Torrent error | A torrent is in error, or its files are missing, for 5 min | Admin push |
| Download started (movies, shows) | A title is sent to qBittorrent, not a replacement and not a new episode | Nobody |
| New request | A request in Seerr or by voice | Nobody |

Its memory is `/var/lib/media-notify/state.json`. Without it the next run only remembers what is there and sends nothing about older events. While HA is down the events wait. What it sent: `just ssh journalctl -u media-notify -n 50`.

## Where settings live

- **Repo (seeded once):** folders, qBittorrent behaviour (sequential download, no `.!qB`, stop seeding at completion), the `frogswamp` profile and language scores, Prowlarr↔Radarr/Sonarr links, Bazarr languages, the Jellyfin Movies/Shows libraries and their folders. The setup (`media-provision.service`) only **adds what's missing**. Anything you change in an app's UI stays, with one exception: **qBittorrent's settings come from the repo** and are written again at every restart, so change them in `modules/services/qbittorrent.nix` (speed limits: `qbittorrent.speedLimits` in `hosts/frogswamp/default.nix`). Torrents themselves are kept.
- **Backups (nightly, A400 + B2):** everything else in the apps: indexers, your lists, history, UI changes.
- **Not backed up:** the media files themselves.

## Notes

- **Speed limits:** downloads are capped at ~230 Mbit/s down and ~80 Mbit/s up, so the rest of the home network (and a football stream) still works while a torrent runs. Without limits, the torrent filled the line and other traffic lost 30–50% of its packets. The **turtle** button in qBittorrent's web UI switches to ~50 / ~12 Mbit/s, e.g. during a match.
- **Disk:** Radarr and Sonarr don't import a download when less than 20 GB would be left free (they still grab it). 4K films are 15–80 GB each.
- **Router:** the provider puts the connection behind its own NAT (CGNAT), so forwarding TCP+UDP **51413** in the router doesn't help: no peer can reach the server from outside. Downloads still work, because qBittorrent connects out to peers. With a public IPv4 address from the provider (paid "static IP"), forwarding 51413 to `192.168.101.10` would give more peers.
- **Legal:** these tools are legal, but torrenting copyrighted films or shows uploads them to others while downloading, which counts as distribution in Poland/the EU. What you download is your responsibility.
