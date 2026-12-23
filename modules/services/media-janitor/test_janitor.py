from unittest import mock

import janitor
from janitor import File, Item, LibFile, State, Torrent

NOW = 1_000_000_000.0
H = 3600
DL = "/srv/media/downloads/radarr/m.mkv"
LIB = "/srv/media/movies/M (2000)/m.mkv"


def video(path, inode):
    return File(path=path, inode=inode, is_video=True)


def torrent(files, hash="h1", category="radarr", done=True):
    return Torrent(hash=hash, name="Title", category=category, complete=done, files=files)


def movie(inode=1, age_h=1, path=LIB, ref=7, title="M"):
    return LibFile(app="radarr", path=path, inode=inode, added=NOW - age_h * H, title=title, ref=ref)


def item(path, inode, id=None, played=False, pos=0, user="u1", last_h=None):
    last = NOW - last_h * H if last_h is not None else None
    return Item(user=user, id=id or path, path=path, inode=inode, played=played, position=pos, last_played=last)


def state(torrents=(), library=(), items=(), playing=(), queued=()):
    return State(torrents=list(torrents), library=list(library), items=list(items),
                 playing_ids=set(playing), queued_hashes=set(queued))


def imported(**kw):
    # a finished movie: download copy and library copy share inode 1, both seen by Jellyfin
    items = kw.pop("items", [item(DL, 1, id="dl"), item(LIB, 1, id="lib")])
    return state(torrents=[torrent([video(DL, 1)])], library=[movie(1)], items=items, **kw)


# ---------- releasing finished torrents ----------

def test_imported_torrent_released():
    p = janitor.plan(imported(), NOW)
    assert p.remove_torrents == ["h1"]


def test_downloading_torrent_kept():
    s = imported()
    s.torrents[0].complete = False
    assert janitor.plan(s, NOW).remove_torrents == []


def test_not_imported_torrent_kept():
    s = state(torrents=[torrent([video(DL, 1)])], items=[item(DL, 1)])
    assert janitor.plan(s, NOW).remove_torrents == []


def test_torrent_still_in_arr_queue_kept():
    # Radarr keeps a download in its queue until the whole import is done
    assert janitor.plan(imported(queued={"H1"}), NOW).remove_torrents == []


def test_torrent_playing_kept():
    p = janitor.plan(imported(playing={"dl"}), NOW)
    assert p.remove_torrents == [] and any("playing" in r for _, r in p.kept)


def test_library_copy_not_in_jellyfin_yet_kept():
    assert janitor.plan(imported(items=[item(DL, 1, id="dl")]), NOW).remove_torrents == []


def test_other_categories_ignored():
    s = imported()
    s.torrents[0].category = "manual"
    assert janitor.plan(s, NOW).remove_torrents == []


def test_unimported_sample_does_not_block_release():
    s = imported()
    s.torrents[0].files.append(video("/srv/media/downloads/radarr/sample.mkv", 9))
    assert janitor.plan(s, NOW).remove_torrents == ["h1"]


def test_unimported_episode_blocks_release():
    # a pack where Sonarr imported only some episodes: removing it would delete the rest unwatched
    s = imported()
    s.torrents[0].files.append(video("/srv/media/downloads/sonarr/Show.S01E02.mkv", 9))
    p = janitor.plan(s, NOW)
    assert p.remove_torrents == []
    assert any("not imported" in reason for _, reason in p.kept)


def test_sample_folder_does_not_block_release():
    s = imported()
    s.torrents[0].files.append(video("/srv/media/downloads/radarr/Sample/m-trailer.mkv", 9))
    assert janitor.plan(s, NOW).remove_torrents == ["h1"]


def test_watched_mark_moved_to_library_copy():
    s = imported(items=[item(DL, 1, id="dl", played=True, last_h=2), item(LIB, 1, id="lib")])
    assert janitor.plan(s, NOW).user_data == [("u1", "lib", True, 0, NOW - 2 * H)]


def test_resume_position_moved_to_library_copy():
    s = imported(items=[item(DL, 1, id="dl", pos=500), item(LIB, 1, id="lib")])
    assert janitor.plan(s, NOW).user_data == [("u1", "lib", False, 500, None)]


def test_library_mark_not_overwritten():
    s = imported(items=[item(DL, 1, id="dl", pos=500), item(LIB, 1, id="lib", played=True)])
    assert janitor.plan(s, NOW).user_data == []


