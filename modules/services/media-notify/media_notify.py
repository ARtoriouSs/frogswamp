"""Notifications about movies and shows: requested, downloading, ready, stuck or not found.

Every 2 minutes it reads the history and queues of Radarr and Sonarr, the requests of Seerr and the torrents of
qBittorrent, and sends what's new through HA's script.send_notification. Who gets what is set on HA's Notifications
tab. The state file remembers what was already seen; without it (first run) old events are skipped.

When HA isn't ready nothing is read, so the events wait for the next run. A source that doesn't answer is skipped
and doesn't touch its part of the state.
"""

import argparse
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.cookiejar import CookieJar

APPS = ("radarr", "sonarr")
HOUR, DAY = 3600, 86400
# an import of a season writes one event per episode: wait until they stop, so it's one message
SETTLE_S = 45
# a grab this long after the request means the episode wasn't there when it was requested
NEW_EPISODE_AFTER_S = HOUR
GRAB_MEMORY_S = 30 * DAY
STUCK_S = 15 * 60
TORRENT_ERROR_S = 5 * 60
NOT_FOUND_H = 24
TORRENT_ERRORS = {
    "error": "qBittorrent остановил его с ошибкой. Чаще всего это нехватка места или прав на папку",
    "missingFiles": "пропали скачанные файлы",
}


def log(msg):
    print(msg, flush=True)


def timestamp(iso):
    return datetime.fromisoformat(iso).timestamp()


def iso(at):
    return datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------- texts ----------

def ranges(numbers):
    numbers, parts = sorted(set(numbers)), []
    for n in numbers:
        if parts and n == parts[-1][1] + 1:
            parts[-1][1] = n
        else:
            parts.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in parts)


def episodes_text(series, season, numbers):
    word = "серия" if len(set(numbers)) == 1 else "серии"
    return f"{series}: сезон {season}, {word} {ranges(numbers)}"


def movie_text(movie):
    return f"{movie['title']} ({movie['year']})" if movie.get("year") else movie["title"]


def message(id, title, text, key=None):
    return {"id": id, "title": title, "message": text, **({"key": key} if key else {})}


def by_season(episodes):
    """(series title, season, number) rows → one text per season"""
    groups = {}
    for series, season, number in episodes:
        groups.setdefault((series, season), []).append(number)
    return [(episodes_text(series, season, numbers), len(set(numbers))) for (series, season), numbers in groups.items()]


# ---------- decisions, no I/O ----------

def wait_over(seen, current, now, wait_s):
    """Which of the current keys have lasted wait_s and weren't told yet, and the new memory. A key that goes away
    is forgotten, so the same problem later counts again"""
    memory = {key: seen.get(key) or {"since": now, "told": False} for key in current}
    due = [key for key in current if not memory[key]["told"] and now - memory[key]["since"] >= wait_s]
    return due, {key: {**row, "told": row["told"] or key in due} for key, row in memory.items()}


def season_starts(series, seen, now):
    """When each monitored season was requested: "<series id>:<season>" → unix time"""
    known = {key.split(":")[0] for key in seen}
    starts = {}
    for show in series:
        # the first time a show is seen its seasons came with it, a season that appears later was requested now
        default = now if str(show["id"]) in known else timestamp(show["added"])
        for season in show.get("seasons", []):
            if show.get("monitored") and season.get("monitored"):
                key = f"{show['id']}:{season['seasonNumber']}"
                starts[key] = seen.get(key, default)
    return starts


