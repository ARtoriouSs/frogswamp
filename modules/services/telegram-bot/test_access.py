import json

import pytest

from access import DAY, GUEST_DAYS, PENDING_DAYS, Access

OWNER = 1
PARTNER = 2
DAY = 86400


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def state_file(tmp_path):
    return str(tmp_path / "state.json")


@pytest.fixture
def access(state_file, clock):
    return Access({"owner": OWNER, "partner": PARTNER}, state_file, clock)


def user(user_id, name="Name"):
    return {"id": user_id, "name": name, "username": "handle", "text": "hi"}


def make_guest(access, user_id):
    assert access.request(user(user_id), "let me in")
    assert access.decide(OWNER, user_id, True) == "approved"


def test_roles(access):
    assert access.role(OWNER) == "owner"
    assert access.role(PARTNER) == "partner"
    assert access.role(99) == "stranger"


@pytest.mark.parametrize(
    "role, expected",
    [
        ("owner", {"chat": True, "file": True, "status": True, "guests": True, "print": True}),
        ("partner", {"chat": True, "file": True, "status": True, "guests": False, "print": True}),
        ("guest", {"chat": True, "file": False, "status": False, "guests": False, "print": False}),
    ],
)
def test_permissions_table(access, role, expected):
    user_id = {"owner": OWNER, "partner": PARTNER, "guest": 50}[role]
    if role == "guest":
        make_guest(access, user_id)
    for action, allowed in expected.items():
        assert access.can(user_id, action) is allowed, action


def test_strangers_and_banned_can_do_nothing(access):
    access.request(user(60), "hi")
    access.decide(OWNER, 60, False)
    for user_id in (99, 60):
        for action in ("chat", "file", "status", "guests", "print"):
            assert access.can(user_id, action) is False


def test_request_once_per_stranger(access):
    assert access.request(user(10), "hi") is True
    assert access.request(user(10), "hi again") is False


def test_rate_limit_5_per_hour(access, clock):
    for user_id in range(10, 15):
        assert access.request(user(user_id), "hi") is True
    assert access.request(user(15), "hi") is False
    clock.now += 3601
    assert access.request(user(15), "hi") is True


def test_approve_makes_guest_for_3_days(access, clock):
    access.request(user(10, "Bob"), "hi")
    assert access.decide(OWNER, 10, True) == "approved"
    assert access.role(10) == "guest"
    assert GUEST_DAYS == 3
    listing = access.listing()
    assert listing["guests"][0]["until"] == clock.now + 3 * DAY
    assert listing["guests"][0]["name"] == "Bob"


def test_decline_bans(access):
    access.request(user(10), "hi")
    assert access.decide(OWNER, 10, False) == "declined"
    assert access.role(10) == "banned"


def test_banned_stays_banned(access):
    access.request(user(10), "hi")
    access.decide(OWNER, 10, False)
    assert access.request(user(10), "please") is False
    assert access.role(10) == "banned"


def test_callback_from_non_owner_is_ignored(access):
    make_guest(access, 20)
    access.request(user(10), "hi")
    for actor in (PARTNER, 20, 10):
        assert access.decide(actor, 10, True) is None
    assert access.role(10) == "stranger"
    assert access.decide(OWNER, 10, False) == "declined"


def test_decide_without_pending_is_ignored(access):
    assert access.decide(OWNER, 10, True) is None
    assert access.role(10) == "stranger"


def test_expired_guest_becomes_stranger(access, clock, state_file):
    make_guest(access, 10)
    clock.now += 3 * DAY + 1
    assert access.role(10) == "stranger"
    assert access.can(10, "chat") is False
    assert access.listing()["guests"] == []
    with open(state_file) as file:
        assert json.load(file)["guests"] == {}


def test_pending_expires_after_3_days(access, clock):
    access.request(user(10), "hi")
    assert PENDING_DAYS == 3
    clock.now += 3 * DAY + 1
    assert access.decide(OWNER, 10, True) is None
    assert access.request(user(10), "hi again") is True


def test_pending_expired_dropped_on_load(access, clock, state_file):
    access.request(user(10), "hi")
    clock.now += 3 * DAY + 1
    reloaded = Access({"owner": OWNER, "partner": PARTNER}, state_file, clock)
    assert reloaded.decide(OWNER, 10, True) is None


def test_state_survives_reload(access, clock, state_file):
    make_guest(access, 10)
    access.request(user(11), "hi")
    access.decide(OWNER, 11, False)
    access.request(user(12), "hi")
    reloaded = Access({"owner": OWNER, "partner": PARTNER}, state_file, clock)
    assert reloaded.role(10) == "guest"
    assert reloaded.role(11) == "banned"
    assert reloaded.request(user(12), "again") is False
    assert reloaded.decide(OWNER, 12, True) == "approved"


def test_audience_home_and_system(access):
    assert access.audience("home") == [OWNER, PARTNER]
    assert access.audience("system") == [OWNER]
    missing = Access({"owner": OWNER, "partner": 0}, "/nonexistent/x.json")
    assert missing.audience("home") == [OWNER]


