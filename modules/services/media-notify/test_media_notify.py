import media_notify as m

NOW = m.timestamp("2026-12-27T20:00:00Z")
H = 3600
STATE = {"seen": [NOW - 10 * H, 5], "grabbed": {}}


def ago(seconds):
    return m.iso(NOW - seconds)


def episode(id, number, event, seconds, series=5, season=1):
    return {"id": id, "date": ago(seconds), "eventType": event, "seriesId": series, "episodeId": 200 + number,
            "series": {"title": "Harry Potter"}, "episode": {"seasonNumber": season, "episodeNumber": number}}


def movie(id, event, seconds):
    return {"id": id, "date": ago(seconds), "eventType": event, "movieId": 13, "movie": {"title": "Dune", "year": 2021}}


def short(messages):
    return [(x["id"], x.get("key"), x["title"], x["message"]) for x in messages]


def test_ranges():
    assert m.ranges([3, 1, 2, 5, 5]) == "1–3, 5"
    assert m.episodes_text("X", 2, [4]) == "X: сезон 2, серия 4"


def test_first_run_is_silent_and_remembers():
    out, state = m.history_plan("radarr", [movie(7, "grabbed", 600)], None, {}, NOW)
    assert out == [] and state["seen"] == [NOW - 600, 7] and list(state["grabbed"]) == ["13"]
    assert m.history_plan("radarr", [], None, {}, NOW)[1]["seen"] == [NOW, 0]


def test_movie_started_and_ready():
    out, state = m.history_plan("radarr", [movie(7, "downloadFolderImported", 60), movie(6, "grabbed", 600)], STATE, {}, NOW)
    assert short(out) == [("download_started", "radarr", "Загрузка началась", "Dune (2021)"),
                          ("media_ready", "radarr", "Можно смотреть", "Dune (2021)")]
    assert m.history_plan("radarr", [movie(7, "downloadFolderImported", 60)], state, {}, NOW)[0] == []


def test_season_pack_is_one_message():
    records = [episode(10 + n, n, "downloadFolderImported", 60) for n in range(1, 9)]
    out, _ = m.history_plan("sonarr", records, STATE, {}, NOW)
    assert short(out) == [("media_ready", "sonarr", "Можно смотреть", "Harry Potter: сезон 1, серии 1–8")]


def test_waits_while_events_still_come():
    records = [episode(11, 1, "downloadFolderImported", 60), episode(12, 2, "downloadFolderImported", 5)]
    assert m.history_plan("sonarr", records, STATE, {}, NOW) == ([], STATE)


def test_new_episode_only_long_after_the_request():
    grab = [episode(11, 3, "grabbed", 600)]
    with_request, _ = m.history_plan("sonarr", grab, STATE, {"5:1": NOW - 610}, NOW)
    later, _ = m.history_plan("sonarr", grab, STATE, {"5:1": NOW - 48 * H}, NOW)
    assert short(with_request) == [("download_started", "sonarr", "Загрузка началась", "Harry Potter: сезон 1, серия 3")]
    assert short(later) == [("new_episode", None, "Качается новая серия", "Harry Potter: сезон 1, серия 3")]


def test_replaced_download_is_not_a_new_episode():
    state = {**STATE, "grabbed": {"203": NOW - 3 * H}}
    out, _ = m.history_plan("sonarr", [episode(11, 3, "grabbed", 600)], state, {"5:1": NOW - 48 * H}, NOW)
    assert out == []


def test_season_starts():
    show = {"id": 5, "added": ago(48 * H), "monitored": True,
            "seasons": [{"seasonNumber": 1, "monitored": True}, {"seasonNumber": 2, "monitored": False}]}
    first = m.season_starts([show], {}, NOW)
    assert first == {"5:1": NOW - 48 * H}
    show["seasons"][1]["monitored"] = True
    assert m.season_starts([show], first, NOW) == {"5:1": NOW - 48 * H, "5:2": NOW}


def test_wait_over_tells_once_and_again_after_it_went_away():
    due, seen = m.wait_over({}, ["a"], NOW, 60)
    assert due == []
    due, seen = m.wait_over(seen, ["a"], NOW + 60, 60)
    assert due == ["a"]
    assert m.wait_over(seen, ["a"], NOW + 600, 60)[0] == []
    _, seen = m.wait_over(seen, [], NOW + 700, 60)
    assert m.wait_over(seen, ["a"], NOW + 800, 60) == ([], {"a": {"since": NOW + 800, "told": False}})


