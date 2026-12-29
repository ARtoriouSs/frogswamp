from identity import channel_for, person_for_user, speaker_for

PERSONS = [("person.a", "user-a"), ("person.b", "user-b"), ("person.c", None)]


def test_person_for_user_matches():
    assert person_for_user("user-b", PERSONS) == "person.b"


def test_person_for_user_none():
    assert person_for_user(None, PERSONS) is None
    assert person_for_user("stranger", PERSONS) is None


def test_speaker_for_person():
    assert speaker_for("user-a", PERSONS) == {"person": "person.a"}
    assert speaker_for("stranger", PERSONS) is None


def test_speaker_for_always_guest():
    for user_id in ("user-a", "stranger", None):
        assert speaker_for(user_id, PERSONS, always_guest=True) == {"role": "guest", "id": "dashboard"}


def test_speaker_for_satellite():
    assert speaker_for(None, PERSONS, household=True) == {"role": "home"}
    assert speaker_for("user-a", PERSONS, household=True) == {"person": "person.a"}
    assert speaker_for(None, PERSONS, always_guest=True, household=True)["role"] == "guest"


def test_channel_for_app():
    assert channel_for(None) == "assist"
    assert channel_for("") == "assist"


def test_channel_for_satellite():
    assert channel_for("assist_satellite.satellite1") == "satellite1"
    assert channel_for("satellite1") == "satellite1"