def test_audience_roles(access):
    make_guest(access, 10)
    assert access.audience("admin") == [OWNER]
    assert access.audience("partner") == [PARTNER]
    assert access.audience("guest") == [10]
    assert access.audience(["admin", "guest"]) == [OWNER, 10]
    assert access.audience(["home", "admin"]) == [OWNER, PARTNER]


def test_audience_guest_skips_expired_and_banned(access, clock):
    make_guest(access, 10)
    access.request(user(11), "hi")
    access.decide(OWNER, 11, False)
    clock.now += GUEST_DAYS * DAY + 1
    assert access.audience("guest") == []


def test_audience_unknown_is_empty(access):
    assert access.audience("everyone") == []
    assert access.audience(["everyone"]) == []


def test_revoke_and_unban_owner_only(access):
    make_guest(access, 10)
    access.request(user(11), "hi")
    access.decide(OWNER, 11, False)
    assert access.revoke(PARTNER, 10) is False
    assert access.unban(PARTNER, 11) is False
    assert access.role(10) == "guest"
    assert access.role(11) == "banned"
    assert access.revoke(OWNER, 10) is True
    assert access.unban(OWNER, 11) is True
    assert access.role(10) == "stranger"
    assert access.role(11) == "stranger"
    assert access.revoke(OWNER, 10) is False


def test_owner_and_partner_always_win(state_file, clock):
    with open(state_file, "w") as file:
        json.dump(
            {
                "guests": {str(PARTNER): {"name": "x", "until": clock.now + DAY}},
                "banned": {str(OWNER): {"name": "x"}},
                "pending": {},
                "requests": [],
            },
            file,
        )
    access = Access({"owner": OWNER, "partner": PARTNER}, state_file, clock)
    assert access.role(OWNER) == "owner"
    assert access.role(PARTNER) == "partner"
    assert access.revoke(OWNER, PARTNER) is False
    assert access.unban(OWNER, OWNER) is False


def test_owner_cannot_be_decided(access):
    assert access.request(user(OWNER), "hi") is False
    assert access.decide(OWNER, PARTNER, False) is None
    assert access.role(PARTNER) == "partner"


def test_corrupt_state_starts_empty(state_file, clock, caplog):
    with open(state_file, "w") as file:
        file.write("{not json")
    access = Access({"owner": OWNER, "partner": PARTNER}, state_file, clock)
    assert access.listing() == {"guests": [], "banned": []}
    assert "state" in caplog.text.lower()


def test_broken_state_is_moved_aside(state_file, clock, caplog):
    with open(f"{state_file}.bad", "w") as file:
        file.write("older")
    with open(state_file, "w") as file:
        file.write("{not json")
    access = Access({"owner": OWNER, "partner": PARTNER}, state_file, clock)
    with open(f"{state_file}.bad") as file:
        assert file.read() == "{not json"
    assert "state.json.bad" in caplog.text
    make_guest(access, 10)
    with open(f"{state_file}.bad") as file:
        assert file.read() == "{not json"


def test_wrong_shape_state_is_moved_aside(state_file, clock):
    with open(state_file, "w") as file:
        json.dump([1, 2], file)
    Access({"owner": OWNER, "partner": PARTNER}, state_file, clock)
    with open(f"{state_file}.bad") as file:
        assert json.load(file) == [1, 2]


def test_missing_state_starts_empty(access):
    assert access.listing() == {"guests": [], "banned": []}


def test_write_is_atomic_and_leaves_no_temp(access, tmp_path):
    make_guest(access, 10)
    assert [path.name for path in tmp_path.iterdir()] == ["state.json"]


def test_unset_ids_never_match(state_file, clock):
    access = Access({"owner": 0, "partner": 0}, state_file, clock)
    assert access.role(0) == "stranger"
    assert access.decide(0, 10, True) is None
    assert access.revoke(0, 10) is False
    assert access.unban(0, 10) is False
    assert access.audience("home") == []
    partner_missing = Access({"owner": OWNER}, state_file, clock)
    assert partner_missing.role(0) == "stranger"
    assert partner_missing.role(OWNER) == "owner"


@pytest.mark.parametrize(
    "content",
    [
        {"guests": {"10": {}}},
        {"guests": {"10": {"until": "x"}}},
        {"guests": {"10": 5}},
        {"guests": {"abc": {"until": 5}}},
        {"guests": []},
        {"pending": {"10": {"name": "x"}}},
        {"banned": {"10": "x"}},
        {"requests": ["x"]},
        {"requests": 5},
        [1, 2],
    ],
)
def test_wrong_shape_state_starts_empty(state_file, clock, content, caplog):
    with open(state_file, "w") as file:
        json.dump(content, file)
    access = Access({"owner": OWNER, "partner": PARTNER}, state_file, clock)
    assert access.listing() == {"guests": [], "banned": []}
    assert "state" in caplog.text.lower()


def test_string_ids_are_normalised(access):
    make_guest(access, 10)
    assert access.role("10") == "guest"
    assert access.role("junk") == "stranger"
    assert access.role(None) == "stranger"
    assert access.revoke(str(OWNER), "10") is True


def test_forget_pending_allows_a_new_request(access):
    assert access.request({"id": 10, "name": "A"}, "hi") is True
    access.forget_pending(10)
    access.forget_pending(99)
    assert 10 not in access.pending
    assert access.request({"id": 10, "name": "A"}, "again") is True
