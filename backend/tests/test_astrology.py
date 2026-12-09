from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.astrology.adapter import CalculationError, ToolkitAdapter
from app.astrology.models import BirthDetails

# Toolkit README, "Cast a chart for the book's Example 118": 8 March 1967, 5:40 pm IST, 26N18', 73E04'
EXAMPLE_118 = BirthDetails(
    local_datetime=datetime(1967, 3, 8, 17, 40), timezone="Asia/Kolkata", latitude=26.3, longitude=73.0667
)


@pytest.fixture(scope="module")
def facts():
    return ToolkitAdapter().facts(EXAMPLE_118)


def test_golden_ascendant_and_moon_match_published_toolkit_output(facts):
    assert (facts.ascendant_sign, facts.ascendant_degree) == ("Leo", "10°47'")
    moon = facts.planets["Moon"]
    assert (moon.sign, moon.degree, moon.nakshatra, moon.pada) == ("Capricorn", "24°10'", "Dhanishtha", 1)


def test_golden_retrograde_and_signs(facts):
    assert facts.planets["Mercury"].retrograde is True
    assert facts.planets["Jupiter"].retrograde is True
    assert facts.planets["Jupiter"].sign == "Cancer"
    assert facts.planets["Saturn"].sign == "Pisces"


def test_whole_sign_houses_and_lordship(facts):
    assert facts.planets["Jupiter"].house == 12  # Cancer is 12th from Leo
    assert facts.house_lords[1] == ("Sun", facts.planets["Sun"].house)  # Leo is ruled by the Sun
    assert "L1@7" in facts.kb_keys() and "Jupiter@12" in facts.kb_keys()


def test_facts_are_deterministic_and_traceable(facts):
    again = ToolkitAdapter().facts(EXAMPLE_118)
    assert again == facts
    assert len(facts.input_sha256) == 64 and facts.settings["ayanamsa"] == "lahiri"


def test_unsupported_varga_is_refused_not_fabricated():
    with pytest.raises(CalculationError):
        ToolkitAdapter().divisional_chart(EXAMPLE_118, 13)


def test_dasha_running_chain_contains_reference_date():
    as_of = datetime(2000, 3, 8, tzinfo=ZoneInfo("Asia/Kolkata"))
    result = ToolkitAdapter().vimshottari(EXAMPLE_118, 1, "365.2425", as_of)
    assert len(result["running"]) == 2  # mahadasha + antardasha
    for period in result["running"]:
        assert datetime.fromisoformat(period["start"]) <= as_of < datetime.fromisoformat(period["end"])


def test_transits_require_explicit_offset():
    with pytest.raises(CalculationError):
        ToolkitAdapter().transits(EXAMPLE_118, datetime(2026, 1, 1))


def test_nonexistent_local_time_is_rejected():
    with pytest.raises(ValidationError, match="does not exist"):
        BirthDetails(local_datetime=datetime(2021, 3, 14, 2, 30), timezone="America/New_York",
                     latitude=40.7, longitude=-74.0)  # fmt: skip


def test_ambiguous_local_time_needs_fold():
    kwargs = dict(local_datetime=datetime(2021, 11, 7, 1, 30), timezone="America/New_York",
                  latitude=40.7, longitude=-74.0)  # fmt: skip
    with pytest.raises(ValidationError, match="occurs twice"):
        BirthDetails(**kwargs)
    early, late = BirthDetails(**kwargs, fold=0), BirthDetails(**kwargs, fold=1)
    assert early.toolkit_spec()["datetime"].endswith("-04:00")
    assert late.toolkit_spec()["datetime"].endswith("-05:00")


def test_unknown_zone_and_offset_in_datetime_rejected():
    with pytest.raises(ValidationError):
        BirthDetails(local_datetime=datetime(2000, 1, 1), timezone="Mars/Olympus", latitude=0, longitude=0)
    with pytest.raises(ValidationError):
        BirthDetails(local_datetime=datetime(2000, 1, 1, tzinfo=ZoneInfo("UTC")), timezone="UTC",
                     latitude=0, longitude=0)  # fmt: skip
