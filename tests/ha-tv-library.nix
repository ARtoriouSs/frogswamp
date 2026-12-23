{ pkgs, ... }:
# The macros in custom_templates/tv_library.jinja shape Jellyfin answers for the voice assistant and build the
# Kodi add-on URL. Plain jinja2 renders them like HA does, with HA's to_json/from_json filters added
let
  python = pkgs.python3.withPackages (p: [ p.jinja2 ]);
  check = pkgs.writeText "ha-tv-library.py" ''
    import json, sys
    from jinja2 import Environment, FileSystemLoader, StrictUndefined

    # strict like HA: a missing key used in a filter is an error there
    env = Environment(loader=FileSystemLoader(sys.argv[1]), undefined=StrictUndefined)
    env.filters["to_json"] = json.dumps
    env.filters["from_json"] = json.loads
    macros = env.get_template("tv_library.jinja").module

    def call(name, *args):
        return json.loads(str(getattr(macros, name)(*args)))

    hits = lambda items: call("library_hits", items)
    episodes = lambda items, season, episode: call("episode_hits", items, season, episode)
    pick = lambda items: call("series_pick", items, 0)
    pick_season = lambda items, season: call("series_pick", items, season)
    kodi_file = lambda item_id, addon: str(macros.kodi_file(item_id, addon)).strip()

    # duplicate copy during import: one hit, the library copy
    items = [
        {"Id": "a" * 32, "Type": "Movie", "Name": "Home Alone", "ProductionYear": 1990, "Path": "/srv/media/downloads/radarr/x.mkv"},
        {"Id": "b" * 32, "Type": "Movie", "Name": "Home Alone", "ProductionYear": 1990, "Path": "/srv/media/movies/Home Alone (1990)/x.mkv"},
        {"Id": "c" * 32, "Type": "Series", "Name": "Severance", "ProductionYear": 2022, "Path": "/srv/media/shows/Severance"},
    ]
    assert hits(items) == [
        {"id": "b" * 32, "type": "movie", "title": "Home Alone", "year": 1990},
        {"id": "c" * 32, "type": "series", "title": "Severance", "year": 2022},
    ], hits(items)
    # only the download copy so far: it is the hit
    assert hits(items[:1]) == [{"id": "a" * 32, "type": "movie", "title": "Home Alone", "year": 1990}]
    # an unmatched download keeps its torrent name (no year): left out when the library has that title
    torrent = {"Id": "d" * 32, "Type": "Movie", "Name": "Home.Alone.1990.2160p.UHD.Remux", "Path": "/srv/media/downloads/radarr/h.mkv"}
    assert [h["id"] for h in hits([items[1], torrent])] == ["b" * 32]
    assert [h["id"] for h in hits([torrent])] == ["d" * 32]  # only the download: it is the hit
    other = {**torrent, "Id": "9" * 32, "Name": "Heat.1995.Remux"}
    assert [h["id"] for h in hits([items[1], other])] == ["b" * 32, "9" * 32]  # another title stays
    sequel = {**torrent, "Id": "8" * 32, "Name": "Home.Alone.2.Lost.in.New.York.1992.Remux"}
    assert [h["id"] for h in hits([items[1], sequel])] == ["b" * 32, "8" * 32]  # title and year must match
    assert len(hits([{**items[2], "Id": f"{n:032x}", "Name": f"S{n}"} for n in range(9)])) == 5
    assert hits([]) == []

    eps = [{"Id": f"{n:032x}", "SeriesName": "Severance", "ParentIndexNumber": 1, "IndexNumber": n, "Name": f"E{n}"} for n in (1, 2, 3)]
    assert episodes(eps, 1, 3) == [{"id": f"{3:032x}", "series": "Severance", "season": 1, "episode": 3, "title": "E3"}]
    assert episodes(eps, 2, 1) == []  # season not in the library
    assert episodes(eps, 1, 9) == []  # episode not in the library

    # the last watched or started episode (by last played date) decides: fully watched or 70 % or more → the next
    # one, under 70 % → that one again. Nothing watched → the first episode
    def e(n, played=False, pct=0, at=None):
        data = {"Played": played, "PlayedPercentage": pct}
        if at:
            data["LastPlayedDate"] = f"2026-12-{at:02d}T20:00:00.0000000Z"
        return {**eps[n - 1], "UserData": data}

    first = {"id": f"{1:032x}", "series": "Severance", "season": 1, "episode": 1, "title": "E1"}
    assert pick([e(1), e(2), e(3)]) == {**first, "pick": "next"}  # nothing watched
    assert pick([e(1, played=True, at=1), e(2), e(3)])["episode"] == 2  # watched → next
    resume = pick([e(1, played=True, at=1), e(2, pct=40, at=2), e(3)])  # started, under 70 %
    assert resume["episode"] == 2 and resume["pick"] == "resume", resume
    assert pick([e(1, played=True, at=1), e(2, pct=75, at=2), e(3)])["episode"] == 3  # 70 % or more → next
    assert pick([e(1, pct=30, at=2), e(2, played=True, at=1), e(3)])["episode"] == 1  # the latest one decides
    assert pick([e(1, pct=30, at=1), e(2, played=True, at=2), e(3)])["episode"] == 3
    assert pick([e(1, played=True, at=1), e(2, played=True, at=2), e(3, played=True, at=3)]) == {}  # finale watched
    assert pick([e(1, played=True), e(2, played=True), e(3)])["episode"] == 3  # marked watched, no dates: by order
    assert pick([]) == {}
    # a season only: the same rule inside that season
    s2 = [{**eps[n - 1], "Id": f"{n + 10:032x}", "ParentIndexNumber": 2, "UserData": {"Played": False, "PlayedPercentage": 0}} for n in (1, 2)]
    assert pick_season([e(1, played=True, at=1), e(2)] + s2, 2)["season"] == 2
    assert pick_season([e(1, played=True, at=1), e(2)] + s2, 2)["episode"] == 1
    assert pick_season([e(1, played=True, at=1), e(2)] + s2, 1)["episode"] == 2
    assert pick_season(s2, 3) == {}
    # specials (season 0) are never picked by themselves
    special = {"Id": "f" * 32, "SeriesName": "Severance", "ParentIndexNumber": 0, "IndexNumber": 1, "Name": "Special",
               "UserData": {"Played": False, "PlayedPercentage": 20}}
    assert pick([special, e(1, played=True), e(2)])["episode"] == 2
    # extras without a season or an episode number (Jellyfin lists them last) are never picked
    # Jellyfin leaves the number keys out for them
    extra = {"Id": "e" * 32, "SeriesName": "Severance", "Name": "Mini episode",
             "UserData": {"Played": False, "PlayedPercentage": None}}
    assert pick([e(1, played=True), e(2, played=True), e(3, played=True), extra]) == {}

    # what is there, for "that episode isn't there": seasons with their first and last episode, specials and extras left out
    available = lambda items: call("seasons_available", items)
    s4 = [{**eps[n - 1], "ParentIndexNumber": 4} for n in (1, 2, 3)]
    assert available(s4 + [special, extra]) == [{"season": 4, "episodes": [1, 3]}]
    assert available(eps + s4) == [{"season": 1, "episodes": [1, 3]}, {"season": 4, "episodes": [1, 3]}]
    assert available([]) == []

    assert kodi_file("b" * 32, "jellyfin") == "plugin://plugin.video.jellyfin/?mode=play&id=" + "b" * 32
    assert kodi_file("b" * 32, "jellycon") == "plugin://plugin.video.jellycon/?mode=PLAY&item_id=" + "b" * 32
  '';
in
pkgs.runCommand "test-ha-tv-library" { } ''
  ${python}/bin/python3 -I ${check} ${../modules/services/home-assistant/config/custom_templates}
  touch $out
''