def test_import_stuck_once_per_download():
    record = {"id": 1, "downloadId": "ABC", "trackedDownloadState": "importPending", "trackedDownloadStatus": "warning",
              "series": {"title": "Harry Potter"}, "statusMessages": [{"messages": ["Not enough free space."]}]}
    queue = [record, {**record, "id": 2}]
    _, seen = m.stuck_plan("sonarr", queue, {}, NOW)
    out, _ = m.stuck_plan("sonarr", queue, seen, NOW + m.STUCK_S)
    assert [x["message"] for x in out] == [
        "Harry Potter. Sonarr пишет: Not enough free space. Посмотри в Sonarr: Activity → Queue"]
    fine = [{**record, "trackedDownloadStatus": "ok"}, {**record, "trackedDownloadState": "downloading"}]
    assert m.stuck_plan("sonarr", fine, {}, NOW)[1] == {}


def test_not_found_groups_a_season():
    missing = {"201": ("Harry Potter", 1, 1), "202": ("Harry Potter", 1, 2)}
    _, seen = m.not_found_plan("sonarr", missing, {}, NOW, 24)
    assert m.not_found_plan("sonarr", missing, seen, NOW + 23 * H, 24)[0] == []
    out, _ = m.not_found_plan("sonarr", missing, seen, NOW + 24 * H, 24)
    assert [x["message"] for x in out] == [
        "Harry Potter: сезон 1, серии 1–2. За 24 ч не появилось подходящей раздачи, поиск продолжается"]


def test_torrent_error():
    torrents = [{"hash": "a", "name": "Dune.mkv", "state": "missingFiles"}, {"hash": "b", "name": "x", "state": "stalledDL"}]
    _, seen = m.torrents_plan(torrents, {}, NOW)
    out, _ = m.torrents_plan(torrents, seen, NOW + m.TORRENT_ERROR_S)
    assert [x["message"] for x in out] == ["Dune.mkv: пропали скачанные файлы"]


def test_requests():
    rows = [{"id": 12, "type": "tv", "seasons": [{"seasonNumber": 1}], "requestedBy": {"displayName": "Alex"}},
            {"id": 11, "type": "movie", "seasons": []}]
    assert m.requests_plan(rows, None, lambda r: "X") == ([], 12)
    out, last = m.requests_plan(rows, 11, lambda r: "Harry Potter")
    assert [x["message"] for x in out] == ["Harry Potter: сезон 1. Запрос от Alex"] and last == 12
    assert m.requests_plan([], 12, None) == ([], 12)


class Server:
    """Answers http() like the five apps"""

    def __init__(self, monkeypatch, down=()):
        self.sent, self.down, self.history = [], set(down), []
        monkeypatch.setattr(m, "http", self)
        monkeypatch.setattr(m, "secret", lambda name: "s")

    def __call__(self, method, url, headers=None, body=None, form=None, opener=None):
        if any(name in url for name in self.down):
            raise OSError("down")
        if url.endswith("/api/services/script/send_notification"):
            self.sent.append(body)
        if "notification_level" in url:
            return {"state": "0.0"}
        if "/history/since" in url:
            return self.history if "radarr" in url else []
        if "/queue" in url or "/wanted" in url:
            return {"records": []}
        if "/request?" in url:
            return {"results": []}
        return []


CFG = {app: f"http://{app}" for app in ("radarr", "sonarr", "seerr", "qbittorrent", "ha")} | {"qbittorrent_user": "u"}


def test_run_sends_once(monkeypatch, tmp_path):
    cfg, server = CFG | {"state_file": str(tmp_path / "state.json")}, Server(monkeypatch)
    m.run(cfg, NOW - H)
    server.history = [movie(9, "downloadFolderImported", 60)]
    m.run(cfg, NOW)
    m.run(cfg, NOW + 120)
    assert [x["message"] for x in server.sent] == ["Dune (2021)"]


def test_ha_down_keeps_the_events_for_later(monkeypatch, tmp_path):
    cfg, server = CFG | {"state_file": str(tmp_path / "state.json")}, Server(monkeypatch)
    m.run(cfg, NOW - H)
    server.history, server.down = [movie(9, "downloadFolderImported", 60)], {"//ha"}
    m.run(cfg, NOW)
    server.down = set()
    m.run(cfg, NOW + 120)
    assert len(server.sent) == 1


def test_one_app_down_does_not_stop_the_others(monkeypatch, tmp_path):
    cfg, server = CFG | {"state_file": str(tmp_path / "state.json")}, Server(monkeypatch, down=["sonarr", "seerr"])
    m.run(cfg, NOW - H)
    server.history = [movie(9, "downloadFolderImported", 60)]
    m.run(cfg, NOW)
    assert len(server.sent) == 1 and "sonarr" not in m.load(cfg["state_file"])
