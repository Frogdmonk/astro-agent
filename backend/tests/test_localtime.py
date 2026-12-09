from datetime import UTC, datetime

import pytest

from app.geo.localtime import check_local_time


def test_an_ordinary_time_has_one_offset():
    result = check_local_time(datetime(1967, 3, 8, 17, 40), "Asia/Kolkata")
    assert result.status == "ok"
    assert result.offsets == ("+05:30",)


def test_historical_offsets_are_used_not_todays():
    # Kathmandu was +05:30 before 1986 and +05:45 after.
    assert check_local_time(datetime(1980, 1, 1, 12, 0), "Asia/Kathmandu").offsets == ("+05:30",)
    assert check_local_time(datetime(1990, 1, 1, 12, 0), "Asia/Kathmandu").offsets == ("+05:45",)


def test_a_time_skipped_by_a_dst_change_is_a_gap():
    result = check_local_time(datetime(2021, 3, 14, 2, 30), "America/New_York")
    assert result.status == "gap"
    assert result.offsets == ()


def test_a_time_repeated_by_a_dst_change_lists_both_offsets_in_order():
    result = check_local_time(datetime(2021, 11, 7, 1, 30), "America/New_York")
    assert result.status == "repeated"
    assert result.offsets == ("-04:00", "-05:00")  # first occurrence (fold 0), then the second (fold 1)


def test_half_hour_offsets_west_of_greenwich_are_signed():
    assert check_local_time(datetime(2020, 1, 15, 12, 0), "America/St_Johns").offsets == ("-03:30",)


def test_an_unknown_zone_is_rejected():
    with pytest.raises(ValueError, match="unknown IANA time zone"):
        check_local_time(datetime(2000, 1, 1), "Mars/Olympus_Mons")


def test_a_time_with_an_offset_is_rejected():
    with pytest.raises(ValueError, match="without an offset"):
        check_local_time(datetime(2000, 1, 1, tzinfo=UTC), "Asia/Kolkata")
