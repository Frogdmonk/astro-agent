"""ChartContext: the chart read as relationships (lordship, aspects, dispositors, strength) rather than placements."""

from app.reasoning.context import build_context

from .factories import make_facts

# Aries ascendant. Saturn exalted in Libra (7th) rules 10 and 11; Venus exalted in Pisces; Jupiter exalted in Cancer.
SIGNS = {"Sun": "Leo", "Moon": "Taurus", "Mars": "Capricorn", "Mercury": "Leo", "Jupiter": "Cancer",
         "Venus": "Pisces", "Saturn": "Libra", "Rahu": "Gemini", "Ketu": "Sagittarius"}  # fmt: skip
DIGNITY = {"Saturn": "exalted", "Venus": "exalted", "Jupiter": "exalted", "Mars": "exalted"}


def chart(**kw):
    return build_context(make_facts("Aries", SIGNS, dignity=DIGNITY, **kw))


def test_a_planet_knows_the_houses_it_rules_and_the_house_it_occupies():
    saturn = chart().planet("Saturn")
    assert saturn.rules == (10, 11)
    assert (saturn.house, saturn.sign, saturn.dignity) == (7, "Libra", "exalted")


def test_a_house_knows_its_lord_occupants_and_where_the_lord_sits():
    tenth = chart().house(10)
    assert (tenth.sign, tenth.lord, tenth.lord_house) == ("Capricorn", "Saturn", 7)
    assert tenth.occupants == ("Mars",)


def test_aspects_come_from_the_calculated_signs_and_are_reported_on_planets_and_houses():
    ctx = chart()
    assert ctx.planet("Jupiter").aspected_by == ("Mars", "Saturn")  # Mars 7th from Capricorn, Saturn 10th from Libra
    assert ctx.house(10).aspected_by == ("Jupiter",)  # Jupiter's 7th from Cancer is Capricorn
    assert ctx.planet("Saturn").aspects_houses == (9, 1, 4)  # 3rd, 7th, 10th from Libra


def test_conjunction_is_planets_sharing_a_sign():
    assert chart().planet("Sun").conjunct == ("Mercury",)
    assert chart().planet("Saturn").conjunct == ()


def test_dispositor_chain_follows_sign_lords_until_it_repeats():
    saturn = chart().planet("Saturn")
    assert [link.planet for link in saturn.dispositor_chain] == ["Venus", "Jupiter", "Moon", "Venus"]
    assert saturn.chain_end == "cycle"
    assert saturn.dispositor_chain[0].house == 12 and saturn.dispositor_chain[0].dignity == "exalted"


def test_a_planet_in_its_own_sign_ends_its_own_chain():
    facts = make_facts("Aries", SIGNS | {"Sun": "Leo"}, dignity={"Sun": "own"})
    sun = build_context(facts).planet("Sun")
    assert sun.dispositor_chain == () and sun.chain_end == "own_sign"


def test_two_planets_in_each_others_signs_are_a_mutual_exchange():
    facts = make_facts("Aries", SIGNS | {"Sun": "Aries", "Mars": "Leo"})
    ctx = build_context(facts)
    assert ctx.planet("Sun").exchange_with == "Mars" and ctx.planet("Mars").exchange_with == "Sun"
    assert ctx.planet("Sun").chain_end == "mutual_exchange"
    assert ctx.exchanges == (("Mars", "Sun"),)


def test_strength_says_whether_shadbala_meets_its_requirement_and_is_silent_for_the_nodes():
    ctx = chart(shadbala_ratio={"Saturn": 1.3, "Venus": 0.8})
    assert ctx.planet("Saturn").strength == "meets_requirement"
    assert ctx.planet("Venus").strength == "below_requirement"
    assert ctx.planet("Mars").strength is None and ctx.planet("Rahu").strength is None


def test_navamsa_dignity_and_vargottama_are_reported_from_the_calculated_d9():
    ctx = chart(
        navamsa={"Saturn": "Libra", "Venus": "Virgo"}
        | {p: "Aries" for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Rahu", "Ketu")}
    )
    saturn = ctx.planet("Saturn")
    assert saturn.d9_sign == "Libra" and saturn.vargottama
    assert not ctx.planet("Venus").vargottama


def test_unknown_planet_or_house_is_an_error_not_a_guess():
    ctx = chart()
    for bad in (lambda: ctx.planet("Pluto"), lambda: ctx.house(13)):
        try:
            bad()
        except KeyError:
            continue
        raise AssertionError("expected KeyError")
