"""Both timestamp shapes the feeds carry parse to one ISO form with its zone; the day is the one in its own offset."""
import pytest

from panoptic_board.domain.shared.timestamp import InvalidTimestamp, local_day, normalize, parse


def test_the_two_measured_formats_normalize_to_the_same_shape():
    with_micros = normalize("2026-12-12T05:22:23.868000-05:00")
    without = normalize("2026-07-15T11:01:00-05:00")
    assert with_micros == "2026-12-12T05:22:23.868000-05:00"
    assert without == "2026-07-15T11:01:00.000000-05:00"


def test_the_day_is_taken_in_the_timestamps_own_offset():
    assert local_day("2026-12-12T23:59:59.000000-05:00") == "2026-12-12"   # 04:59 UTC the next day
    assert local_day("2026-12-12T00:00:01+09:00") == "2026-12-12"          # 15:00 UTC the day before


def test_parse_returns_an_aware_datetime():
    assert parse("2026-07-15T11:01:00-05:00").utcoffset().total_seconds() == -5 * 3600


def test_a_timestamp_without_a_zone_is_refused():
    with pytest.raises(InvalidTimestamp):
        parse("2026-07-15T11:01:00")


@pytest.mark.parametrize("bad", ["", "yesterday", "2026-13-40T00:00:00-05:00", None])
def test_garbage_is_refused(bad):
    with pytest.raises(InvalidTimestamp):
        parse(bad)
