import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from jobs import (
    JobError,
    advance,
    alarms,
    describe_action,
    needs_summary,
    parse_job,
    rang_lately,
    snooze_minutes,
    snoozed_speech,
    timeline,
    wait_text,
)

TZ = ZoneInfo("Europe/Warsaw")
NOW = datetime(2026, 11, 19, 8, 0, tzinfo=TZ)


class FakeHome:
    def __init__(self, exposed=(), presence=None, satellites=None, named=()):
        self._named = list(named)
        self._exposed = set(exposed)
        self._presence = presence or {}
        self._satellites = satellites or {}

    def exists(self, entity_id):
        if self._named:
            return entity_id in [c["entity_id"] for c in self._named]
        return "missing" not in entity_id

    def candidates(self):
        return self._named

    def exposed(self, entity_id):
        return entity_id in self._exposed

    def presence_sensors(self, area):
        return self._presence.get(area, [])

    def satellites(self, area):
        if area is None:
            return [e for entities in self._satellites.values() for e in entities]
        return self._satellites.get(area, [])

    def select_options(self, entity_id):
        return ["Flat white", "Espresso"] if entity_id == "input_select.coffee_beverage" else []


HOME = FakeHome(
    exposed={"light.hall", "scene.evening", "media_player.tv", "climate.bedroom", "lock.front", "switch.guest_towel_heat"}
)

BACK_HOME = {
    "title": "тёплые полы в большой ванной, когда вернусь",
    "arm_when": [{"type": "person", "who": "owner", "state": "away", "for_min": 10}],
    "run_when": [{"type": "person", "who": "owner", "state": "home", "for_min": 1}],
    "do": [{"type": "heat", "device": "floor_master", "minutes": 120}],
}


def job(do=None, run_when=None, **extra):
    return {
        "title": "test",
        "run_when": run_when or [{"type": "time", "in_min": 0}],
        "do": do or [{"type": "notify", "message": "hi"}],
        **extra,
    }


def parse(raw, home=HOME, active=0):
    return parse_job(raw, NOW, home, "j1", active)


def test_parse_back_home_job():
    parsed = parse(json.dumps(BACK_HOME))
    assert parsed.status == "waiting_arm"
    assert parsed.armed_at is None
    assert parsed.expires == NOW + timedelta(hours=24)
    assert parsed.title == BACK_HOME["title"]


def test_no_arm_is_armed_at_once():
    parsed = parse(job())
    assert parsed.status == "armed"
    assert parsed.armed_at == NOW


def test_numeric_strings_accepted():
    parsed = parse(job(do=[{"type": "heat", "device": "towel_guest", "minutes": "60"}]))
    assert parsed.do[0]["minutes"] == 60


def test_bad_json_error():
    with pytest.raises(JobError, match="not valid JSON"):
        parse("{")


def test_limits():
    cond = {"type": "time", "in_min": 1}
    act = {"type": "notify", "message": "x"}
    for bad in (
        job(run_when=[cond] * 6),
        job(do=[act] * 6),
        job(do=[{"type": "turn_on", "entity_id": "light.hall", "minutes": 361}]),
        job(expires_in_min=43201),
    ):
        with pytest.raises(JobError):
            parse(bad)
    with pytest.raises(JobError):
        parse(job(), active=50)
    assert parse(job(expires_in_min=43200)).expires == NOW + timedelta(days=30)
    assert parse(job(do=[{"type": "heat", "device": "towel_guest", "minutes": 360}])).do[0]["minutes"] == 360


def test_missing_title_and_unknown_types():
    for bad in (
        {k: v for k, v in job().items() if k != "title"},
        job(run_when=[{"type": "weather"}]),
        job(do=[{"type": "unlock"}]),
        job(run_when=[{"type": "person", "who": "neighbour", "state": "home"}]),
    ):
        with pytest.raises(JobError):
            parse(bad)


def test_heat_default_and_no_end():
    assert parse(job(do=[{"type": "heat", "device": "towel_guest"}])).do[0]["minutes"] == 120
    assert parse(job(do=[{"type": "heat", "device": "towel_guest", "minutes": 0}])).do[0]["minutes"] == 0
    assert describe_action({"type": "heat", "device": "floor_master", "minutes": 0}) == (
        "включил тёплые полы в большой ванной без ограничения по времени"
    )


