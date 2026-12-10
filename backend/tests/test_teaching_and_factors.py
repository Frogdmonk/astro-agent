"""Teachings keep their rule id, source, conditions, exceptions and alignment; factors are graded honestly."""

from app.knowledge.factors import FactorQuery, find_for_factor

from .kbfixture import build, entry


def test_a_retrieved_rule_keeps_everything_needed_to_trace_and_qualify_it(tmp_path):
    kb = build(
        tmp_path,
        [entry("rule", "MARRIA-001", "Well-placed Venus", "strong", [7], ["Venus"], ["marriage"], ["Venus@7"])],
    )
    found = find_for_factor(kb, FactorQuery(placement="Venus@7", themes=("marriage",)))
    t = found.teachings[0]
    assert (t.id, t.kind, t.alignment, t.lesson, t.timestamp) == ("MARRIA-001", "rule", "strong", 7, "00:01:00")
    assert t.url == "https://www.youtube.com/watch?v=abc&t=60s"
    assert t.statement == "Statement of Well-placed Venus."
    assert t.conditions == ("Planet must not be afflicted.",)
    assert t.exceptions == ("Afflicted planet gives poor results.",)
    assert t.excerpt == "Original words about Well-placed Venus."
    assert t.interpretation == "Interpretation of Well-placed Venus."


def test_exact_placement_with_a_strongly_aligned_rule_is_strong(tmp_path):
    kb = build(tmp_path, [entry("rule", "R-1", "Saturn in 10", "strong", [10], ["Saturn"], ["career"], ["Saturn@10"])])
    assert find_for_factor(kb, FactorQuery(placement="Saturn@10", themes=("career",))).quality == "strong"


def test_a_worked_example_without_a_measured_alignment_is_moderate_not_strong(tmp_path):
    kb = build(
        tmp_path, [entry("case_study", "C-1", "Saturn example", None, [10], ["Saturn"], ["career"], ["Saturn@10"])]
    )
    assert find_for_factor(kb, FactorQuery(placement="Saturn@10")).quality == "moderate"


def test_a_weak_rule_alone_is_limited_and_flagged_so_it_cannot_carry_a_conclusion(tmp_path):
    kb = build(tmp_path, [entry("rule", "R-2", "Moon in 6", "weak", [6], ["Moon"], ["health"], ["Moon@6"])])
    found = find_for_factor(kb, FactorQuery(placement="Moon@6"))
    assert found.quality == "limited" and found.weak_only


def test_a_weak_rule_beside_a_strong_one_does_not_make_it_weak_only(tmp_path):
    kb = build(
        tmp_path,
        [
            entry("rule", "R-3", "a", "weak", [6], ["Moon"], [], ["Moon@6"]),
            entry("rule", "R-4", "b", "strong", [6], ["Moon"], [], ["Moon@6"]),
        ],
    )
    found = find_for_factor(kb, FactorQuery(placement="Moon@6"))
    assert found.quality == "strong" and not found.weak_only
    assert found.teachings[0].id == "R-4"  # strongest alignment first


def test_a_house_teaching_on_the_topic_is_moderate_when_no_exact_placement_is_taught(tmp_path):
    kb = build(tmp_path, [entry("rule", "R-5", "Seventh house and marriage", "strong", [7], [], ["marriage"])])
    assert find_for_factor(kb, FactorQuery(house=7, themes=("marriage",))).quality == "moderate"


def test_a_house_teaching_off_the_topic_is_limited(tmp_path):
    kb = build(tmp_path, [entry("rule", "R-6", "Seventh house", "strong", [7], [], ["health"])])
    assert find_for_factor(kb, FactorQuery(house=7, themes=("marriage",))).quality == "limited"


def test_nothing_taught_is_unsupported_and_returns_no_teachings(tmp_path):
    kb = build(tmp_path, [entry("rule", "R-7", "Mars in 2", "strong", [2], ["Mars"], [], ["Mars@2"])])
    found = find_for_factor(kb, FactorQuery(placement="Saturn@10", themes=("career",)))
    assert found.quality == "unsupported" and found.teachings == ()


def test_yoga_match_is_exact(tmp_path):
    kb = build(tmp_path, [entry("rule", "R-8", "Gaja Kesari", "strong", [], [], [], [], ["Gaja Kesari Yoga"])])
    assert find_for_factor(kb, FactorQuery(yoga="Gaja-Kesari")).quality == "strong"


def test_a_teaching_about_another_planet_in_the_same_house_is_not_evidence_for_this_planet(tmp_path):
    kb = build(tmp_path, [entry("rule", "R-9", "Mars in 7", "strong", [7], ["Mars"], ["marriage"], ["Mars@7"])])
    found = find_for_factor(kb, FactorQuery(placement="Venus@7", house=7, planet="Venus", themes=("marriage",)))
    assert found.quality == "unsupported"


def test_a_planet_taught_only_in_general_is_not_evidence_for_a_placement(tmp_path):
    kb = build(tmp_path, [entry("rule", "R-10", "Debilitation", "strong", [], ["Saturn"], ["dignity"])])
    assert find_for_factor(kb, FactorQuery(placement="Saturn@12", planet="Saturn")).quality == "unsupported"


def test_the_basis_says_how_directly_the_best_teaching_matches(tmp_path):
    kb = build(tmp_path, [entry("rule", "R-11", "Seventh house", "strong", [7], [], ["marriage"])])
    assert find_for_factor(kb, FactorQuery(placement="L7@2", house=7, themes=("marriage",))).basis == "topical"


def test_an_exact_placement_teaching_outranks_a_topical_one_of_the_same_grade(tmp_path):
    kb = build(tmp_path, [
        entry("rule", "R-20", "Saturn in 7 exact", "partial", [7], ["Saturn"], ["marriage"], ["Saturn@7"]),
        entry("rule", "R-21", "Saturn and marriage", "strong", [], ["Saturn"], ["marriage"]),
    ])  # fmt: skip
    found = find_for_factor(kb, FactorQuery("Saturn@7", 7, "Saturn", themes=("marriage",)))
    assert found.quality == "moderate" and found.basis == "exact"
    assert found.teachings[0].id == "R-20"
