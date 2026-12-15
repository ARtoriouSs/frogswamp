{ pkgs, ... }:
# seerr_hits in custom_templates/seerr.jinja shapes Seerr's search for the voice assistant and picks the best hit.
# Plain jinja2, strict like HA, with HA's to_json/from_json filters
let
  python = pkgs.python3.withPackages (p: [ p.jinja2 ]);
  check = pkgs.writeText "ha-seerr.py" ''
    import json, sys
    from jinja2 import Environment, FileSystemLoader, StrictUndefined

    env = Environment(loader=FileSystemLoader(sys.argv[1]), undefined=StrictUndefined)
    env.filters["to_json"] = json.dumps
    env.filters["from_json"] = json.loads
    macros = env.get_template("seerr.jinja").module
    hits = lambda results, query, today="2026-12-15": json.loads(str(macros.seerr_hits(results, query, today)))

    def movie(id, title, date, votes, status=None):
        r = {"mediaType": "movie", "id": id, "title": title, "releaseDate": date, "voteCount": votes}
        if status is not None:
            r["mediaInfo"] = {"status": status}
        return r

    dune = [
        movie(1170608, "Dune: Part Three", "2026-12-18", 39),
        movie(438631, "Dune", "2021-09-15", 16258, status=5),
        movie(693134, "Dune: Part Two", "2024-02-27", 9268),
        {"mediaType": "person", "id": 1, "name": "Denis Villeneuve"},
        {"mediaType": "tv", "id": 90228, "name": "Dune: Prophecy", "firstAirDate": "2024-11-17", "voteCount": 710,
         "mediaInfo": {"status": 3}},
    ]
    r = hits(dune, "dune")
    assert [h["title"] for h in r["hits"]] == ["Dune: Part Three", "Dune", "Dune: Part Two", "Dune: Prophecy"], r
    assert r["hits"][r["best"]]["title"] == "Dune", r  # released and the same title, not the unreleased first hit
    assert r["hits"][0] == {"type": "movie", "id": 1170608, "title": "Dune: Part Three", "year": 2026,
                            "released": False, "votes": 39, "status": "not requested"}, r["hits"][0]
    assert r["hits"][1]["status"] == "in library"
    assert r["hits"][3] == {"type": "tv", "id": 90228, "title": "Dune: Prophecy", "year": 2024, "released": True,
                            "votes": 710, "status": "downloading"}
    assert hits(dune, "Dune: Part Two")["best"] == 2
    assert hits(dune, "something else")["best"] == 1  # no title match: the first released hit
    assert hits(dune[:1], "dune")["best"] is None  # only unreleased
    assert hits([], "x") == {"hits": [], "best": None}
    many = [movie(n, f"M{n}", "2000-01-01", 1) for n in range(9)]
    assert len(hits(many, "m")["hits"]) == 5
    # the script's answers: Seerr down, refused, found; a request done, already there (202 or 409), refused
    search = lambda found: json.loads(str(macros.seerr_search_result(found, "dune", "2026-12-15")))
    assert search(None) == {"ok": False, "error": "Seerr did not answer"}
    assert search({"status": 500, "content": "boom"}) == {"ok": False, "error": "Seerr did not answer: 500"}
    ok = search({"status": 200, "content": {"results": dune}})
    assert ok["ok"] is True and ok["best"] == 1 and len(ok["hits"]) == 4
    request = lambda answer: json.loads(str(macros.seerr_request_result(answer)))
    assert request({"status": 201, "content": {}}) == {"ok": True}
    assert request({"status": 202, "content": {"message": "No seasons available to request"}}) == {"ok": True, "already": True}
    assert request({"status": 409, "content": {}}) == {"ok": True, "already": True}
    assert request({"status": 400, "content": {"message": "bad"}}) == {"ok": False, "error": "Seerr refused: 400 bad"}
    assert request({"status": 500, "content": "text"}) == {"ok": False, "error": "Seerr refused: 500"}
    assert request(None) == {"ok": False, "error": "Seerr did not answer"}
    no_date = {"mediaType": "movie", "id": 7, "title": "Old"}
    assert hits([no_date], "old")["hits"][0]["year"] is None
  '';
in
pkgs.runCommand "test-ha-seerr" { } ''
  ${python}/bin/python3 -I ${check} ${../modules/services/home-assistant/config/custom_templates}
  touch $out
''