def test_asked_by():
    assert parse(job()).asked_by == "owner"
    assert parse(job(asked_by="partner")).asked_by == "partner"
    with pytest.raises(JobError, match="asked_by"):
        parse(job(asked_by="guest"))
    saved = load(dump([parse(job(asked_by="partner"))], []))[0][0]
    assert saved.asked_by == "partner"


def test_heater_entity_refused():
    with pytest.raises(JobError, match="use heat"):
        parse(job(do=[{"type": "turn_on", "entity_id": "switch.guest_towel_heat"}]))


def test_domain_rules():
    def do(action):
        return parse(job(do=[action]))

    with pytest.raises(JobError):
        do({"type": "turn_on", "entity_id": "lock.front"})
    do({"type": "turn_on", "entity_id": "scene.evening"})
    with pytest.raises(JobError):
        do({"type": "turn_off", "entity_id": "scene.evening"})
    do({"type": "turn_off", "entity_id": "media_player.tv"})
    with pytest.raises(JobError):
        do({"type": "turn_on", "entity_id": "media_player.tv"})
    with pytest.raises(JobError):
        do({"type": "turn_on", "entity_id": "light.not_exposed"})
    do({"type": "set_temperature", "entity_id": "climate.bedroom", "temperature": "21.5"})
    with pytest.raises(JobError):
        do({"type": "set_temperature", "entity_id": "light.hall", "temperature": 21})


def test_announce_without_satellite_refused():
    with pytest.raises(JobError, match="use notify"):
        parse(job(do=[{"type": "announce", "message": "hi"}]))
    home = FakeHome(satellites={"living_room": ["assist_satellite.sat1"]})
    parsed = parse(job(do=[{"type": "announce", "message": "hi"}]), home=home)
    assert parsed.do[0]["entities"] == ["assist_satellite.sat1"]


def test_room_presence_without_sensor_refused():
    with pytest.raises(JobError, match="no presence sensor"):
        parse(job(run_when=[{"type": "room_presence", "area": "kitchen"}]))
    home = FakeHome(presence={"kitchen": ["binary_sensor.kitchen_presence"]})
    parsed = parse(job(run_when=[{"type": "room_presence", "area": "kitchen"}]), home=home)
    assert parsed.run_when[0]["entities"] == ["binary_sensor.kitchen_presence"]


def test_time_in_sec():
    parsed = parse(job(run_when=[{"type": "time", "in_sec": 30}]))
    assert parsed.run_when[0]["due"] == (NOW + timedelta(seconds=30)).isoformat()
    assert wait_text(parsed, NOW) == "через 30 сек"
    both = parse(job(run_when=[{"type": "time", "in_min": 1, "in_sec": 30}]))
    assert wait_text(both, NOW) == "через 1 мин 30 сек"
    assert wait_text(parse(job(run_when=[{"type": "time", "in_min": 30}])), NOW) == "через 30 мин"
    assert wait_text(parse(job(run_when=[{"type": "time", "in_min": 90}])), NOW) == "через 1 ч 30 мин"
    assert wait_text(parse(job()), NOW) is None and wait_text(parse(BACK_HOME), NOW) is None
    armed = parse(dict(BACK_HOME, run_when=[{"type": "time", "in_sec": 30, "from": "armed"}]))
    assert armed.run_when[0]["in_min"] == 0.5
    with pytest.raises(JobError):
        parse(job(run_when=[{"type": "time"}]))


def test_time_in_min_resolved():
    parsed = parse(job(run_when=[{"type": "time", "in_min": 40}]))
    assert datetime.fromisoformat(parsed.run_when[0]["due"]) == NOW + timedelta(minutes=40)


def test_at_time_already_passed_today_is_tomorrow():
    early = parse(job(run_when=[{"type": "time", "at": "07:00"}]))
    assert datetime.fromisoformat(early.run_when[0]["due"]) == datetime(2026, 11, 20, 7, 0, tzinfo=TZ)
    later = parse(job(run_when=[{"type": "time", "at": "09:00"}]))
    assert datetime.fromisoformat(later.run_when[0]["due"]) == datetime(2026, 11, 19, 9, 0, tzinfo=TZ)


def test_condition_entity_must_exist():
    with pytest.raises(JobError, match="no entity"):
        parse(job(run_when=[{"type": "state", "entity_id": "binary_sensor.missing_door", "state": "on"}]))
    parsed = parse(job(run_when=[{"type": "state", "entity_id": "binary_sensor.door", "state": "on"}]))
    assert parsed.run_when[0]["state"] == ["on"]