def history_plan(app, records, state, starts, now):
    """Messages for the new history events, and the new state. None as state: the first run, nothing is sent"""
    records = sorted(records, key=lambda r: (timestamp(r["date"]), r["id"]))
    seen = tuple(state["seen"]) if state else None
    fresh = [r for r in records if seen is None or (timestamp(r["date"]), r["id"]) > seen]
    if state and fresh and now - timestamp(fresh[-1]["date"]) < SETTLE_S:
        return [], state
    grabbed = {k: at for k, at in (state or {}).get("grabbed", {}).items() if now - at < GRAB_MEMORY_S}
    ready, started, new = [], [], []
    for r in fresh:
        item = str(r["movieId"] if app == "radarr" else r["episodeId"])
        if app == "radarr":
            row = movie_text(r["movie"]) if r.get("movie") else None
        else:
            row = (r["series"]["title"], r["episode"]["seasonNumber"], r["episode"]["episodeNumber"]) if (
                r.get("series") and r.get("episode")) else None
        if r["eventType"] == "grabbed":
            at = timestamp(r["date"])
            # a second grab replaces a dead download, "Download replaced" tells about that
            if item not in grabbed and row:
                start = starts.get(f"{r['seriesId']}:{row[1]}") if app == "sonarr" else None
                (new if start is not None and at - start > NEW_EPISODE_AFTER_S else started).append(row)
            grabbed[item] = at
        elif r["eventType"] == "downloadFolderImported" and row:
            ready.append(row)
    last = (timestamp(fresh[-1]["date"]), fresh[-1]["id"]) if fresh else seen or (now, 0)
    new_state = {"seen": list(last), "grabbed": grabbed}
    if state is None:
        return [], new_state
    if app == "radarr":
        texts = lambda rows: [(row, 1) for row in dict.fromkeys(rows)]
    else:
        texts = by_season
    out = [message("download_started", "Загрузка началась", text, app) for text, _ in texts(started)]
    out += [message("new_episode", "Качается новая серия" if n == 1 else "Качаются новые серии", text)
            for text, n in texts(new)]
    out += [message("media_ready", "Можно смотреть", text, app) for text, _ in texts(ready)]
    return out, new_state


def stuck_plan(app, queue, seen, now):
    stuck = {}
    for r in queue:
        state, status = r.get("trackedDownloadState"), r.get("trackedDownloadStatus")
        if state in ("importBlocked", "importFailed") or (state == "importPending" and status in ("warning", "error")):
            title = (r.get("movie") or r.get("series") or {}).get("title") or r.get("title") or "?"
            reasons = [text for m in r.get("statusMessages") or [] for text in m.get("messages") or []]
            stuck.setdefault(r.get("downloadId") or str(r["id"]), (title, reasons[0] if reasons else ""))
    due, memory = wait_over(seen, stuck, now, STUCK_S)
    name = app.capitalize()
    out = []
    for key in due:
        title, reason = stuck[key]
        why = f"{name} пишет: {reason.rstrip('.')}" if reason else f"{name} не говорит почему"
        out.append(message("import_stuck", "Скачалось, но не попало в библиотеку",
                           f"{title}. {why}. Посмотри в {name}: Activity → Queue"))
    return out, memory


def not_found_plan(app, missing, seen, now, hours):
    """missing: key → row, released and monitored titles with no file and no download"""
    due, memory = wait_over(seen, missing, now, hours * HOUR)
    rows = [missing[key] for key in due]
    texts = [text for text, _ in by_season(rows)] if app == "sonarr" else rows
    return [message("media_not_found", "Не нашлось, что скачать",
                    f"{text}. За {hours} ч не появилось подходящей раздачи, поиск продолжается") for text in texts], memory


def torrents_plan(torrents, seen, now):
    broken = {t["hash"]: t for t in torrents if t.get("state") in TORRENT_ERRORS}
    due, memory = wait_over(seen, broken, now, TORRENT_ERROR_S)
    return [message("torrent_error", "Торрент сломался", f"{broken[key]['name']}: {TORRENT_ERRORS[broken[key]['state']]}")
            for key in due], memory


def requests_plan(requests, last_id, title_of):
    """last_id None: the first run, nothing is sent"""
    out = []
    for r in sorted(requests, key=lambda r: r["id"]):
        if last_id is None or r["id"] <= last_id:
            continue
        text = title_of(r)
        seasons = [s["seasonNumber"] for s in r.get("seasons") or []]
        if seasons:
            text += f": {'сезон' if len(seasons) == 1 else 'сезоны'} {ranges(seasons)}"
        who = (r.get("requestedBy") or {}).get("displayName")
        out.append(message("media_requested", "Новый запрос", f"{text}. Запрос от {who}" if who else text))
    return out, max([r["id"] for r in requests] + [last_id or 0])


# ---------- I/O ----------

def http(method, url, headers=None, body=None, form=None, opener=None):
    data, headers = None, dict(headers or {})
    if body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with (opener or urllib.request.build_opener()).open(req, timeout=30) as resp:
        raw = resp.read()
    return json.loads(raw) if raw.strip() else None


def secret(name):
    with open(os.path.join(os.environ["CREDENTIALS_DIRECTORY"], name)) as f:
        return f.read().strip()


def api(cfg, app, path):
    return http("GET", cfg[app] + path, {"X-Api-Key": secret(app)})


def home_assistant(cfg, method, path, body=None):
    return http(method, cfg["ha"] + path, {"Authorization": "Bearer " + secret("ha")}, body)


