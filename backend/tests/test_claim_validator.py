"""Claims about the chart in an answer are compared with the calculated values. Only contradictions are flagged."""

import pytest

from app.astrology.models import YogaFact
from app.reasoning.context import build_context  # noqa: F401  (chart under test is built by make_facts)
from app.reasoning.validator import DashaRecord, check_claims

from .factories import make_facts

# Aries ascendant: Saturn in Libra (house 7) rules 10 and 11; Venus in Pisces (12); Moon in Taurus (2).
SIGNS = {"Sun": "Leo", "Moon": "Taurus", "Mars": "Capricorn", "Mercury": "Leo", "Jupiter": "Cancer",
         "Venus": "Pisces", "Saturn": "Libra", "Rahu": "Gemini", "Ketu": "Sagittarius"}  # fmt: skip
FACTS = make_facts("Aries", SIGNS, dignity={"Saturn": "exalted", "Mars": "exalted", "Venus": "exalted"})
FACTS = FACTS.__class__(**{**FACTS.__dict__, "yogas_met": (YogaFact("Budha-Aaditya", "solar", ("Sun", "Mercury"), 1),)})
DASHA = DashaRecord(
    running={"mahadasha": "Saturn", "antardasha": "Mercury"},
    years={("mahadasha", "Saturn"): frozenset({2020, 2039}), ("antardasha", "Mercury"): frozenset({2023, 2026})},
)  # fmt: skip


def kinds(text, dasha=DASHA):
    return [i.kind for i in check_claims(text, FACTS, dasha)]


@pytest.mark.parametrize("text", [
    "Saturn is in the 7th house.",
    "Saturn, the lord of the 10th house, sits in the 7th house.",
    "Saturn rules the 10th and 11th houses.",
    "Venus is exalted in Pisces.",
    "Saturn is placed in the seventh house, in Libra.",
])  # fmt: skip
def test_statements_that_agree_with_the_calculations_raise_nothing(text):
    assert kinds(text) == []


def test_a_wrong_house_is_flagged_with_the_calculated_value():
    (issue,) = check_claims("Saturn is placed in the 10th house.", FACTS, DASHA)
    assert issue.kind == "placement" and "house 7" in issue.expected


def test_a_wrong_house_in_words_is_flagged_too():
    assert kinds("Mars sits in the third house.") == ["placement"]


def test_a_wrong_sign_is_flagged():
    assert kinds("Venus is in Aries.") == ["sign"]


def test_a_wrong_lordship_is_flagged_even_inside_a_longer_sentence():
    assert kinds("Saturn, lord of the 3rd house, sits in the 7th house.") == ["lordship"]
    assert kinds("Saturn rules the 3rd and 10th houses.") == ["lordship"]


def test_the_running_dasha_is_checked_when_the_sentence_says_it_is_current():
    assert kinds("You are currently in the Venus Mahadasha.") == ["running_dasha"]
    assert kinds("You are currently in the Saturn Mahadasha and the Mercury Antardasha.") == []


def test_a_dasha_that_is_not_described_as_current_is_not_checked_against_the_running_chain():
    assert kinds("The Venus Mahadasha follows later.") == []


def test_dasha_years_must_match_a_calculated_boundary():
    assert kinds("The Saturn Mahadasha runs from 2020 to 2039.") == []
    assert kinds("The Saturn Mahadasha runs from 2020 to 2041.") == ["dasha_dates"]


def test_a_yoga_claimed_for_the_chart_must_have_been_detected():
    assert kinds("Your chart has Gaja Kesari Yoga.") == ["yoga"]
    assert kinds("Your chart has Budha-Aaditya Yoga.") == []


def test_a_negated_yoga_is_not_a_claim():
    assert kinds("Your chart does not have Gaja Kesari Yoga.") == []


def test_statements_about_the_lectures_are_not_claims_about_the_chart():
    assert kinds("The lecture says Saturn in the 3rd house gives courage.") == []
    assert kinds("Traditionally, Venus in Aries is considered fiery.") == []


def test_without_a_chart_nothing_is_checked():
    assert check_claims("Saturn is in the 3rd house.", None, None) == []