BALCONY = "binary_sensor.living_room_balcony_window_sensor_contact"
NAMED = FakeHome(
    exposed={BALCONY, "light.hall_main", "switch.guest_towel_heat"},
    named=[
        {"entity_id": BALCONY, "name": "Living room balcony window", "aliases": ["Балконное окно"]},
        {"entity_id": "binary_sensor.office_window_sensor_contact", "name": "Office window", "aliases": []},
        {"entity_id": "light.balcony_string_lights", "name": "Balcony string lights", "aliases": []},
        {"entity_id": "light.hall_main", "name": "Hall light", "aliases": ["Свет в прихожей"]},
        {"entity_id": "switch.guest_towel_heat", "name": "Guest towel heater", "aliases": []},
        {"entity_id": "sensor.a", "name": "Twin", "aliases": []},
        {"entity_id": "sensor.b", "name": "Twin", "aliases": []},
    ],
)


def opened(entity_id):
    return job(run_when=[{"type": "changed", "entity_id": entity_id, "to": "on"}])


def test_an_entity_can_be_given_by_its_name():
    # Claude sees the names, not the IDs; the third is its guess of the ID from the name
    for given in (BALCONY, "Living room balcony window", "балконное окно", "binary_sensor.living_room_balcony_window"):
        assert parse(opened(given), NAMED).run_when[0]["entity_id"] == BALCONY
    parsed = parse(job(do=[{"type": "turn_on", "entity_id": "Свет в прихожей"}]), NAMED)
    assert parsed.do[0]["entity_id"] == "light.hall_main"


def test_an_unknown_entity_gets_close_names():
    with pytest.raises(JobError) as error:
        parse(opened("binary_sensor.balcony_door"), NAMED)
    assert "no entity binary_sensor.balcony_door" in str(error.value)
    assert f"Living room balcony window = {BALCONY}" in str(error.value)
    # another kind of device can't be what was meant
    assert "string_lights" not in str(error.value) and "Office" not in str(error.value)
    with pytest.raises(JobError, match="sensor.a.*sensor.b"):
        parse(opened("Twin"), NAMED)
    with pytest.raises(JobError, match="GetLiveContext"):
        parse(opened("sensor.zzz"), NAMED)


def test_a_name_does_not_get_around_the_limits_of_an_action():
    with pytest.raises(JobError, match="use heat"):
        parse(job(do=[{"type": "turn_on", "entity_id": "Guest towel heater"}]), NAMED)
    with pytest.raises(JobError, match="not exposed"):
        parse(job(do=[{"type": "turn_on", "entity_id": "Balcony string lights"}]), NAMED)


def test_changed_without_a_window_means_just_now():
    assert parse(opened(BALCONY), NAMED).run_when[0]["within_min"] == 1


# --- conditions and steps

from jobs import EntityState, advance, check, entities_of  # noqa: E402

OWNER = "person.alexander"
PARTNER = "person.natallia"


def st(state, minutes_ago=60, attributes=None):
    return EntityState(state, attributes or {}, NOW - timedelta(minutes=minutes_ago))


def lookup(states):
    return lambda entity_id: states.get(entity_id)


def at(minutes):
    return NOW + timedelta(minutes=minutes)


def test_back_home_does_not_fire_on_current_presence():
    parsed = parse(BACK_HOME)
    step = advance(parsed, NOW, lookup({OWNER: st("home", 60)}))
    assert parsed.status == "waiting_arm"
    assert not step.run


def test_short_away_does_not_arm():
    parsed = parse(BACK_HOME)
    away_3 = {OWNER: EntityState("not_home", {}, at(-3))}
    step = advance(parsed, NOW, lookup(away_3))
    assert parsed.status == "waiting_arm"
    assert step.next_check == at(7)
    step = advance(parsed, at(1), lookup({OWNER: st("home", 0)}))
    assert parsed.status == "waiting_arm"
    assert not step.run


def test_away_ten_minutes_arms_then_home_runs():
    parsed = parse(BACK_HOME)
    advance(parsed, NOW, lookup({OWNER: st("not_home", 10)}))
    assert parsed.status == "armed"
    assert parsed.armed_at == NOW
    step = advance(parsed, at(60), lookup({OWNER: EntityState("home", {}, at(59))}))
    assert step.run
    assert parsed.status == "done"
    assert parsed.finished_at == at(60)


