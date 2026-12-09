"""Hand-built ChartFacts for rule tests, so each case states exactly the placements it depends on."""

from app.astrology.adapter import SIGN_LORDS
from app.astrology.models import GRAHAS, SIGN_NAMES, ChartFacts, PlanetFact


def make_facts(
    asc: str,
    signs: dict[str, str],
    moon_nakshatra: str = "Aswini",
    dignity: dict[str, str] | None = None,
) -> ChartFacts:
    """Whole-sign chart: every graha must be given a sign; houses and lords follow from the ascendant."""
    missing = set(GRAHAS) - set(signs)
    if missing:
        raise ValueError(f"give a sign for {sorted(missing)}")
    a = SIGN_NAMES.index(asc)

    def house(sign: str) -> int:
        return (SIGN_NAMES.index(sign) - a) % 12 + 1

    planets = {
        p: PlanetFact(
            p,
            signs[p],
            house(signs[p]),
            "0°00'",
            moon_nakshatra if p == "Moon" else None,
            1 if p == "Moon" else None,
            None,
            None,
            (dignity or {}).get(p),
            None,
        )  # fmt: skip
        for p in GRAHAS
    }
    house_lords = {}
    for h in range(1, 13):
        lord = SIGN_LORDS[SIGN_NAMES[(a + h - 1) % 12]]
        house_lords[h] = (lord, planets[lord].house)
    return ChartFacts(asc, "0°00'", None, planets, house_lords, (), {}, {}, "test")
