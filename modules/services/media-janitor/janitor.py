"""Remove finished torrents and delete watched titles 48 h after they were last played.

1. A torrent that finished and whose videos were all imported by Radarr/Sonarr
   is removed with its download copy. The library copy is a hardlink, so the title stays. Watched
   marks and resume positions move from the download copy to the library copy.
2. A watched movie or episode is deleted 48 h after it was last played.
3. Unwatched titles are never deleted, and neither are torrents with videos that weren't imported.
4. A Radarr/Sonarr download that doesn't start within 5 minutes, gets no new data for 2 hours, or turns out
   fake (a program or an archive instead of a video) is removed from the queue with blocklist, so the app
   grabs the next release by itself.
5. A download whose movie or show was deleted in Radarr/Sonarr (or Seerr) is removed with its files:
   the apps never stop downloads themselves when a title is deleted.

Decisions live in plan(), a pure function. Everything else is thin I/O around
the qBittorrent, Jellyfin, Radarr and Sonarr APIs. When in
doubt (missing data, API error, someone is watching) nothing is removed.
"""

import argparse
import glob
import json
import os
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from http.cookiejar import CookieJar

CATEGORIES = ("radarr", "sonarr")
VIDEO = (".mkv", ".mp4", ".avi", ".m4v", ".ts", ".webm", ".mov")
SUBTITLES = (".srt", ".ass", ".ssa", ".sub", ".vtt", ".idx")
# a release with one of these and no video is a fake, or something Radarr/Sonarr can't import
FAKE_EXTENSIONS = (".exe", ".lnk", ".scr", ".bat", ".cmd", ".msi", ".com", ".vbs", ".ps1", ".jar",
                   ".rar", ".zip", ".7z", ".iso")
# paused, waiting in qBittorrent's own queue, checking or broken: not a dead swarm
INACTIVE_STATES = ("pausedDL", "stoppedDL", "queuedDL", "checkingDL", "checkingResumeData", "moving",
                   "error", "missingFiles")


@dataclass
class File:
    path: str
    inode: tuple  # (device, inode): inode numbers repeat across filesystems
    is_video: bool


@dataclass
class Torrent:
    hash: str
    name: str
    category: str
    complete: bool
    files: list  # on disk now
    state: str = ""
    added_on: float = 0.0
    downloaded: int = 0
    names: list = field(default_factory=list)  # all file names in the torrent, also before they exist


@dataclass
class LibFile:
    app: str  # radarr | sonarr
    path: str
    inode: tuple
    added: float  # unix time of the import
    title: str
    ref: object  # radarr: movie id; sonarr: (series id, episode file id)


@dataclass
class Item:
    user: str
    id: str
    path: str
    inode: tuple
    played: bool
    position: int  # resume position in ticks
    last_played: float = None  # unix time, None if Jellyfin has no date


@dataclass
class State:
    torrents: list
    library: list
    items: list  # Jellyfin movies and episodes, one per user
    playing_ids: set  # Jellyfin item ids someone is watching now
    queued_hashes: set  # upper-case torrent hashes still in the Radarr/Sonarr queue
    queue: dict = field(default_factory=dict)  # upper-case hash → {"app", "ids": queue record ids, "title"}
    orphans: dict = field(default_factory=dict)  # upper-case hash → {"app", "title"}: its title was deleted


@dataclass
class Plan:
    remove_torrents: list = field(default_factory=list)  # hashes, removed with the download copy
    user_data: list = field(default_factory=list)  # (user, item id, played, position, last played) for library copies
    delete: list = field(default_factory=list)  # LibFile
    kept: list = field(default_factory=list)  # (path, reason)


@dataclass
class Replace:
    hash: str
    name: str
    category: str
    reason: str


def is_sample(path):
    parts = path.lower().split("/")
    return "sample" in parts[-1] or any(d in ("sample", "samples") for d in parts[:-1])


