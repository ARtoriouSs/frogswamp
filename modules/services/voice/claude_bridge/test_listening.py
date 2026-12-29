import struct

from listening import AFTER_QUESTION, AFTER_REPLY, MAX_CHAIN, FollowUps, Hearing, needs_claude


def test_windows_after_an_answer_and_a_question():
    follow_ups = FollowUps()
    assert follow_ups.started("Hey Jarvis") is None
    assert follow_ups.replied(question=False) and follow_ups.started(None) == AFTER_REPLY == 5
    assert follow_ups.replied(question=True) and follow_ups.started(None) == AFTER_QUESTION == 10
    # nothing was said, the button starts a normal listening
    assert follow_ups.started(None) is None


def test_wake_word_during_the_answer_is_a_new_start():
    follow_ups = FollowUps()
    follow_ups.replied(question=True)
    assert follow_ups.started("Hey Jarvis") is None
    assert follow_ups.started(None) is None


def test_chain_ends_and_the_wake_word_resets_it():
    follow_ups = FollowUps()
    follow_ups.started("Hey Jarvis")
    for _ in range(MAX_CHAIN):
        assert follow_ups.replied(question=True)
        follow_ups.started(None)
    assert not follow_ups.replied(question=True)
    assert follow_ups.started("Hey Jarvis") is None
    assert follow_ups.replied(question=False)


def listen(window, speech_from=None, seconds=20):
    hearing = Hearing(window)
    for step in range(seconds * 8):
        now = step / 8
        speaking = speech_from is not None and now >= speech_from
        if not hearing.heard(0.125, 0.9 if speaking else 0.0, speaking):
            return round(hearing.seconds, 1)
    return None


def test_window_ends_only_without_speech():
    assert listen(5) == 5.0 and listen(10) == 10.0
    assert listen(5, speech_from=4.5) is None
    assert listen(None) is None


def test_note_has_numbers():
    hearing = Hearing(5)
    hearing.sound(struct.pack("<4h", 32767, -32768, 0, 0))
    hearing.sound(b"")
    hearing.heard(0.1, None, False)
    assert "clipped=50.00%" in hearing.note() and "peak=0dB" in hearing.note() and "speech=never" in hearing.note()
    Hearing().note()


def test_only_spoken_commands_go_to_claude():
    assert needs_claude("напомни помыть посуду") and needs_claude("Скажи погоду") and needs_claude("remind me to eat")
    assert not needs_claude("выключи телевизор") and not needs_claude("")