def test_marks_moved_per_user():
    items = [item(DL, 1, id="dl", played=True, user="a"), item(LIB, 1, id="lib", user="a"),
             item(DL, 1, id="dl", user="b"), item(LIB, 1, id="lib", user="b")]
    assert janitor.plan(imported(items=items), NOW).user_data == [("a", "lib", True, 0, None)]


# ---------- deleting watched titles ----------

def test_unwatched_never_deleted():
    s = state(library=[movie(1, age_h=500)], items=[item(LIB, 1)])
    assert janitor.plan(s, NOW).delete == []


def test_watched_recently_kept():
    # imported long ago, but watched 47 h ago
    s = state(library=[movie(1, age_h=500)], items=[item(LIB, 1, played=True, last_h=47)])
    p = janitor.plan(s, NOW)
    assert p.delete == [] and any("48h" in r for _, r in p.kept)


def test_watched_long_ago_deleted():
    lf = movie(1, age_h=49)
    s = state(library=[lf], items=[item(LIB, 1, played=True, last_h=49)])
    assert janitor.plan(s, NOW).delete == [lf]


def test_watched_without_date_counts_from_import():
    assert janitor.plan(state(library=[movie(1, age_h=47)], items=[item(LIB, 1, played=True)]), NOW).delete == []
    lf = movie(1, age_h=49)
    assert janitor.plan(state(library=[lf], items=[item(LIB, 1, played=True)]), NOW).delete == [lf]


def test_latest_play_of_any_user_counts():
    items = [item(LIB, 1, played=True, last_h=100, user="a"), item(LIB, 1, played=True, last_h=10, user="b")]
    assert janitor.plan(state(library=[movie(1, age_h=500)], items=items), NOW).delete == []


def test_unfinished_replay_ignored():
    # user b only started it again: not played, so their date doesn't count
    lf = movie(1, age_h=500)
    items = [item(LIB, 1, played=True, last_h=100, user="a"), item(LIB, 1, pos=50, last_h=1, user="b")]
    assert janitor.plan(state(library=[lf], items=items), NOW).delete == [lf]


def test_watched_by_any_user_counts():
    lf = movie(1, age_h=49)
    s = state(library=[lf], items=[item(LIB, 1, user="a"), item(LIB, 1, played=True, user="b", last_h=49)])
    assert janitor.plan(s, NOW).delete == [lf]


def test_watched_in_download_copy_counts():
    # watched while downloading, torrent not released yet: the inode is shared
    lf = movie(1, age_h=49)
    s = state(library=[lf], items=[item(DL, 1, played=True, last_h=49)])
    assert janitor.plan(s, NOW).delete == [lf]


def test_watched_playing_kept():
    s = state(library=[movie(1, age_h=49)], items=[item(LIB, 1, id="lib", played=True, last_h=49)], playing={"lib"})
    assert janitor.plan(s, NOW).delete == []


def test_watched_with_torrent_left_kept():
    # the torrent goes first, so its files are never left behind
    s = imported(items=[item(DL, 1, id="dl", played=True, last_h=49), item(LIB, 1, id="lib")], playing={"dl"})
    s.library[0].added = NOW - 49 * H
    assert janitor.plan(s, NOW).delete == []


def test_season_partly_watched():
    eps = [LibFile("sonarr", f"/srv/media/shows/S/e{i}.mkv", i, NOW - 60 * H, "S", (3, i)) for i in (1, 2, 3)]
    # e1, e2 watched 60 h ago, e3 watched 10 h ago, e4 not watched
    eps.append(LibFile("sonarr", "/srv/media/shows/S/e4.mkv", 4, NOW - 60 * H, "S", (3, 4)))
    items = [item(e.path, e.inode, played=e.inode != 4, last_h=10 if e.inode == 3 else 60) for e in eps]
    assert janitor.plan(state(library=eps, items=items), NOW).delete == eps[:2]


# ---------- I/O safety ----------

def test_collect_error_deletes_nothing():
    with mock.patch.object(janitor, "collect", side_effect=RuntimeError("jellyfin down")), \
         mock.patch.object(janitor, "apply") as apply:
        janitor.run({}, now=NOW, dry_run=False)
    apply.assert_not_called()