def plan(s, now, watched_after_h=48):
    p = Plan()
    lib_inodes = {f.inode for f in s.library}
    playing = {i.inode for i in s.items if i.id in s.playing_ids}
    last_played = {}  # inode → latest play by anyone who watched it, None when no date
    for i in s.items:
        if i.played:
            prev = last_played.get(i.inode)
            last_played[i.inode] = i.last_played if prev is None else max(prev, i.last_played or prev)
    torrent_inodes = set()

    for t in s.torrents:
        if t.category not in CATEGORIES:
            continue
        torrent_inodes.update(f.inode for f in t.files)
        imported = [f for f in t.files if f.is_video and f.inode in lib_inodes]
        if not t.complete or not imported or t.hash.upper() in s.queued_hashes:
            continue
        missing = [f for f in t.files if f.is_video and f.inode not in lib_inodes and not is_sample(f.path)]
        if missing:
            # removing the torrent would delete these unwatched, so keep it
            names = ", ".join(os.path.basename(f.path) for f in missing)
            p.kept.append((t.name, f"{len(missing)} videos not imported: {names}"))
            continue
        if any(f.inode in playing for f in t.files):
            p.kept.append((t.name, "torrent is playing now"))
            continue
        moves, ready = [], True
        for f in imported:
            lib_items = {i.user: i for i in s.items if i.inode == f.inode and i.path != f.path}
            if not lib_items:
                ready = False  # Jellyfin hasn't seen the library copy yet
                break
            for d in (i for i in s.items if i.path == f.path and (i.played or i.position)):
                lib = lib_items.get(d.user)
                if lib is None:
                    ready = False
                elif not lib.played and not lib.position:
                    moves.append((d.user, lib.id, d.played, d.position, d.last_played))
        if not ready:
            p.kept.append((t.name, "library copy not in Jellyfin yet"))
            continue
        p.user_data.extend(moves)
        p.remove_torrents.append(t.hash)

    for f in s.library:
        if f.inode not in last_played:
            continue
        if now - (last_played[f.inode] or f.added) < watched_after_h * 3600:
            p.kept.append((f.path, f"watched less than {watched_after_h}h ago"))
        elif f.inode in playing:
            p.kept.append((f.path, "watched, but playing now"))
        elif f.inode in torrent_inodes:
            p.kept.append((f.path, "watched, waiting for its torrent to be removed"))
        else:
            p.delete.append(f)
    return p


def fake_file(names):
    """The first suspicious file of a torrent without a real video, else None"""
    if any(n.lower().endswith(VIDEO) and not is_sample(n) for n in names):
        return None
    return next((os.path.basename(n) for n in names if n.lower().endswith(FAKE_EXTENSIONS)), None)


def replace_plan(torrents, queued, seen, now, start_s=300, stall_s=7200, online=True):
    """Downloads to replace, and the new progress memory: hash → downloaded, since (last time it grew)
    and active_since (first run that saw it active). Offline (qBittorrent has no connection) everything
    stalls, which says nothing about the releases: nothing is replaced and the clocks start again"""
    picks, memory = [], {}
    for t in torrents:
        if t.complete or t.category not in CATEGORIES:
            continue
        old = seen.get(t.hash) or {}
        active = t.state not in INACTIVE_STATES and online
        if active:
            active_since = old.get("active_since") or now
            grew = t.downloaded > old.get("downloaded", 0)
            since = now if grew or old.get("since") is None else max(old["since"], active_since)
        else:
            # paused or queued time doesn't count: both clocks start again when it's active
            active_since, since = None, None
        memory[t.hash] = {"downloaded": t.downloaded, "since": since, "active_since": active_since}
        if t.hash.upper() not in queued or not active:
            continue
        fake = fake_file(t.names)
        if fake:
            reason = f"fake release: {fake}"
        elif t.downloaded == 0 and now - active_since >= start_s:
            reason = f"didn't start in {start_s // 60} min"
        elif t.downloaded > 0 and now - since >= stall_s:
            reason = f"no new data for {stall_s // 3600} h"
        else:
            continue
        picks.append(Replace(t.hash, t.name, t.category, reason))
    return picks, memory