def test_runs_at_once_when_already_true():
    parsed = parse(job(run_when=[{"type": "numeric", "entity_id": "sensor.bedroom_temp", "below": 20}]))
    step = advance(parsed, NOW, lookup({"sensor.bedroom_temp": st("19.4")}))
    assert step.run


def test_unknown_is_never_true():
    for state in ("unknown", "unavailable"):
        states = lookup({OWNER: st(state, 600)})
        for want in ("home", "away"):
            ok, _ = check({"type": "person", "who": "owner", "state": want, "for_min": 0}, parse(job()), NOW, states)
            assert not ok
    ok, _ = check({"type": "numeric", "entity_id": "sensor.t", "below": 20, "for_min": 0}, parse(job()), NOW,
                  lookup({"sensor.t": st("unknown")}))
    assert not ok
    ok, _ = check({"type": "person", "who": "owner", "state": "away", "for_min": 0}, parse(job()), NOW, lookup({}))
    assert not ok


def test_partner_role():
    parsed = parse(job(run_when=[{"type": "person", "who": "partner", "state": "home"}]))
    assert parsed.run_when[0]["who"] == "partner"


def test_old_wife_role_still_parses():
    parsed = parse(job(run_when=[{"type": "person", "who": "wife", "state": "home"}]))
    assert parsed.run_when[0]["who"] == "partner"


def test_non_string_who_is_job_error():
    with pytest.raises(JobError):
        parse(job(run_when=[{"type": "person", "who": ["owner"], "state": "home"}]))


def test_old_wife_role_in_stored_job_loads():
    stored = json.loads(json.dumps(dump([parse(job())], [])))
    stored["jobs"][0]["run_when"] = [{"type": "person", "who": "wife", "state": "home", "for_min": 0}]
    jobs, _ = load(stored)
    assert jobs[0].run_when[0]["who"] == "partner"


def test_everyone_and_anyone():
    states = lookup({OWNER: st("home"), PARTNER: st("not_home")})
    parsed = parse(job())

    def person(who, state):
        return check({"type": "person", "who": who, "state": state, "for_min": 0}, parsed, NOW, states)[0]

    assert person("anyone", "home")
    assert not person("everyone", "home")
    assert person("partner", "away")
    assert not person("everyone", "away")


def test_changed_within():
    cond = {"type": "changed", "entity_id": "binary_sensor.door", "to": "on", "within_min": 10}
    parsed = parse(job())
    assert check(dict(cond, changed_at=at(-5).isoformat()), parsed, NOW, lookup({"binary_sensor.door": st("on", 5)}))[0]
    assert not check(dict(cond, changed_at=at(-11).isoformat()), parsed, NOW,
                     lookup({"binary_sensor.door": st("on", 11)}))[0]
    assert not check(cond, parsed, NOW, lookup({"binary_sensor.door": st("off", 1)}))[0]


def test_time_from_armed():
    parsed = parse(dict(BACK_HOME, run_when=[{"type": "time", "in_min": 30, "from": "armed"}]))
    advance(parsed, NOW, lookup({OWNER: st("not_home", 10)}))
    assert parsed.status == "armed"
    assert datetime.fromisoformat(parsed.run_when[0]["due"]) == at(30)
    step = advance(parsed, at(10), lookup({OWNER: st("not_home", 20)}))
    assert not step.run
    assert step.next_check == at(30)
    assert advance(parsed, at(30), lookup({})).run


def test_time_window_across_midnight():
    cond = {"type": "time_window", "from": "22:00", "to": "06:00"}
    parsed = parse(job())

    def window(hour, minute=0, day=19):
        return check(cond, parsed, datetime(2026, 11, day, hour, minute, tzinfo=TZ), lookup({}))

    assert window(23, 30)[0]
    assert window(5, 0, day=20)[0]
    ok, next_check = window(12)
    assert not ok
    assert next_check == datetime(2026, 11, 19, 22, 0, tzinfo=TZ)


def test_expiry():
    parsed = parse(BACK_HOME)
    step = advance(parsed, NOW + timedelta(hours=24), lookup({OWNER: st("home")}))
    assert step.expired
    assert not step.run
    assert parsed.status == "expired"