def test_each_issue_quotes_the_sentence_it_came_from():
    (issue,) = check_claims("Intro. Saturn is in the 3rd house. Outro.", FACTS, DASHA)
    assert issue.sentence == "Saturn is in the 3rd house."


@pytest.mark.parametrize("text", [
    "Mars is in the 6th house from the Moon.",  # counted from the Moon, not the ascendant
    "In the Navamsa, Saturn is in the 2nd house.",  # a divisional chart has its own houses
    "Venus, the lord of the 2nd and 7th houses, is in the 12th house.",
    "Jupiter in the 4th house aspects Saturn.",
    "| Saturn | Libra | 7 |",
])  # fmt: skip
def test_realistic_statements_that_are_not_contradictions_are_left_alone(text):
    assert kinds(text) == []


def test_a_claim_with_a_citation_in_the_same_sentence_is_still_checked():
    assert kinds("Saturn is in the 3rd house (Lesson 70, 00:04:16).") == ["placement"]


# Regressions from a live answer: transit positions were flagged as natal errors, while a wrong lordship written
# without the word "house" and an invented dignity were not caught.
@pytest.mark.parametrize("text", [
    "Saturn is currently transiting Pisces.",
    "Jupiter in Leo (transit) aspects the 6th.",
    "Gochar Saturn is in the 12th house from the ascendant.",
])  # fmt: skip
def test_transit_positions_are_not_natal_claims(text):
    assert kinds(text) == []


def test_a_lordship_written_without_the_word_house_is_still_checked():
    assert kinds("Mars is also the ruler of the 6th.") == ["lordship"]
    assert kinds("Saturn is lord of the 10th.") == []


def test_an_invented_dignity_is_flagged_and_a_real_one_is_not():
    assert kinds("Jupiter is debilitated in Cancer.") == ["dignity"]  # Jupiter in Cancer has no dignity here
    assert kinds("Mars, lord of the 1st, is in his own sign.") == ["dignity"]  # exalted, not own
    assert kinds("Moon is in its own sign.") == ["dignity"]  # Moon in Taurus has no dignity here
    assert kinds("Saturn is exalted in Libra.") == []
    assert kinds("Moon is not exalted.") == []
    assert kinds("In the Navamsa Moon is exalted.") == []


def test_a_lordship_is_attributed_to_the_planet_next_to_it_not_one_in_an_earlier_table_cell():
    assert kinds("| Sun | Venus (lord of 2, 7) | Pisces |") == []
    assert kinds("Sun and Venus: Venus rules the 2nd and 7th houses.") == []
    assert "lordship" in kinds("| Sun | Venus (lord of 2, 9) | Pisces |")  # a genuinely wrong claim is still caught


@pytest.mark.parametrize("text", [
    "Her Mars is in the 3rd house.",
    "Partner's Moon is in Scorpio.",
    "Saturn is currently in Aries.",
    "Saturn will be in Aries next year.",
    "Saturn aspects Mars in Capricorn.",
    "Mars aspects exalted Jupiter.",
    "Mars conjunct debilitated Saturn.",
    "You were in the Venus mahadasha until 2026 and are currently in the Saturn mahadasha.",
    "Jupiter rules the 3rd house from the Moon.",
])  # fmt: skip
def test_statements_about_another_chart_the_sky_now_or_another_planet_are_not_flagged(text):
    assert kinds(text) == []


def test_a_yoga_family_name_is_not_flagged_when_the_toolkit_detected_a_variant_of_it():
    facts = FACTS.__class__(**{**FACTS.__dict__, "yogas_met": (YogaFact("raaja_sambandha_01", "x", ("Sun",), 1),)})
    assert check_claims("Your chart has Raja Yoga.", facts, DASHA) == []
    assert [i.kind for i in check_claims("Your chart has Gaja Kesari Yoga.", facts, DASHA)] == ["yoga"]


def test_a_forecast_window_inside_a_dasha_is_not_read_as_the_dasha_boundaries():
    assert kinds("In your current Saturn mahadasha, during 2026-2028 you may see growth.") == []
    assert "dasha_dates" in kinds("Your current Saturn mahadasha runs 2020 to 2031.")