def test_dry_run_changes_nothing():
    p = janitor.Plan(delete=[movie(1)], remove_torrents=["h1"], user_data=[("u1", "lib", True, 0, NOW)])
    cfg = {"radarr": {"url": "http://r", "key_file": "k"}, "qbittorrent": {"url": "http://q"},
           "jellyfin": {"url": "http://j", "key_file": "k"}}
    with mock.patch.object(janitor, "http", return_value=[]) as http, \
         mock.patch.object(janitor, "read", return_value="x"), \
         mock.patch.object(janitor, "qbit_opener") as qbit:
        janitor.apply(cfg, p, dry_run=True)
    assert all(c.args[0] == "GET" for c in http.call_args_list)
    qbit.assert_not_called()


def test_marks_moved_before_torrent_removed():
    p = janitor.Plan(remove_torrents=["h1"], user_data=[("u1", "lib", True, 0, NOW)])
    cfg = {"qbittorrent": {"url": "http://q"}, "jellyfin": {"url": "http://j", "key_file": "k"}}
    with mock.patch.object(janitor, "http", return_value=None) as http, \
         mock.patch.object(janitor, "read", return_value="x"), mock.patch.object(janitor, "qbit_opener"):
        janitor.apply(cfg, p, dry_run=False)
    urls = [c.args[1] for c in http.call_args_list]
    assert "UserData" in urls[0] and urls[1].endswith("/torrents/delete")
    assert janitor.timestamp(http.call_args_list[0].args[3]["LastPlayedDate"]) == NOW


def test_inode_includes_device(tmp_path):
    # inode numbers repeat across filesystems and btrfs subvolumes, so a file is (device, inode)
    f = tmp_path / "x.mkv"
    f.write_text("x")
    st = f.stat()
    assert janitor.inode(str(f)) == (st.st_dev, st.st_ino)


def test_subtitles_kept_when_library_delete_fails():
    p = janitor.Plan(delete=[movie(1)])
    cfg = {"radarr": {"url": "http://r", "key_file": "k"}}
    with mock.patch.object(janitor, "http", side_effect=RuntimeError("radarr down")), \
         mock.patch.object(janitor, "read", return_value="x"), \
         mock.patch.object(janitor, "remove_subtitles") as subs:
        try:
            janitor.apply(cfg, p, dry_run=False)
        except RuntimeError:
            pass
    subs.assert_not_called()


# ---------- replacing dead torrents ----------

MIN = 60


def dl(hash="h1", state="stalledDL", added_min=10, downloaded=0, names=("m.mkv",), category="radarr"):
    return Torrent(hash=hash, name="Title", category=category, complete=False, files=[], state=state,
                   added_on=NOW - added_min * MIN, downloaded=downloaded, names=list(names))


def run_replace(torrents, at, seen=None, queued=("H1",)):
    return janitor.replace_plan(torrents, set(queued), seen or {}, at)


def test_not_started_after_5_min_is_replaced():
    picks, seen = run_replace([dl()], NOW)
    assert picks == []
    picks, _ = run_replace([dl()], NOW + 5 * MIN, seen)
    assert [(p.hash, p.reason) for p in picks] == [("h1", "didn't start in 5 min")]


def test_started_torrent_is_not_replaced_early():
    _, seen = run_replace([dl(downloaded=1000)], NOW)
    picks, _ = run_replace([dl(downloaded=2000)], NOW + H, seen)
    assert picks == []


def test_no_new_data_for_2_h_is_replaced():
    _, seen = run_replace([dl(downloaded=1000)], NOW)
    picks, _ = run_replace([dl(downloaded=1000)], NOW + 2 * H - MIN, seen)
    assert picks == []
    picks, _ = run_replace([dl(downloaded=1000)], NOW + 2 * H, seen)
    assert [p.reason for p in picks] == ["no new data for 2 h"]


def test_queued_time_does_not_count():
    # waited an hour in qBittorrent's own queue: the 5 minutes start when it becomes active
    _, seen = run_replace([dl(state="queuedDL", added_min=60)], NOW)
    picks, seen = run_replace([dl(state="queuedDL", added_min=120)], NOW + H, seen)
    assert picks == []
    picks, seen = run_replace([dl(state="stalledDL", added_min=120)], NOW + H, seen)
    assert picks == []
    picks, _ = run_replace([dl(state="stalledDL", added_min=125)], NOW + H + 5 * MIN, seen)
    assert [p.reason for p in picks] == ["didn't start in 5 min"]


def test_paused_and_error_states_are_left_alone():
    for state in janitor.INACTIVE_STATES:
        _, seen = run_replace([dl(state=state)], NOW)
        picks, _ = run_replace([dl(state=state)], NOW + 3 * H, seen)
        assert picks == [], state