def test_next_check_never_after_expiry():
    parsed = parse(job(run_when=[{"type": "time", "in_min": 600}], expires_in_min=60))
    assert advance(parsed, NOW, lookup({})).next_check == at(60)


def test_finished_job_does_nothing():
    parsed = parse(job())
    assert advance(parsed, NOW, lookup({})).run
    step = advance(parsed, at(1), lookup({}))
    assert not step.run and not step.expired and step.next_check is None


def test_entities_of():
    parsed = parse(
        dict(BACK_HOME, run_when=[{"type": "state", "entity_id": "binary_sensor.door", "state": "on"}])
    )
    assert entities_of(parsed) == {OWNER}
    advance(parsed, NOW, lookup({OWNER: st("not_home", 10)}))
    assert entities_of(parsed) == {"binary_sensor.door"}


# --- leases, storage, texts

from jobs import Lease, add_lease, dump, load, needs_summary, prune, push_text, step_label  # noqa: E402


def test_add_lease_never_shortens():
    long = Lease("light.hall", at(60), "свет", "j1")
    leases = add_lease([], long)
    leases = add_lease(leases, Lease("light.hall", at(30), "свет", "j2"))
    assert leases == [long]
    longer = Lease("light.hall", at(90), "свет", "j3")
    leases = add_lease(leases, longer)
    assert leases == [longer]
    leases = add_lease(leases, Lease("light.office", at(10), "офис", "j4"))
    assert len(leases) == 2


def test_round_trip_keeps_status_and_due():
    parsed = parse(dict(BACK_HOME, run_when=[{"type": "time", "in_min": 30, "from": "armed"}]))
    advance(parsed, NOW, lookup({OWNER: st("not_home", 10)}))
    lease = Lease("light.hall", at(60), "свет", "j1", tries=2)
    jobs, leases = load(json.loads(json.dumps(dump([parsed], [lease]))))
    assert jobs == [parsed]
    assert leases == [lease]
    assert jobs[0].status == "armed"
    assert datetime.fromisoformat(jobs[0].run_when[0]["due"]) == at(30)


def test_prune_keeps_active_and_recent():
    active = parse(BACK_HOME)
    recent = parse(job())
    advance(recent, NOW, lookup({}))
    old = parse(job())
    old.status = "done"
    old.finished_at = NOW - timedelta(hours=25)
    assert prune([active, recent, old], NOW) == [active, recent]


def test_step_labels():
    parsed = parse(BACK_HOME)
    assert step_label(parsed) == "ждёт, пока ты уйдёшь"
    advance(parsed, NOW, lookup({OWNER: st("not_home", 10)}))
    assert step_label(parsed) == "ждёт, пока вернёшься"
    wife = parse(dict(BACK_HOME, arm_when=[], run_when=[{"type": "person", "who": "partner", "state": "home"}]))
    assert step_label(wife) == "ждёт, пока вернётся жена"
    timer = parse(job(run_when=[{"type": "time", "in_min": 40}]))
    assert step_label(timer) == "сработает в 08:40"
    other = parse(job(run_when=[{"type": "numeric", "entity_id": "sensor.t", "below": 20}]))
    assert step_label(other) == "ждёт условий"


def test_push_text_with_lease_end():
    parsed = parse(BACK_HOME)
    title, message = push_text(parsed, ["включил тёплые полы в большой ванной на 2 ч"], [], at(120))
    assert title == "Задание выполнено"
    assert message == "тёплые полы в большой ванной, когда вернусь: включил тёплые полы в большой ванной на 2 ч; выключу в 10:00"
    title, message = push_text(parsed, [], ["тёплые полы в большой ванной: нет связи"], None)
    assert title == "Задание выполнено не полностью"
    assert message.endswith("Не получилось: тёплые полы в большой ванной: нет связи")


def test_notify_only_job_needs_no_summary():
    assert not needs_summary(parse(job()))
    assert needs_summary(parse(BACK_HOME))


