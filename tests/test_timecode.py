import pytest

from studio.timecode import format_timecode, parse_timecode, timecode_from_filename


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("0-00", 0.0),
        ("0-06", 6.0),
        ("1-13", 73.0),
        ("14-13", 853.0),  # a 14-minute video
        ("1:13", 73.0),
        ("0-06.5", 6.5),
        ("1-02-03", 3723.0),
        ("73", 73.0),
    ],
)
def test_parse(text, seconds):
    assert parse_timecode(text) == seconds


@pytest.mark.parametrize("bad", ["", "abc", "1-60", "1-75-00", "1--3", "-5", "1-2-3-4", "0-06 (1)"])
def test_parse_rejects_bad_text(bad):
    with pytest.raises(ValueError):
        parse_timecode(bad)


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(0, "0-00"), (6, "0-06"), (73, "1-13"), (6.5, "0-06.5"), (3723, "1-02-03"), (5.9996, "0-06")],
)
def test_format(seconds, text):
    assert format_timecode(seconds) == text


def test_format_and_parse_round_trip():
    for seconds in [0, 1.25, 59.5, 61, 599.75, 3600, 7322.5]:
        assert parse_timecode(format_timecode(seconds)) == seconds


def test_from_filename():
    assert timecode_from_filename("1-13.png") == 73.0
    assert timecode_from_filename("D:/Batch 7/images/0-06.5.jpg") == 6.5
    assert timecode_from_filename("thumbnail.png") is None
    assert timecode_from_filename("7.png") is None  # numbered image, not "7 seconds"
