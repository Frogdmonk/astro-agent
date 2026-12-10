"""Temporal reasoning: which dasha lords link to the topic's houses, in which windows, and which transits touch them."""

from datetime import UTC, datetime

from app.reasoning.context import build_context
from app.reasoning.timing import activation, topic_links, transit_triggers, windows
from app.reasoning.topics import TOPICS

from .factories import make_facts

SIGNS = {"Sun": "Leo", "Moon": "Taurus", "Mars": "Capricorn", "Mercury": "Leo", "Jupiter": "Cancer",
         "Venus": "Pisces", "Saturn": "Libra", "Rahu": "Gemini", "Ketu": "Sagittarius"}  # fmt: skip
CTX = build_context(make_facts("Aries", SIGNS))
CAREER = TOPICS["career"]  # houses 10, 6, 2, 11, 1


def period(lord, start, end, age, children=()):
    p = {"lord": lord, "start": f"{start}T00:00:00+00:00", "end": f"{end}T00:00:00+00:00",
         "age_at_start": age, "age_at_end": age + 1.0}  # fmt: skip
    return p | ({"children": list(children)} if children else {})


SATURN_MD = period(
    "Saturn",
    "2020-01-01",
    "2039-01-01",
    30.0,
    [
        period("Saturn", "2020-01-01", "2023-01-01", 30.0),
        period("Mercury", "2023-01-01", "2026-01-01", 33.0),
        period("Rahu", "2026-01-01", "2029-01-01", 36.0),
        period("Moon", "2029-01-01", "2031-01-01", 39.0),
    ],
)
DASHA = {"periods": [SATURN_MD], "age_now": 34.5,
         "running": [{"lord": "Saturn", "start": SATURN_MD["start"], "end": SATURN_MD["end"], "age_at_start": 30.0,
                      "age_at_end": 49.0},
                     {"lord": "Mercury", "start": "2023-01-01T00:00:00+00:00", "end": "2026-01-01T00:00:00+00:00",
                      "age_at_start": 33.0, "age_at_end": 36.0}]}  # fmt: skip


def test_a_planets_links_to_the_topic_are_the_houses_it_rules_occupies_and_aspects():
    links = topic_links(CTX, CAREER, "Mercury")  # rules 3 and 6, in house 5, aspects house 11 from Leo
    assert links["rules"] == [6] and links["aspects"] == [11] and links["occupies"] is None
    assert topic_links(CTX, CAREER, "Moon")["occupies"] == 2


def test_the_links_name_the_significators_of_the_topic():
    assert topic_links(CTX, CAREER, "Jupiter")["significator"] is True
    assert topic_links(CTX, CAREER, "Rahu")["significator"] is False


def test_activation_describes_each_running_lord_by_level_with_its_links_and_natal_state():
    rows = activation(CTX, CAREER, DASHA)
    assert [(r["level"], r["lord"]) for r in rows] == [("mahadasha", "Saturn"), ("antardasha", "Mercury")]
    assert rows[0]["links"]["rules"] == [10, 11] and rows[0]["natal"]["house"] == 7
    assert rows[0]["direct_link"] is True and rows[0]["age_at_start"] == 30.0


def test_a_running_lord_with_no_connection_to_the_topic_says_so():
    dasha = DASHA | {
        "running": [
            {
                "lord": "Rahu",
                "start": "2026-01-01T00:00:00+00:00",
                "end": "2029-01-01T00:00:00+00:00",
                "age_at_start": 36.0,
                "age_at_end": 39.0,
            }
        ]
    }
    assert activation(CTX, CAREER, dasha)[0]["direct_link"] is False


def test_windows_list_the_antardashas_that_overlap_the_range_with_ages_and_links():
    start, end = datetime(2025, 6, 1, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC)
    got = windows(CTX, CAREER, DASHA, start, end)
    assert [(w["mahadasha"], w["antardasha"]) for w in got] == [("Saturn", "Mercury"), ("Saturn", "Rahu")]
    assert got[0]["age_at_start"] == 33.0 and got[0]["antardasha_links"]["rules"] == [6]
    assert got[1]["antardasha_direct_link"] is False


def test_a_long_range_is_summarised_by_mahadasha_not_antardasha():
    got = windows(CTX, CAREER, DASHA, datetime(2010, 1, 1, tzinfo=UTC), datetime(2035, 1, 1, tzinfo=UTC))
    assert [(w["mahadasha"], w.get("antardasha")) for w in got] == [("Saturn", None)]


def test_transit_triggers_report_only_slow_planets_touching_the_topic_houses():
    transits = {"at": "2026-12-09T00:00:00+05:30", "planets": {
        "Saturn": {"sign": "Pisces", "house_from_natal_asc": 12, "aspects_natal_houses": [2, 6, 9]},
        "Jupiter": {"sign": "Gemini", "house_from_natal_asc": 3, "aspects_natal_houses": [7, 9, 11]},
        "Rahu": {"sign": "Aquarius", "house_from_natal_asc": 11, "aspects_natal_houses": [5]},
        "Mars": {"sign": "Aries", "house_from_natal_asc": 10, "aspects_natal_houses": [1]},
    }}  # fmt: skip
    got = {t["planet"]: t for t in transit_triggers(CAREER, transits)}
    assert set(got) == {"Saturn", "Jupiter", "Rahu"}  # Mars is fast; it is not a trigger on its own
    assert got["Saturn"]["aspects_topic_houses"] == [2, 6] and "in_topic_house" not in got["Saturn"]
    assert got["Rahu"]["in_topic_house"] == 11 and got["Jupiter"]["aspects_topic_houses"] == [11]