def test_describe_action():
    from jobs import describe_action

    assert describe_action({"type": "heat", "device": "floor_master", "minutes": 120}) == (
        "включил тёплые полы в большой ванной на 2 ч"
    )
    assert describe_action({"type": "heat", "device": "towel_guest", "minutes": 90}) == (
        "включил полотенцесушитель в гостевой ванной на 1 ч 30 мин"
    )
    assert describe_action({"type": "turn_on", "entity_id": "light.hall", "minutes": 45}, "Свет в прихожей") == (
        "включил «Свет в прихожей» на 45 мин"
    )
    assert describe_action({"type": "turn_off", "entity_id": "light.hall"}) == "выключил «light.hall»"
    assert describe_action({"type": "notify", "message": "выключи духовку"}) == "напомнил: выключи духовку"


def test_scene_lease_refused():
    with pytest.raises(JobError, match="scene"):
        parse(job(do=[{"type": "turn_on", "entity_id": "scene.evening", "minutes": 30}]))


# --- review fixes

from jobs import note_change  # noqa: E402


def test_changed_needs_a_real_transition():
    parsed = parse(job(run_when=[{"type": "changed", "entity_id": "binary_sensor.door", "to": "on", "within_min": 10}]))
    door = lookup({"binary_sensor.door": st("on", 1)})
    # a fresh last_changed alone (restart, availability blip) is not a change
    assert not advance(parsed, NOW, door).run
    assert not note_change(parsed, "binary_sensor.door", "unavailable", "on", at(-1))
    assert not advance(parsed, NOW, door).run
    assert note_change(parsed, "binary_sensor.door", "off", "on", at(-1))
    assert advance(parsed, NOW, door).run


def test_changed_window_passes():
    parsed = parse(job(run_when=[{"type": "changed", "entity_id": "binary_sensor.door", "to": "on", "within_min": 10}]))
    note_change(parsed, "binary_sensor.door", "off", "on", at(-11))
    assert not advance(parsed, NOW, lookup({"binary_sensor.door": st("on", 11)})).run


def test_from_armed_without_arm_when_runs():
    parsed = parse(job(run_when=[{"type": "time", "in_min": 30, "from": "armed"}]))
    assert datetime.fromisoformat(parsed.run_when[0]["due"]) == at(30)
    assert advance(parsed, at(30), lookup({})).run


def test_past_iso_time_refused():
    with pytest.raises(JobError, match="past"):
        parse(job(run_when=[{"type": "time", "at": "2026-11-18T07:00:00"}]))


def coffee_job(*actions):
    return {"title": "Кофе", "run_when": [{"type": "time", "in_min": 0}], "do": list(actions)}


def test_coffee_action_parses():
    job = parse_job(coffee_job({"type": "coffee", "drink": "Espresso", "amount_ml": 40}), NOW, HOME, "j1", 0)
    assert job.do == [{"type": "coffee", "drink": "Espresso", "amount_ml": 40}]


def test_coffee_keeps_milk_and_two_cups():
    job = parse_job(coffee_job({"type": "coffee", "drink": "Flat white", "milk": 80, "two_cups": True}), NOW, HOME, "j1", 0)
    assert job.do == [{"type": "coffee", "drink": "Flat white", "milk": "80", "two_cups": True}]


def test_coffee_drink_in_any_case():
    job = parse_job(coffee_job({"type": "coffee", "drink": "flat WHITE"}), NOW, HOME, "j1", 0)
    assert job.do[0]["drink"] == "Flat white"


def test_coffee_unknown_drink_lists_names():
    with pytest.raises(JobError, match="Flat white, Espresso"):
        parse_job(coffee_job({"type": "coffee", "drink": "Mocha"}), NOW, HOME, "j1", 0)


def test_coffee_bad_milk():
    with pytest.raises(JobError, match="milk must be one of 90, 80, 70"):
        parse_job(coffee_job({"type": "coffee", "drink": "Espresso", "milk": "60"}), NOW, HOME, "j1", 0)


@pytest.mark.parametrize("amount", ["max", "min"])
def test_coffee_amount_keywords(amount):
    job = parse_job(coffee_job({"type": "coffee", "drink": "Espresso", "amount_ml": amount}), NOW, HOME, "j1", 0)
    assert job.do[0]["amount_ml"] == amount


@pytest.mark.parametrize("amount", [0, 600, "lots"])
def test_coffee_bad_amount(amount):
    with pytest.raises(JobError, match="amount_ml"):
        parse_job(coffee_job({"type": "coffee", "drink": "Espresso", "amount_ml": amount}), NOW, HOME, "j1", 0)


