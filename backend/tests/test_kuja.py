from app.astrology.adapter import ToolkitAdapter
from app.astrology.kuja import kuja_dosha

from .factories import make_facts
from .test_astrology import EXAMPLE_118

# Aries ascendant; nothing in houses 2, 4, 7, 8 or 12 unless a test puts it there.
BASE = {"Sun": "Virgo", "Moon": "Cancer", "Mars": "Gemini", "Mercury": "Virgo", "Jupiter": "Sagittarius",
        "Venus": "Leo", "Saturn": "Gemini", "Rahu": "Leo", "Ketu": "Aquarius"}  # fmt: skip


def units(facts):
    return {d.planet: d.units for d in kuja_dosha(facts).planets}


def test_no_planet_in_dosha_houses_gives_zero():
    result = kuja_dosha(make_facts("Aries", BASE))
    assert result.total_units == 0 and result.planets == ()


def test_mars_in_seventh_in_enemy_sign():
    # Mars in Libra (lord Venus): naturally neutral, temporal enemy (same sign) -> compound enemy, 90 x 1 x 1.
    facts = make_facts("Aries", BASE | {"Mars": "Libra", "Venus": "Libra"})
    assert units(facts) == {"Mars": 90.0}
    assert "enemy in Libra" in kuja_dosha(facts).planets[0].reason


def test_jupiter_in_ascendant_cancels_every_planet():
    facts = make_facts("Aries", BASE | {"Mars": "Libra", "Venus": "Libra", "Jupiter": "Aries"})
    result = kuja_dosha(facts)
    assert result.total_units == 0 and "cancelled" in result.planets[0].reason


def test_mars_conjunct_moon_cancels():
    facts = make_facts("Aries", BASE | {"Mars": "Libra", "Moon": "Libra"})
    assert kuja_dosha(facts).total_units == 0


def test_mars_house_sign_exemptions():
    # 8th from Taurus is Sagittarius: exempt (rule 2.5). Mars in Leo never causes dosha (rule 2.6).
    assert units(make_facts("Taurus", BASE | {"Mars": "Sagittarius", "Jupiter": "Cancer"}))["Mars"] == 0.0
    assert units(make_facts("Capricorn", BASE | {"Mars": "Leo", "Jupiter": "Pisces"}))["Mars"] == 0.0


def test_debilitated_sun_in_seventh_and_half_units_for_second_house():
    placements = BASE | {"Sun": "Libra", "Rahu": "Taurus", "Ketu": "Scorpio"}
    facts = make_facts("Aries", placements, dignity={"Sun": "debilitated"})
    got = units(facts)
    assert got["Sun"] == 50.0  # debilitated 100 x Sun 0.5 x house 7
    # Rahu (house 2) is judged through Venus; Venus in Leo, lord Sun: natural enemy + temporal friend -> neutral.
    assert got["Rahu"] == 80 * 0.75 * 0.5
    # Ketu (house 8) is judged through Mars; Mars in Gemini, lord Mercury: natural enemy + temporal friend.
    assert got["Ketu"] == 80 * 0.75 * 1.0
    assert kuja_dosha(facts).total_units == 140.0


def test_golden_chart_value_worked_by_hand():
    # Example 118 (Leo asc): Sun in 7 (Aquarius, neutral via Saturn) 80x0.5=40; Saturn in 8 (Pisces, enemy of
    # Jupiter by compound relation) 90x0.75=67.5. No cancellation applies.
    result = kuja_dosha(ToolkitAdapter().facts(EXAMPLE_118))
    assert {d.planet: d.units for d in result.planets if d.units} == {"Sun": 40.0, "Saturn": 67.5}
    assert result.total_units == 107.5