def orphan_plan(torrents, orphans):
    """Radarr/Sonarr torrents whose movie or show no longer exists"""
    return [t for t in torrents if t.category in CATEGORIES and t.hash.upper() in orphans]


# ---------- I/O ----------

def log(msg):
    print(msg, flush=True)


def read(path):
    with open(path) as f:
        return f.read().strip()


def http(method, url, headers=None, body=None, form=None, opener=None):
    data, headers = None, dict(headers or {})
    if body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with (opener or urllib.request.build_opener()).open(req, timeout=60) as resp:
        raw = resp.read()
    return json.loads(raw) if raw.strip() else None


def inode(path):
    try:
        st = os.stat(path)
        return (st.st_dev, st.st_ino)
    except OSError:
        return None


def timestamp(iso):
    return datetime.fromisoformat(iso).timestamp()


def qbit_opener(cfg):
    q = cfg["qbittorrent"]
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    http("POST", q["url"] + "/api/v2/auth/login",
         form={"username": q["username"], "password": read(q["password_file"])}, opener=opener)
    return opener


def arr(cfg, name, method, path, body=None):
    a = cfg[name]
    return http(method, a["url"] + path, {"X-Api-Key": read(a["key_file"])}, body)


def jellyfin(cfg, method, path, body=None):
    j = cfg["jellyfin"]
    return http(method, j["url"] + path, {"X-Emby-Token": read(j["key_file"])}, body)


def collect_torrents(cfg):
    q, opener, out = cfg["qbittorrent"], qbit_opener(cfg), []
    for cat in CATEGORIES:
        for t in http("GET", f"{q['url']}/api/v2/torrents/info?category={cat}", opener=opener) or []:
            listing = http("GET", f"{q['url']}/api/v2/torrents/files?hash={t['hash']}", opener=opener) or []
            files = []
            for f in listing:
                path = os.path.join(t["save_path"], f["name"])
                ino = inode(path)
                if ino is not None:
                    files.append(File(path, ino, path.lower().endswith(VIDEO)))
            out.append(Torrent(t["hash"], t["name"], t["category"], (t.get("completion_on") or -1) > 0, files,
                               state=t.get("state", ""), added_on=t.get("added_on") or 0.0,
                               downloaded=t.get("downloaded") or 0, names=[f["name"] for f in listing]))
    return out


def collect_library(cfg):
    out = []
    for movie in arr(cfg, "radarr", "GET", "/movie") or []:
        mf = movie.get("movieFile")
        if mf and (ino := inode(mf["path"])) is not None:
            out.append(LibFile("radarr", mf["path"], ino, timestamp(mf["dateAdded"]), movie["title"], movie["id"]))
    for series in arr(cfg, "sonarr", "GET", "/series") or []:
        for ef in arr(cfg, "sonarr", "GET", f"/episodefile?seriesId={series['id']}") or []:
            if (ino := inode(ef["path"])) is not None:
                out.append(LibFile("sonarr", ef["path"], ino, timestamp(ef["dateAdded"]), series["title"],
                                   (series["id"], ef["id"])))
    return out


def collect_items(cfg):
    out = []
    for user in jellyfin(cfg, "GET", "/Users"):
        query = "Recursive=true&Fields=Path&IncludeItemTypes=Movie,Episode"
        for it in jellyfin(cfg, "GET", f"/Users/{user['Id']}/Items?{query}")["Items"]:
            ino = inode(it.get("Path") or "")
            if ino is not None:
                ud = it.get("UserData") or {}
                out.append(Item(user["Id"], it["Id"], it["Path"], ino, bool(ud.get("Played")),
                                int(ud.get("PlaybackPositionTicks") or 0),
                                timestamp(ud["LastPlayedDate"]) if ud.get("LastPlayedDate") else None))
    return out