def test_fake_release_is_replaced_at_once():
    picks, _ = run_replace([dl(names=("Movie.2024.exe", "readme.txt"))], NOW)
    assert [p.reason for p in picks] == ["fake release: Movie.2024.exe"]
    assert len(run_replace([dl(names=("m.rar", "m.r00"))], NOW)[0]) == 1
    assert run_replace([dl(names=("m.mkv", "setup.exe"))], NOW)[0] == []
    assert len(run_replace([dl(names=("sample.mkv", "m.lnk"))], NOW)[0]) == 1  # a sample isn't a video
    assert run_replace([dl(names=())], NOW)[0] == []  # no metadata yet


def test_only_arr_queue_torrents():
    _, seen = run_replace([dl()], NOW, queued=())
    assert run_replace([dl()], NOW + H, seen, queued=())[0] == []
    _, seen = run_replace([dl(category="other")], NOW)
    assert run_replace([dl(category="other")], NOW + H, seen)[0] == []


def test_complete_torrents_are_ignored_and_memory_pruned():
    done = torrent([video(DL, 1)])
    picks, seen = run_replace([done], NOW, seen={"gone": {"downloaded": 0, "since": 0, "active_since": 0}},
                              queued=("H1",))
    assert picks == [] and seen == {}


def test_paused_time_does_not_count():
    # paused by hand for 3 h halfway: resuming doesn't count the pause as "no new data"
    _, seen = run_replace([dl(downloaded=1000)], NOW)
    _, seen = run_replace([dl(state="pausedDL", downloaded=1000)], NOW + 10 * MIN, seen)
    picks, seen = run_replace([dl(downloaded=1000)], NOW + 3 * H, seen)
    assert picks == []
    picks, _ = run_replace([dl(downloaded=1000)], NOW + 5 * H, seen)
    assert [p.reason for p in picks] == ["no new data for 2 h"]


# ---------- replacing: API calls ----------

CFG = {
    "radarr": {"url": "http://r/api/v3", "key_file": "/k"},
    "sonarr": {"url": "http://s/api/v3", "key_file": "/k"},
    "ha": {"url": "http://ha", "token_file": "/t"},
}
BULK = "/queue/bulk?removeFromClient=true&blocklist=true&skipRedownload=false"


def recorder(fail_on=None):
    calls = []

    def fake_http(method, url, headers=None, body=None, form=None, opener=None):
        calls.append((method, url, body))
        if fail_on and fail_on in url:
            raise OSError("down")
    return calls, fake_http


def test_apply_replace_blocklists_and_researches():
    calls, fake = recorder()
    queue = {"H1": {"app": "radarr", "ids": [11], "title": "Dune"}}
    with mock.patch.object(janitor, "http", fake), mock.patch.object(janitor, "read", lambda p: "x"):
        janitor.apply_replace(CFG, [janitor.Replace("h1", "Dune.2021", "radarr", "didn't start in 5 min")], queue, False)
    assert calls[0] == ("DELETE", "http://r/api/v3" + BULK, {"ids": [11]})
    method, url, body = calls[1]
    assert (method, url) == ("POST", "http://ha/api/services/script/send_notification")
    assert body["id"] == "download_replaced" and body["key"] == "radarr"
    assert "Dune" in body["message"] and "Radarr looks for another release" in body["message"]


def test_apply_replace_season_pack_is_one_call():
    calls, fake = recorder()
    queue = {"H2": {"app": "sonarr", "ids": [21, 22, 23], "title": "Sherlock"}}
    with mock.patch.object(janitor, "http", fake), mock.patch.object(janitor, "read", lambda p: "x"):
        janitor.apply_replace(CFG, [janitor.Replace("h2", "Sherlock.S04", "sonarr", "no new data for 2 h")], queue, False)
    deletes = [c for c in calls if c[0] == "DELETE"]
    assert deletes == [("DELETE", "http://s/api/v3" + BULK, {"ids": [21, 22, 23]})]


def test_apply_replace_dry_run_calls_nothing():
    calls, fake = recorder()
    queue = {"H1": {"app": "radarr", "ids": [11], "title": "Dune"}}
    with mock.patch.object(janitor, "http", fake), mock.patch.object(janitor, "read", lambda p: "x"):
        janitor.apply_replace(CFG, [janitor.Replace("h1", "Dune", "radarr", "fake release: a.exe")], queue, True)
    assert calls == []