def not_found_hours(cfg):
    try:
        state = home_assistant(cfg, "GET", "/api/states/input_number.notification_level_media_not_found")["state"]
        return int(float(state)) or NOT_FOUND_H
    except Exception as e:
        log(f"no hours set for media_not_found, using {NOT_FOUND_H}: {e}")
        return NOT_FOUND_H


def check_app(cfg, app, state, now, hours):
    include = "includeMovie=true" if app == "radarr" else "includeSeries=true&includeEpisode=true"
    history = state.get("history")
    since = history["seen"][0] - 1 if history else now - GRAB_MEMORY_S
    # titles before the history: a season requested in between is then known, not a new episode
    titles = api(cfg, app, "/movie" if app == "radarr" else "/series") or []
    starts = season_starts(titles, state.get("seasons", {}), now) if app == "sonarr" else {}
    records = api(cfg, app, f"/history/since?date={iso(since)}&{include}") or []
    queue = (api(cfg, app, f"/queue?pageSize=1000&{include}") or {}).get("records", [])
    if app == "radarr":
        queued = {r.get("movieId") for r in queue}
        missing = {str(m["id"]): movie_text(m) for m in titles
                   if m.get("monitored") and m.get("isAvailable") and not m.get("hasFile") and m["id"] not in queued}
    else:
        queued = {r.get("episodeId") for r in queue}
        wanted = api(cfg, app, "/wanted/missing?pageSize=1000&monitored=true&includeSeries=true") or {}
        missing = {str(e["id"]): (e["series"]["title"], e["seasonNumber"], e["episodeNumber"])
                   for e in wanted.get("records", []) if e["id"] not in queued}
    events, history = history_plan(app, records, history, starts, now)
    stuck, stuck_seen = stuck_plan(app, queue, state.get("stuck", {}), now)
    absent, missing_seen = not_found_plan(app, missing, state.get("missing", {}), now, hours)
    return events + stuck + absent, {"history": history, "stuck": stuck_seen, "missing": missing_seen, "seasons": starts}


def check_torrents(cfg, state, now):
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    http("POST", cfg["qbittorrent"] + "/api/v2/auth/login", opener=opener,
         form={"username": cfg["qbittorrent_user"], "password": secret("qbittorrent")})
    torrents = http("GET", cfg["qbittorrent"] + "/api/v2/torrents/info", opener=opener) or []
    return torrents_plan(torrents, state, now)


def check_requests(cfg, last_id):
    def title_of(request):
        kind, tmdb = request["type"], request["media"]["tmdbId"]
        try:
            found = api(cfg, "seerr", f"/{kind}/{tmdb}")
        except Exception as e:
            log(f"no title for {kind} {tmdb}: {e}")
            return "Фильм" if kind == "movie" else "Сериал"
        if kind == "tv":
            return found["name"]
        return movie_text({"title": found["title"], "year": (found.get("releaseDate") or "")[:4]})

    requests = (api(cfg, "seerr", "/request?take=50&skip=0&sort=added") or {}).get("results", [])
    return requests_plan(requests, last_id, title_of)


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save(path, state):
    with open(path + ".tmp", "w") as f:
        json.dump(state, f)
    os.replace(path + ".tmp", path)


def run(cfg, now):
    try:
        # 404 until HA has loaded its scripts
        home_assistant(cfg, "GET", "/api/states/script.send_notification")
    except Exception as e:
        log(f"HA isn't ready, trying again in the next run: {e}")
        return
    state, hours = load(cfg["state_file"]), not_found_hours(cfg)
    checks = {app: lambda old, app=app: check_app(cfg, app, old or {}, now, hours) for app in APPS}
    checks["torrents"] = lambda old: check_torrents(cfg, old or {}, now)
    checks["requests"] = lambda old: check_requests(cfg, old)
    messages = []
    for name, check in checks.items():
        try:
            found, state[name] = check(state.get(name))
            messages += found
        except Exception as e:
            log(f"{name} skipped: {type(e).__name__}: {e}")
    # saved first: a message lost to an HA error is better than the same one every 2 minutes
    save(cfg["state_file"], state)
    for m in messages:
        log(f"{m['id']}: {m['message']}")
        try:
            home_assistant(cfg, "POST", "/api/services/script/send_notification", m)
        except Exception as e:
            log(f"not sent: {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    with open(parser.parse_args().config) as config:
        run(json.load(config), time.time())