def collect_queue(cfg):
    """The queue by hash, and apart from it the downloads whose title was deleted (the apps list those
    only with includeUnknown…Items)"""
    out, orphans = {}, {}
    for name, include, ref in (("radarr", "Movie", "movieId"), ("sonarr", "Series", "seriesId")):
        page = arr(cfg, name, "GET",
                   f"/queue?pageSize=1000&include{include}=true&includeUnknown{include}Items=true") or {}
        for r in page.get("records", []):
            if not r.get("downloadId"):
                continue
            if not r.get(ref):
                orphans[r["downloadId"].upper()] = {"app": name, "title": r.get("title", "")}
                continue
            entry = out.setdefault(r["downloadId"].upper(), {"app": name, "ids": [], "title": ""})
            entry["ids"].append(r["id"])
            entry["title"] = (r.get("movie") or r.get("series") or {}).get("title") or r.get("title", "")
    return out, orphans


def collect(cfg):
    queue, orphans = collect_queue(cfg)
    return State(
        torrents=collect_torrents(cfg),
        library=collect_library(cfg),
        items=collect_items(cfg),
        playing_ids={s["NowPlayingItem"]["Id"] for s in jellyfin(cfg, "GET", "/Sessions") or []
                     if s.get("NowPlayingItem")},
        queued_hashes=set(queue),
        queue=queue,
        orphans=orphans,
    )


def remove_subtitles(video_path, dry_run):
    stem = os.path.splitext(video_path)[0]
    for sub in glob.glob(glob.escape(stem) + ".*"):
        if sub.lower().endswith(SUBTITLES):
            log(f"{'would delete' if dry_run else 'deleting'} subtitle {sub}")
            if not dry_run:
                os.remove(sub)


def apply(cfg, p, dry_run):
    verb = "would" if dry_run else "will"
    # marks first: if this fails, the torrent stays and the next run tries again
    for user, item_id, played, position, last in p.user_data:
        log(f"{verb} copy watched state to Jellyfin item {item_id} (played={played}, position={position})")
        if not dry_run:
            body = {"Played": played, "PlaybackPositionTicks": position}
            if last is not None:
                body["LastPlayedDate"] = datetime.fromtimestamp(last, timezone.utc).isoformat()
            jellyfin(cfg, "POST", f"/UserItems/{item_id}/UserData?userId={user}", body)
    if p.remove_torrents:
        log(f"{verb} remove torrents {', '.join(p.remove_torrents)} with their download copies")
        if not dry_run:
            q = cfg["qbittorrent"]
            http("POST", q["url"] + "/api/v2/torrents/delete", opener=qbit_opener(cfg),
                 form={"hashes": "|".join(p.remove_torrents), "deleteFiles": "true"})
    for f in p.delete:
        log(f"{verb} delete {f.app} {f.title} ({f.path})")
        if dry_run:
            remove_subtitles(f.path, dry_run)
            continue
        if f.app == "radarr":
            arr(cfg, "radarr", "DELETE", f"/movie/{f.ref}?deleteFiles=true&addImportExclusion=false")
        else:
            series_id, file_id = f.ref
            eps = [e["id"] for e in arr(cfg, "sonarr", "GET", f"/episode?seriesId={series_id}")
                   if e.get("episodeFileId") == file_id]
            arr(cfg, "sonarr", "PUT", "/episode/monitor", {"episodeIds": eps, "monitored": False})
            arr(cfg, "sonarr", "DELETE", f"/episodefile/{file_id}")
        # only after the video is gone, so a failed delete doesn't leave it without subtitles
        remove_subtitles(f.path, dry_run)


def load_seen(path):
    try:
        with open(path) as f:
            seen = json.load(f)
        return seen if isinstance(seen, dict) else {}
    except (OSError, ValueError):
        return {}


