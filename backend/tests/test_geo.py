"""Time zone lookup from coordinates: right zones, an honest None, no network, safe under concurrent use."""

import socket
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import pytest

from app.geo.timezone import TimezoneLookup

PLACES = [
    ("Jodhpur, India (the book example)", 26.3, 73.0667, "Asia/Kolkata"),
    ("Kathmandu, Nepal: UTC+5:45, not India's +5:30", 27.7172, 85.324, "Asia/Kathmandu"),
    ("London", 51.5074, -0.1278, "Europe/London"),
    ("New York", 40.7128, -74.006, "America/New_York"),
    ("Suva, Fiji, close to the date line", -18.1416, 178.4419, "Pacific/Fiji"),
    ("Anchorage, Alaska", 61.2181, -149.9003, "America/Anchorage"),
]


@pytest.fixture(scope="module")
def lookup() -> TimezoneLookup:
    return TimezoneLookup()


@pytest.mark.parametrize(("place", "latitude", "longitude", "zone"), PLACES)
def test_zone_of_a_point_on_land(lookup, place, latitude, longitude, zone):
    assert lookup.zone_at(latitude, longitude) == zone, place


def test_open_water_has_no_zone(lookup):
    assert lookup.zone_at(0.0, -30.0) is None  # mid-Atlantic


def test_every_zone_offered_is_one_the_chart_validator_accepts(lookup):
    for _, latitude, longitude, _ in PLACES:
        ZoneInfo(lookup.zone_at(latitude, longitude))  # raises if the zone cannot be used for a chart


def test_a_zone_unknown_to_the_installed_tz_database_is_not_offered():
    class FinderWithNewerData:
        def timezone_at_land(self, *, lng, lat):
            return "Mars/Olympus_Mons"

    assert TimezoneLookup(finder=FinderWithNewerData()).zone_at(10.0, 10.0) is None


def test_the_lookup_never_uses_the_network(lookup, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the time zone lookup must not use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    assert lookup.zone_at(26.3, 73.0667) == "Asia/Kolkata"


def test_concurrent_first_lookups_agree():
    cold = TimezoneLookup()  # the first calls race to fill the finder's lazy caches
    requests = PLACES * 8
    with ThreadPoolExecutor(max_workers=8) as pool:
        zones = list(pool.map(lambda place: cold.zone_at(place[1], place[2]), requests))
    assert zones == [place[3] for place in requests]
