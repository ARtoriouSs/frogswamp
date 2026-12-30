import struct

from listening import AFTER_QUESTION, AFTER_REPLY, MAX_CHAIN, FollowUps, Hearing, needs_claude

LOUD, QUIET = 4000, 60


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


def test_old_wake_word_sent_with_a_follow_up():
    """The Satellite1 sends the wake word that began the conversation with each follow-up too"""
    now = [100.0]
    follow_ups = FollowUps(clock=lambda: now[0])
    follow_ups.started("Hey Jarvis")
    follow_ups.replied(question=False)
    now[0] += 40
    follow_ups.finished()
    now[0] += 0.07
    assert follow_ups.started("Hey Jarvis") == AFTER_REPLY
    # said again after the answer: its sound takes 0.3 s, so it can't start that soon
    follow_ups.replied(question=True)
    follow_ups.finished()
    now[0] += 0.4
    assert follow_ups.started("Hey Jarvis") is None and follow_ups.chain == 0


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


def tone(level, seconds):
    """32 ms chunks like the Satellite's, a square wave with this level"""
    for _ in range(round(seconds / 0.032)):
        yield struct.pack("<512h", *([level, -level] * 256))


def hear(*parts, window=10, probability=0.0, in_command=False):
    """Seconds until it stops listening, None when it goes on; HA's detector stays stuck at one value"""
    hearing = Hearing(window)
    for level, seconds in parts:
        for chunk in tone(level, seconds):
            hearing.sound(chunk)
            for _ in range(4):
                if not hearing.heard(0.008, probability, in_command):
                    return round(hearing.seconds, 1), hearing.ended_by
    return None


def test_two_quiet_seconds_end_the_answer_when_the_detector_is_stuck():
    for stuck in (dict(), dict(probability=0.9, in_command=True)):
        ended, by = hear((QUIET, 1), (LOUD, 1.5), (QUIET, 8), **stuck)
        assert 4.4 <= ended <= 4.8 and by == "quiet"
    # also a quiet voice, and after the wake word
    ended, _ = hear((QUIET, 1), (400, 1.5), (QUIET, 8), window=None)
    assert 4.4 <= ended <= 4.8


def test_a_shorter_pause_goes_on():
    ended, _ = hear((QUIET, 1), (LOUD, 1), (QUIET, 1.5), (LOUD, 1), (QUIET, 5))
    assert 6.4 <= ended <= 6.8


def test_speech_that_starts_late_is_not_cut():
    ended, by = hear((QUIET, 4.3), (LOUD, 2), (QUIET, 4), window=5)
    assert 8.2 <= ended <= 8.6 and by == "quiet"


def test_silence_and_a_click_only_end_with_the_window():
    assert hear((QUIET, 12), window=5) == (5.0, "window")
    assert hear((QUIET, 1), (LOUD, 0.1), (QUIET, 12), window=5) == (5.0, "window")
    assert hear((QUIET, 12), window=None) is None
