from ambilight import frame_line, screen_color, side_colors, summary, to_hex


def pixel(r, g, b):
    return {"r": r, "g": g, "b": b}


LAYERS = {
    "layer1": {
        "left": {"0": pixel(255, 0, 0), "1": pixel(155, 0, 0)},
        "top": {"0": pixel(0, 255, 0)},
        "right": {"0": pixel(0, 0, 200), "1": pixel(0, 0, 100)},
    }
}


def test_side_colors_average_each_side_of_the_first_layer():
    assert side_colors(LAYERS) == {"left": (205, 0, 0), "top": (0, 255, 0), "right": (0, 0, 150)}


def test_side_colors_without_data():
    assert side_colors(None) == {}
    assert side_colors({"layer1": {"left": {}}}) == {}


def test_screen_color_is_the_average_of_the_sides():
    assert screen_color(side_colors(LAYERS)) == (68, 85, 50)
    assert screen_color({}) is None


def test_hex_and_frame_line():
    assert to_hex((255, 0, 16)) == "#ff0010"
    line = frame_line({"left": (255, 0, 0)}, 12.34)
    assert "left" in line and "#ff0000" in line and "12.3 fps" in line


def test_summary():
    assert summary([], 0, 0, 1) == "No frames read"
    text = summary([0.05, 0.05, 0.1], 3, 2, 1.5)
    assert "3 frames in 1.5 s (2.0 fps), 2 with new colours" in text
    assert "50 ms median" in text and "100 ms p95" in text
