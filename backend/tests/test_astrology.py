from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.astrology.adapter import CalculationError, ToolkitAdapter
from app.astrology.models import SIGN_NAMES, BirthDetails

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


BORN_2004 = BirthDetails(
    local_datetime="2004-02-26T06:00:00", timezone="Asia/Kolkata", latitude=12.95, longitude=79.2,
)  # fmt: skip


def test_dasha_periods_carry_the_age_at_start_and_end_so_a_model_never_subtracts_dates():
    as_of = datetime(2026, 12, 9, tzinfo=ZoneInfo("Asia/Kolkata"))
    result = ToolkitAdapter().vimshottari(BORN_2004, 1, "365.2425", as_of)
    venus, sun, moon = result["periods"][:3]
    assert (venus["lord"], sun["lord"], moon["lord"]) == ("Venus", "Sun", "Moon")
    assert venus["age_at_start"] < 0 < venus["age_at_end"]  # already running at birth: the balance of Venus
    assert venus["age_at_end"] == pytest.approx(10.4, abs=0.1)
    assert (sun["age_at_start"], sun["age_at_end"]) == pytest.approx((10.4, 16.4), abs=0.1)
    assert moon["age_at_start"] == pytest.approx(16.4, abs=0.1)
    assert venus["children"][0]["age_at_start"] is not None  # sub-periods too


def test_chart_summary_states_which_houses_each_planet_rules_so_a_model_need_not_invert_the_table():
    summary = ToolkitAdapter().facts(BORN_2004).summary()
    assert summary["rules_houses"] == {
        "Saturn": [1, 12], "Jupiter": [2, 11], "Mars": [3, 10], "Venus": [4, 9],
        "Mercury": [5, 8], "Moon": [6], "Sun": [7],
    }  # fmt: skip


def test_running_dasha_chain_carries_ages_and_the_age_now():
    as_of = datetime(2026, 12, 9, tzinfo=ZoneInfo("Asia/Kolkata"))
    result = ToolkitAdapter().vimshottari(BORN_2004, 1, "365.2425", as_of)
    assert result["age_now"] == pytest.approx(22.8, abs=0.1)
    assert result["running"][0]["lord"] == "Moon"
    assert result["running"][0]["age_at_start"] == pytest.approx(16.4, abs=0.1)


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


def test_facts_carry_the_toolkits_calculated_aspects(facts):
    # Example 118: Saturn in Pisces aspects the 3rd, 7th and 10th signs; Jupiter in Cancer the 5th, 7th and 9th.
    assert facts.aspects_cast["Saturn"] == ("Taurus", "Virgo", "Sagittarius")
    assert facts.aspects_cast["Jupiter"] == ("Scorpio", "Capricorn", "Pisces")
    assert facts.aspects_cast["Rahu"] == (SIGN_NAMES[(SIGN_NAMES.index(facts.planets["Rahu"].sign) + 6) % 12],)


def test_facts_carry_planetary_relationships_and_shadbala_ratios(facts):
    assert set(facts.relationships["Sun"]) >= {"Moon", "Mars", "Saturn"}
    assert set(facts.relationships["Sun"].values()) <= {"own", "friend", "neutral", "enemy"}
    assert all(isinstance(facts.shadbala_ratio[p], float) for p in ("Sun", "Moon", "Mars", "Saturn"))
    assert "Rahu" not in facts.shadbala_ratio


def test_navamsa_dignity_uses_the_same_rule_the_toolkit_applies_to_the_rashi(facts):
    from app.astrology.adapter import sign_dignity

    assert all(sign_dignity(p, facts.planets[p].sign) == facts.planets[p].dignity for p in facts.planets)
    assert facts.navamsa_dignity["Jupiter"] == sign_dignity("Jupiter", facts.navamsa_signs["Jupiter"])