@pytest.mark.parametrize("strength", [4, "4", 4.0])
def test_coffee_keeps_strength_and_aroma(strength):
    coffee = {"type": "coffee", "drink": "Espresso", "strength": strength, "aroma": "Distinctive"}
    job = parse_job(coffee_job(coffee), NOW, HOME, "j1", 0)
    assert job.do == [{"type": "coffee", "drink": "Espresso", "strength": "4", "aroma": "distinctive"}]


@pytest.mark.parametrize("strength", [0, 6, "strong", 2.5])
def test_coffee_bad_strength(strength):
    with pytest.raises(JobError, match="strength must be one of 1, 2, 3, 4, 5"):
        parse_job(coffee_job({"type": "coffee", "drink": "Espresso", "strength": strength}), NOW, HOME, "j1", 0)


def test_coffee_bad_aroma():
    with pytest.raises(JobError, match="aroma must be one of fine, balanced, distinctive"):
        parse_job(coffee_job({"type": "coffee", "drink": "Espresso", "aroma": "nutty"}), NOW, HOME, "j1", 0)


def test_coffee_strength_5_not_in_two_cups():
    coffee = {"type": "coffee", "drink": "Espresso", "strength": 5, "two_cups": True}
    with pytest.raises(JobError, match="two cups"):
        parse_job(coffee_job(coffee), NOW, HOME, "j1", 0)


def test_describe_coffee_strength_and_aroma():
    action = {"type": "coffee", "drink": "Espresso", "strength": "4", "aroma": "distinctive"}
    assert describe_action(action) == "заказал «Espresso», крепость 4, аромат выразительный"


def test_coffee_only_once_per_job():
    coffee = {"type": "coffee", "drink": "Espresso"}
    with pytest.raises(JobError, match="one coffee per job"):
        parse_job(coffee_job(coffee, dict(coffee)), NOW, HOME, "j1", 0)


def test_describe_coffee():
    action = {"type": "coffee", "drink": "Flat white", "amount_ml": 200, "milk": "80", "two_cups": True}
    assert describe_action(action) == "заказал «Flat white», 200 мл, молоко 80 %, две чашки"
    assert describe_action({"type": "coffee", "drink": "Espresso"}) == "заказал «Espresso»"


def test_describe_coffee_amount_keyword():
    assert describe_action({"type": "coffee", "drink": "Espresso", "amount_ml": "max"}) == "заказал «Espresso», большой"


def test_coffee_milk_as_float():
    job = parse_job(coffee_job({"type": "coffee", "drink": "Espresso", "milk": 80.0}), NOW, HOME, "j1", 0)
    assert job.do[0]["milk"] == "80"


def test_timeline_has_the_run_time_only_when_a_time_alone_decides():
    timed = parse(job(run_when=[{"type": "time", "in_min": 10}]))
    mixed = parse(job(run_when=[{"type": "time", "in_min": 10}, {"type": "time_window", "from": "08:00", "to": "22:00"}]))
    waiting = parse(BACK_HOME)
    done = parse(job(run_when=[{"type": "time", "in_min": 10}]))
    done.status = "done"
    assert timeline([timed, mixed, done, waiting]) == [
        {"runs": (NOW + timedelta(minutes=10)).isoformat(), "expires": timed.expires.isoformat()},
        {"runs": None, "expires": mixed.expires.isoformat()},
        {"runs": None, "expires": waiting.expires.isoformat()},
    ]


SATELLITE_HOME = FakeHome(satellites={"living": ["assist_satellite.living_room"]})


def alarm(run_when=None, **extra):
    return job(do=[{"type": "alarm"}], run_when=run_when or [{"type": "time", "at": "07:30"}], **extra)


def test_alarm_rings_late_only_for_15_minutes():
    parsed = parse(alarm(expires_in_min=5), home=SATELLITE_HOME)
    due = NOW + timedelta(hours=23, minutes=30)
    assert parsed.do == [{"type": "alarm"}] and not needs_summary(parsed)
    assert parsed.expires == due + timedelta(minutes=15)
    assert not advance(parsed, due - timedelta(seconds=1), lambda e: None).run
    assert advance(parsed, due + timedelta(minutes=14), lambda e: None).run
    late = parse(alarm(), home=SATELLITE_HOME)
    assert advance(late, due + timedelta(minutes=16), lambda e: None).expired