def test_apply_replace_notification_failure_is_only_logged():
    calls, fake = recorder(fail_on="send_notification")
    queue = {"H1": {"app": "radarr", "ids": [11], "title": "Dune"}}
    with mock.patch.object(janitor, "http", fake), mock.patch.object(janitor, "read", lambda p: "x"):
        janitor.apply_replace(CFG, [janitor.Replace("h1", "Dune", "radarr", "fake release: a.exe")], queue, False)
    assert calls[0][0] == "DELETE"


def test_seen_round_trip_and_broken_file(tmp_path):
    path = str(tmp_path / "progress.json")
    seen = {"h1": {"downloaded": 5, "since": 1.0, "active_since": 1.0}}
    janitor.save_seen(path, seen)
    assert janitor.load_seen(path) == seen
    (tmp_path / "progress.json").write_text("{")
    assert janitor.load_seen(path) == {}
    assert janitor.load_seen(str(tmp_path / "missing.json")) == {}


def test_offline_server_replaces_nothing_and_resets_clocks():
    # no internet: every download stalls, which says nothing about the releases
    _, seen = run_replace([dl(downloaded=1000)], NOW)
    picks, seen = janitor.replace_plan([dl(downloaded=1000)], {"H1"}, seen, NOW + 3 * H, online=False)
    assert picks == []
    picks, seen = run_replace([dl(downloaded=1000)], NOW + 3 * H + MIN, seen)
    assert picks == []  # back online: the 2 h start again
    picks, _ = run_replace([dl(downloaded=1000)], NOW + 5 * H + MIN, seen)
    assert [p.reason for p in picks] == ["no new data for 2 h"]


# ---------- downloads of deleted titles ----------

def test_queue_splits_off_downloads_of_deleted_titles():
    pages = {
        "radarr": {"records": [{"id": 1, "downloadId": "aa", "movieId": 5, "movie": {"title": "Dune"}},
                               {"id": 2, "downloadId": "bb", "movieId": None, "title": "Violent.Night.2022"}]},
        "sonarr": {"records": [{"id": 3, "downloadId": "cc", "seriesId": 0, "title": "Show.S01"}]},
    }
    seen = []

    def fake_arr(cfg, name, method, path, body=None):
        seen.append((name, path))
        return pages[name]
    with mock.patch.object(janitor, "arr", fake_arr):
        queue, orphans = janitor.collect_queue({})
    assert set(queue) == {"AA"}
    assert orphans == {"BB": {"app": "radarr", "title": "Violent.Night.2022"},
                       "CC": {"app": "sonarr", "title": "Show.S01"}}
    # without these flags Radarr/Sonarr hide downloads whose title is gone
    assert "includeUnknownMovieItems=true" in seen[0][1]
    assert "includeUnknownSeriesItems=true" in seen[1][1]


def test_orphan_plan_picks_only_arr_categories():
    ts = [torrent([], hash="bb", done=False), torrent([], hash="cc", category="sonarr"),
          torrent([], hash="dd", category=""), torrent([], hash="aa")]
    orphans = {"BB": {}, "CC": {}, "DD": {}}
    assert [t.hash for t in janitor.orphan_plan(ts, orphans)] == ["bb", "cc"]


def test_apply_orphans_deletes_torrent_with_files():
    calls, fake = recorder()
    cfg = {**CFG, "qbittorrent": {"url": "http://q"}}
    with mock.patch.object(janitor, "http", lambda *a, **kw: calls.append(kw.get("form")) or fake(*a, **kw)), \
         mock.patch.object(janitor, "qbit_opener"):
        janitor.apply_orphans(cfg, [torrent([], hash="bb"), torrent([], hash="cc")], False)
    assert calls[0] == {"hashes": "bb|cc", "deleteFiles": "true"}
    assert calls[1][1] == "http://q/api/v2/torrents/delete"


def test_apply_orphans_dry_run_calls_nothing():
    calls, fake = recorder()
    with mock.patch.object(janitor, "http", fake), mock.patch.object(janitor, "qbit_opener"):
        janitor.apply_orphans({**CFG, "qbittorrent": {"url": "http://q"}}, [torrent([], hash="bb")], True)
        janitor.apply_orphans({**CFG, "qbittorrent": {"url": "http://q"}}, [], False)
    assert calls == []
