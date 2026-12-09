from app.astrology.models import BirthDetails

BASE = {"local_datetime": "1967-03-08T17:40:00", "timezone": "Asia/Kolkata", "latitude": 26.3, "longitude": 73.0667}


def test_place_name_loses_control_and_format_characters():
    # NUL, ESC, a right-to-left override and a zero-width space come from untrusted map data and are dropped.
    raw = "Jod\x00h\x1bpur\u202e,\u200b  Rajasthan"
    assert BirthDetails(**BASE, place_name=raw).place_name == "Jodhpur, Rajasthan"


def test_place_name_keeps_ordinary_unicode():
    assert BirthDetails(**BASE, place_name="São Paulo · साओ पाउलो").place_name == "São Paulo · साओ पाउलो"


def test_a_place_name_that_is_only_blank_becomes_none():
    assert BirthDetails(**BASE, place_name=" \u200b\t ").place_name is None