def test_alarm_days_ahead_does_not_expire_first():
    parsed = parse(alarm([{"type": "time", "at": "2026-11-22T07:30:00"}]), home=SATELLITE_HOME)
    due = datetime(2026, 11, 22, 7, 30, tzinfo=TZ)
    assert not advance(parsed, due - timedelta(minutes=1), lambda e: None).expired
    assert advance(parsed, due, lambda e: None).run


@pytest.mark.parametrize(
    "raw",
    [
        alarm([{"type": "time", "at": "07:30"}, {"type": "person", "who": "owner", "state": "home"}]),
        alarm([{"type": "person", "who": "owner", "state": "home"}]),
        alarm([{"type": "time", "in_min": 5, "from": "armed"}]),
        alarm(arm_when=[{"type": "person", "who": "owner", "state": "away"}]),
    ],
)
def test_alarm_needs_one_time(raw):
    with pytest.raises(JobError, match="one time condition"):
        parse(raw, home=SATELLITE_HOME)


def test_alarm_needs_a_satellite():
    with pytest.raises(JobError, match="no voice satellite"):
        parse(alarm())


def test_alarms_next_first():
    late, early = parse(alarm(), home=SATELLITE_HOME), parse(alarm([{"type": "time", "in_min": 5}]), home=SATELLITE_HOME)
    cancelled = parse(alarm(), home=SATELLITE_HOME)
    cancelled.status = "cancelled"
    found = alarms([late, parse(job()), cancelled, early])
    assert [a["at"] for a in found] == [early.run_when[0]["due"], late.run_when[0]["due"]]


def test_rang_lately():
    first, second = (parse(alarm([{"type": "time", "in_min": 0}]), home=SATELLITE_HOME) for _ in range(2))
    assert rang_lately([first, second], NOW) is None
    advance(first, NOW, lambda e: None)
    advance(second, NOW + timedelta(minutes=10), lambda e: None)
    assert rang_lately([second, first], NOW + timedelta(minutes=11)) is second
    assert rang_lately([second, first], NOW + timedelta(minutes=26)) is None


@pytest.mark.parametrize(
    "text, minutes",
    [
        ("Ещё 10 минут.", 10),
        ("ещё десять минут", 10),
        ("Ну ещё пять минуточек", 5),
        ("еще на 15 минут", 15),
        ("отложи", 10),
        ("Отложи будильник на 20 минут", 20),
        ("отложи на полчаса", 30),
        ("ещё полчасика", 30),
        ("дай поспать", 10),
        ("дай мне ещё поспать", 10),
        ("я ещё немного посплю", 10),
        ("ещё чуть-чуть", 10),
        ("snooze", 10),
        ("отложи до девяти", None),
        ("отложи на час", None),
        ("поставь таймер ещё на 10 минут", None),
        ("не откладывай", None),
        ("ещё 90 минут", None),
        ("выключи будильник", None),
        ("какая погода", None),
        ("сколько ещё ехать", None),
        ("включи тёплый пол ещё на 10 минут", None),
        ("расскажи ещё одну сказку про жабу на болоте ещё 10 минут", None),
    ],
)
def test_snooze_minutes(text, minutes):
    assert snooze_minutes(text) == minutes


def test_snoozed_speech():
    forms = {1: "минуту", 2: "минуты", 5: "минут", 11: "минут", 12: "минут", 21: "минуту", 22: "минуты"}
    assert [snoozed_speech(n).split()[-1] for n in forms] == list(forms.values())


@pytest.mark.parametrize(
    "now_hour, at, confirmed, refused",
    [
        (2, "2026-11-20T07:30:00", False, True),
        (2, "2026-11-20T07:30:00", True, False),
        (2, "07:30", False, False),
        (2, "2026-11-20T01:00:00", False, False),
        (2, "2026-11-21T07:30:00", False, False),
        (8, "2026-11-20T09:30:00", False, False),
        (23, "2026-11-20T07:30:00", False, False),
    ],
)
def test_alarm_at_night_is_for_the_coming_morning(now_hour, at, confirmed, refused):
    raw = alarm([{"type": "time", "at": at}], day_confirmed=confirmed)
    now = NOW.replace(hour=now_hour, minute=40)
    if refused:
        with pytest.raises(JobError, match='"at":"07:30"'):
            parse_job(raw, now, SATELLITE_HOME, "j1", 0)
    else:
        assert parse_job(raw, now, SATELLITE_HOME, "j1", 0).status == "armed"
