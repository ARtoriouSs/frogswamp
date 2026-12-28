import json

import feed_core as fc

SECOND = 1_000_000


def bins(*decibels):
    """uint16 as on the wire: linear from -60 dB to 0 dB"""
    return [round((db + 60) / 60 * 65535) for db in decibels]


def play(levels, decibels, seconds, start=0):
    result = []
    for frame in range(int(seconds * 25)):
        result = levels.update(bins(*decibels), start + frame * SECOND // 25)
    return result


def test_loud_and_quiet_music_both_reach_the_top():
    for loudest in (-6, -30):
        result = play(fc.Levels(), [loudest] + [loudest - 15] * 7, 2)
        assert result[0] >= 0.95
        assert 0.4 < result[1] < 0.6


def test_silence_stays_dark():
    assert play(fc.Levels(), [-60] * 8, 1) == [0.0] * 8
    levels = fc.Levels()
    play(levels, [-3] * 8, 1)
    assert max(play(levels, [-58] * 8, 60, SECOND)) <= 0.401


def test_ceiling_comes_down_after_a_loud_part():
    levels = fc.Levels()
    play(levels, [-3] * 8, 1)
    assert play(levels, [-15] * 8, 1, SECOND)[0] < 0.7
    assert play(levels, [-15] * 8, 20, 2 * SECOND)[0] >= 0.95


def test_nothing_is_given_before_its_time():
    timeline = fc.Timeline()
    timeline.add(1000, "levels", [0.5] * 8)
    assert timeline.take(999) == {}
    assert timeline.take(1000) == {"levels": [0.5] * 8}
    assert timeline.take(1000) == {}


def test_the_newest_levels_win():
    timeline = fc.Timeline()
    timeline.add(2000, "levels", [0.2] * 8)
    timeline.add(1000, "levels", [0.1] * 8)
    assert timeline.take(3000) == {"levels": [0.2] * 8}


def test_a_beat_between_two_takes_is_not_lost():
    timeline = fc.Timeline()
    timeline.add(1000, "downbeat", True)
    timeline.add(1100, "beat", True)
    timeline.add(1200, "levels", [0.1] * 8)
    assert timeline.take(40_000) == {"downbeat": True, "beat": True, "levels": [0.1] * 8}


def test_late_data_is_dropped():
    timeline = fc.Timeline()
    timeline.add(0, "beat", True)
    assert timeline.take(201_000) == {}


def test_clear_forgets_the_future():
    timeline = fc.Timeline()
    timeline.add(1000, "beat", True)
    timeline.clear()
    assert timeline.take(1000) == {}


def test_playing_needs_the_group_and_fresh_frames():
    playing = fc.Playing()
    playing.group(True)
    assert not playing.value(0)
    playing.frame(0)
    assert playing.value(4_900_000)
    assert not playing.value(5_100_000)
    playing.frame(6 * SECOND)
    playing.group(False)
    assert not playing.value(6 * SECOND)


def test_frames_from_before_a_disconnect_do_not_count():
    playing = fc.Playing()
    playing.group(True)
    playing.frame(0)
    playing.reset()
    assert not playing.value(0)
    playing.group(True)
    assert not playing.value(0)


def test_data_that_came_early_counts_until_it_is_heard():
    playing = fc.Playing()
    playing.group(True)
    playing.frame(30 * SECOND)
    playing.frame(29 * SECOND)
    assert playing.value(34_900_000)
    assert not playing.value(35_100_000)


def test_a_seek_or_stop_forgets_the_data_ahead():
    playing = fc.Playing()
    playing.group(True)
    playing.frame(30 * SECOND)
    playing.stream_over()
    assert not playing.value(SECOND)
    playing.frame(2 * SECOND)
    assert playing.value(SECOND)


def test_message_format():
    assert json.loads(fc.message(True, {"levels": [0.12345] * 8, "downbeat": True})) == {
        "playing": True,
        "levels": [0.123] * 8,
        "beat": False,
        "downbeat": True,
    }
    assert json.loads(fc.message(False, {})) == {"playing": False, "beat": False, "downbeat": False}
