"""The evaluation metrics themselves are tested, so a score means what it says."""

from app.reasoning.validator import DashaRecord, check_claims, checkable_claims
from evals.metrics import (
    chart_anchors,
    contradiction_handling,
    gap_compliance,
    personalization,
    score_answer,
    synthesis,
)

from .factories import make_facts

SIGNS = {"Sun": "Leo", "Moon": "Taurus", "Mars": "Capricorn", "Mercury": "Leo", "Jupiter": "Cancer",
         "Venus": "Pisces", "Saturn": "Libra", "Rahu": "Gemini", "Ketu": "Sagittarius"}  # fmt: skip
FACTS = make_facts("Aries", SIGNS, dignity={"Saturn": "exalted"})
DASHA = DashaRecord(running={"mahadasha": "Saturn"}, years={})
ANCHORS = chart_anchors(FACTS, 10, "Saturn")  # Aries rising; 10th lord Saturn in Libra, house 7

GENERIC = "Saturn in the tenth house indicates career growth through hard work. Delays may come, but success follows."
PERSONAL = (
    "With Aries rising, Saturn, lord of the 10th and 11th, sits exalted in Libra in the 7th house. "
    "Its Shadbala meets the requirement, Jupiter aspects the 10th, and you are in the Saturn Mahadasha. "
    "However, its dispositor Venus is far from the 10th, which tempers this."
)


def test_a_generic_answer_names_none_of_the_charts_own_anchors_and_a_personal_one_names_them():
    assert personalization(GENERIC, ANCHORS) < 0.4
    assert personalization(PERSONAL, ANCHORS) == 1.0


def test_synthesis_counts_the_factor_categories_an_answer_weighs():
    assert synthesis(GENERIC) == 0.0
    assert synthesis(PERSONAL) >= 5 / 7


def test_contradictions_must_be_named_with_a_contrast():
    assert contradiction_handling(PERSONAL, ["Saturn"]) == 1.0
    assert contradiction_handling("Saturn is strong.", ["Saturn"]) == 0.0
    assert contradiction_handling(PERSONAL, []) is None


def test_a_stated_gap_must_be_acknowledged_as_one():
    gaps = ["Mars in house 10: the lectures do not teach this"]
    assert gap_compliance("The lectures do not cover Mars in the 10th.", gaps) == 1.0
    assert gap_compliance("Mars in the 10th gives courage (Lesson 3).", gaps) == 0.0
    assert gap_compliance("anything", []) is None


def test_checkable_claims_counts_what_the_validator_can_verify():
    assert checkable_claims("Saturn is in the 7th house. Venus is in Pisces.") == 2
    assert checkable_claims("Saturn is a planet of discipline.") == 0


def score(answer, seen=frozenset()):
    return score_answer(answer, FACTS, DASHA, set(seen), ANCHORS, None, {"total_tokens": 100}, True)


def test_a_contradicted_statement_lowers_accuracy_and_raises_the_hallucination_rate():
    good, bad = score("Saturn is in the 7th house."), score("Saturn is in the 3rd house.")
    assert good.factual_accuracy == 1.0 and good.hallucination_rate == 0.0
    assert bad.factual_accuracy == 0.0 and bad.hallucination_rate == 1.0 and bad.mismatches == 1


def test_an_unretrieved_citation_is_a_hallucination_and_lowers_traceability():
    s = score("Saturn is in the 7th house (Lesson 70).", seen={12})
    assert s.traceability == 0.0 and s.hallucination_rate > 0


def test_a_time_question_needs_the_running_dasha_named_and_not_contradicted():
    assert score("You are in the Saturn Mahadasha.").temporal == 1.0
    assert score("You are currently in the Venus Mahadasha.").temporal == 0.0
    assert score("Nothing about timing.").temporal == 0.0


# Regression: the model once said Venus rules the 2nd and 9th for an Aquarius ascendant (it rules the 4th and 9th).
def test_regression_a_lordship_inverted_from_the_placement_is_caught():
    aquarius = make_facts("Aquarius", {**SIGNS, "Venus": "Libra"})
    issues = check_claims("Venus is the lord of the 2nd and 9th houses.", aquarius, None)
    assert [i.kind for i in issues] == ["lordship"]