def save_seen(path, seen):
    with open(path + ".tmp", "w") as f:
        json.dump(seen, f)
    os.replace(path + ".tmp", path)


def notify(cfg, key, title, message):
    ha = cfg.get("ha")
    if not ha:
        return
    try:
        http("POST", ha["url"] + "/api/services/script/send_notification",
             {"Authorization": "Bearer " + read(ha["token_file"])},
             {"id": "download_replaced", "key": key, "title": title, "message": message})
    except Exception as e:
        log(f"notification failed: {e}")


def apply_replace(cfg, replaces, queue, dry_run):
    for r in replaces:
        entry = queue.get(r.hash.upper())
        if not entry:
            continue
        app = entry["app"]
        log(f"{'would replace' if dry_run else 'replacing'} {r.name} ({app}): {r.reason}")
        if dry_run:
            continue
        # blocklist and no skipRedownload: the app searches again and grabs the next release
        arr(cfg, app, "DELETE", "/queue/bulk?removeFromClient=true&blocklist=true&skipRedownload=false",
            {"ids": entry["ids"]})
        notify(cfg, app, "Download replaced",
               f"{entry['title'] or r.name}: {r.reason}. {app.capitalize()} looks for another release")


def apply_orphans(cfg, torrents, dry_run):
    if not torrents:
        return
    log(f"{'would remove' if dry_run else 'removing'} downloads of deleted titles with their files: "
        f"{', '.join(t.name for t in torrents)}")
    if not dry_run:
        q = cfg["qbittorrent"]
        http("POST", q["url"] + "/api/v2/torrents/delete", opener=qbit_opener(cfg),
             form={"hashes": "|".join(t.hash for t in torrents), "deleteFiles": "true"})


def enforce_one_season(cfg, dry_run):
    for series in arr(cfg, "sonarr", "GET", "/series") or []:
        if series.get("monitorNewItems", "none") != "none":
            log(f"{'would set' if dry_run else 'setting'} monitor new seasons = none for {series['title']}")
            if not dry_run:
                series["monitorNewItems"] = "none"
                arr(cfg, "sonarr", "PUT", f"/series/{series['id']}", series)


def run(cfg, now, dry_run):
    try:
        state = collect(cfg)
    except Exception as e:
        log(f"could not collect state, deleting nothing: {e}")
        return
    p = plan(state, now, cfg.get("watched_after_h", 48))
    log(f"{'dry run: ' if dry_run else ''}{len(p.remove_torrents)} torrents to remove, "
        f"{len(p.delete)} files to delete, {len(p.kept)} kept")
    for path, reason in p.kept:
        log(f"keeping {path}: {reason}")
    orphans = orphan_plan(state.torrents, state.orphans)
    for step, fn, args in (("apply", apply, (cfg, p, dry_run)), ("deleted titles", apply_orphans, (cfg, orphans, dry_run)),
                           ("one season", enforce_one_season, (cfg, dry_run))):
        try:
            fn(*args)
        except Exception as e:
            log(f"FAILED {step}: {e}")
    try:
        path = cfg.get("state_file", "/var/lib/media-janitor/progress.json")
        q = cfg["qbittorrent"]
        online = (http("GET", q["url"] + "/api/v2/transfer/info", opener=qbit_opener(cfg)) or {}).get(
            "connection_status") != "disconnected"
        if not online:
            log("qBittorrent is offline, replacing nothing")
        picks, seen = replace_plan(state.torrents, state.queued_hashes, load_seen(path), now,
                                   cfg.get("start_timeout_min", 5) * 60, cfg.get("stall_timeout_h", 2) * 3600, online)
        save_seen(path, seen)
        apply_replace(cfg, picks, state.queue, dry_run)
    except Exception as e:
        log(f"FAILED replace: {e}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    run(json.load(open(args.config)), time.time(), args.dry_run)


if __name__ == "__main__":
    main()
