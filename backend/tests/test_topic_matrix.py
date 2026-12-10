"""The topic evidence matrix: houses, lords, links, cues, divisional confirmation and knowledge grades."""

from app.reasoning.context import build_context
from app.reasoning.matrix import build_matrix
from app.reasoning.topics import TOPICS

from .factories import make_facts
from .kbfixture import build, entry

SIGNS = {"Sun": "Leo", "Moon": "Taurus", "Mars": "Capricorn", "Mercury": "Leo", "Jupiter": "Cancer",
         "Venus": "Pisces", "Saturn": "Libra", "Rahu": "Gemini", "Ketu": "Sagittarius"}  # fmt: skip
DIGNITY = {"Saturn": "exalted", "Venus": "exalted", "Jupiter": "exalted", "Mars": "exalted"}
D10 = {"varga": "D10", "signs": {"Asc": "Aries", "Saturn": "Taurus", "Mars": "Scorpio", "Sun": "Capricorn",
                                 "Venus": "Aries", "Jupiter": "Cancer"},
       "houses_from_asc": {"Saturn": 2, "Mars": 8, "Sun": 10, "Venus": 1, "Jupiter": 4}}  # fmt: skip


def matrix(tmp_path, kb_entries=(), facts=None, divisional=None, topic="career"):
    facts = facts or make_facts("Aries", SIGNS, dignity=DIGNITY)
    kb = build(tmp_path, list(kb_entries) or [entry("rule", "R-0", "unrelated", "strong", [3], ["Rahu"], ["family"])])
    return build_matrix(build_context(facts), TOPICS[topic], kb, divisional)


def test_one_row_per_topic_house_in_the_topics_order(tmp_path):
    assert [h["house"] for h in matrix(tmp_path)["houses"]] == [h for h, _ in TOPICS["career"].houses]


def test_a_house_row_states_its_lord_where_it_sits_and_who_is_in_or_aspects_the_house(tmp_path):
    tenth = next(h for h in matrix(tmp_path)["houses"] if h["house"] == 10)
    assert (tenth["sign"], tenth["lord"]["planet"], tenth["lord"]["house"]) == ("Capricorn", "Saturn", 7)
    assert tenth["occupants"] == ["Mars"] and tenth["aspected_by"] == ["Jupiter"]
    assert tenth["lord"]["dignity"] == "exalted"


def test_links_connect_the_topic_houses_through_their_lords(tmp_path):
    texts = [link["text"] for link in matrix(tmp_path)["links"]]
    assert any("Saturn rules both house 10 and house 11" in t for t in texts)
    assert any("lord of house 1 (Mars) is in house 10" in t for t in texts)


def test_supporting_and_weakening_cues_are_labelled_as_convention_and_name_the_planet(tmp_path):
    facts = make_facts("Aries", SIGNS, dignity=DIGNITY | {"Venus": "debilitated"})
    m = matrix(tmp_path, facts=facts)
    assert any(c["planet"] == "Saturn" and "exalted" in c["text"] for c in m["supporting"])
    assert any(c["planet"] == "Venus" and "debilitated" in c["text"] for c in m["weakening"])
    assert all(c["basis"] == "convention" for c in m["supporting"] + m["weakening"])


def test_a_planet_with_both_supporting_and_weakening_cues_is_reported_as_a_contradiction(tmp_path):
    facts = make_facts("Aries", SIGNS, dignity=DIGNITY | {"Saturn": "debilitated"}, shadbala_ratio={"Saturn": 1.5})
    m = matrix(tmp_path, facts=facts)
    assert "Saturn" in m["contradictions"]
    assert "Saturn's Shadbala meets its requirement" in [c["text"] for c in m["supporting"]]
    assert "Saturn is debilitated in Libra" in [c["text"] for c in m["weakening"]]
    assert "Mars" in m["contradictions"]  # exalted Mars, but its dispositor Saturn is debilitated


def test_divisional_confirmation_reads_the_calculated_varga(tmp_path):
    d = matrix(tmp_path, divisional=D10)["divisional"]
    assert d["varga"] == "D10" and d["primary_house"] == 10
    assert (d["house_sign"], d["house_lord"]) == ("Capricorn", "Saturn")
    assert d["lord_in_varga"] == {"sign": "Taurus", "house": 2, "dignity": None}
    assert d["occupants"] == ["Sun"]


def test_without_a_varga_the_matrix_says_it_is_missing_rather_than_guessing(tmp_path):
    m = matrix(tmp_path)
    assert m["divisional"] is None and any("D10" in x for x in m["missing"])


def test_knowledge_is_graded_per_factor_and_unsupported_factors_are_listed_as_gaps(tmp_path):
    rule = entry("rule", "R-1", "Saturn in 7", "strong", [7], ["Saturn"], ["career"], ["Saturn@7"])
    m = matrix(tmp_path, [rule])
    saturn = next(p for p in m["planets"] if p["planet"] == "Saturn")
    assert saturn["knowledge"]["quality"] == "strong"
    assert saturn["knowledge"]["teachings"][0]["id"] == "R-1"
    assert not any("Saturn in house 7" in gap for gap in m["knowledge_gaps"])
    assert any("Mars in house 10: the lectures do not teach this" in gap for gap in m["knowledge_gaps"])
    assert any("lord of house 10 in house 7: the lectures do not teach this" in gap for gap in m["knowledge_gaps"])


def test_every_teaching_carries_what_is_needed_to_cite_and_qualify_it(tmp_path):
    rule = entry("rule", "R-1", "Saturn in 7", "strong", [7], ["Saturn"], ["career"], ["Saturn@7"])
    t = next(p for p in matrix(tmp_path, [rule])["planets"] if p["planet"] == "Saturn")["knowledge"]["teachings"][0]
    assert t["lesson_seq"] == 7 and t["at"] == "00:01:00" and t["alignment"] == "strong"
    assert t["conditions"] and t["exceptions"] and t["says"]


def test_a_birth_time_that_is_not_exact_is_called_out_for_the_time_sensitive_factors(tmp_path):
    kb = build(tmp_path, [entry("rule", "R-0", "x", "strong", [3], ["Rahu"], ["family"])])
    m = build_matrix(
        build_context(make_facts("Aries", SIGNS)), TOPICS["career"], kb, None, time_precision="approximate"
    )
    assert any("ascendant" in n.lower() for n in m["time_sensitivity"])
