from collections import Counter
from datetime import datetime

import pytest

from app.astrology.adapter import NAKSHATRA_NAMES, ToolkitAdapter
from app.astrology.matching import (
    MAX_POINTS,
    POINTS,
    YONI,
    compare_kuja,
    match,
    rasi_base,
)
from app.astrology.models import SIGN_NAMES, BirthDetails

from .factories import make_facts
from .test_astrology import EXAMPLE_118

# Neutral filler: no planet of either chart sits in a Kuja Dosha house from a Libra ascendant.
FILLER = {"Sun": "Sagittarius", "Mars": "Sagittarius", "Mercury": "Sagittarius", "Jupiter": "Leo",
          "Venus": "Sagittarius", "Saturn": "Leo", "Rahu": "Leo", "Ketu": "Aquarius"}  # fmt: skip


def person(moon_sign: str, nakshatra: str, asc: str = "Libra"):
    return make_facts(asc, FILLER | {"Moon": moon_sign}, moon_nakshatra=nakshatra)


def kuta(report, name):
    return next(k for k in report.kutas if k.name == name)


def literal_vedastro_rasi(groom: int, bride: int):
    """VedAstro RasiKuta's if-chain, transcribed literally (sign indices 0-11; counts are 1-based)."""
    ftm = (groom - bride) % 12 + 1
    mtf = (bride - groom) % 12 + 1
    nature = None
    for cond, value in [(ftm == 2 or mtf == 12, "bad"), (ftm == 12 or mtf == 2, "good"), (ftm == 3, "bad"),
                        (mtf == 3, "good"), (ftm == 4, "bad"), (mtf == 4, "good"), (ftm == 5, "bad"),
                        (mtf == 5, "good"), (mtf == 7 and ftm == 7, "good"), (ftm == 6, "bad"),
                        (mtf == 6, "good")]:  # fmt: skip
        if cond:
            nature = value
    return nature


def test_rasi_simplification_equals_vedastro_chain_for_all_144_pairs():
    for g in range(12):
        for b in range(12):
            assert rasi_base(g, b) == literal_vedastro_rasi(g, b), (SIGN_NAMES[g], SIGN_NAMES[b])


def test_yoni_table_is_complete_and_paired():
    assert len(YONI) == 27
    genders = Counter((animal, gender) for animal, gender in YONI)
    animals = Counter(animal for animal, _ in YONI)
    # 13 animals have one male and one female nakshatra; Mongoose has only Uttarashada (male).
    assert all(n == 2 for a, n in animals.items() if a != "Mongoose") and animals["Mongoose"] == 1
    assert all(genders[(a, "Male")] == 1 for a in animals)


def test_same_nadi_is_bad_unless_moon_sign_lords_agree():
    # Aswini and Moola are both Vata. Aries (Mars) and Sagittarius (Jupiter): natural friends -> exception.
    friendly = match(person("Aries", "Aswini"), person("Sagittarius", "Moola"))
    assert kuta(friendly, "Nadi").nature == "neutral"
    # Aswini (Vata) and Jyeshtha (Vata) in Scorpio: same lord Mars -> exception as well.
    same_lord = match(person("Aries", "Aswini"), person("Scorpio", "Jyeshtha"))
    assert kuta(same_lord, "Nadi").nature == "neutral"
    # Ardra (Gemini, Mercury) and Hasta (Virgo, Mercury) same lord; use Ardra vs Satabhisha (Aquarius, Saturn):
    # Mercury->Saturn neutral -> no exception.
    plain = match(person("Gemini", "Aardra"), person("Aquarius", "Satabhishak"))
    assert kuta(plain, "Nadi").nature == "bad"


def test_rajju_exception_neutralises_when_four_kutas_agree():
    # Groom Revati (Pisces), bride Aswini (Aries): both Pada rajju. Rasi: Pisces is 12th from Aries -> good.
    # Lords Jupiter/Mars mutual friends -> Graha Maitram good. Count Aswini->Revati = 27: Dina 27%9=0 good,
    # Mahendra needs 25 -> bad, so the exception must NOT apply.
    report = match(person("Pisces", "Revati"), person("Aries", "Aswini"))
    assert [kuta(report, n).nature for n in ("Rasi", "Graha Maitram", "Dina", "Mahendra")] == ["good"] * 3 + ["bad"]
    assert kuta(report, "Rajju").nature == "bad"


def test_vedha_pair_is_bad_in_either_direction():
    a = match(person("Aries", "Aswini"), person("Scorpio", "Jyeshtha"))
    b = match(person("Scorpio", "Jyeshtha"), person("Aries", "Aswini"))
    assert kuta(a, "Vedha").nature == kuta(b, "Vedha").nature == "bad"


def test_graha_maitram_same_lord_is_good_deviation_1():
    report = match(person("Aries", "Bharani"), person("Scorpio", "Anooraadha"))  # both Moon signs ruled by Mars
    assert kuta(report, "Graha Maitram").nature == "good"


def test_dina_counts_nakshatras_deviation_3():
    bride = person("Aries", "Aswini")
    # Groom Mrigasira (Taurus part): nakshatra count 5 -> remainder 5 -> bad. Counting signs (Taurus from
    # Aries = 2) would have said good, which is the VedAstro code's bug.
    assert kuta(match(person("Taurus", "Mrigasira"), bride), "Dina").nature == "bad"
    # Groom Rohini: nakshatra count 4 -> good.
    assert kuta(match(person("Taurus", "Rohini"), bride), "Dina").nature == "good"


def test_points_are_all_or_nothing_and_sum_to_report_total():
    report = match(person("Aries", "Aswini"), person("Libra", "Swaati"))
    scored = [k for k in report.kutas if k.max_points]
    assert {k.name for k in scored} == set(POINTS) and MAX_POINTS == 36
    assert all(k.points in (0, k.max_points) for k in scored)
    assert all((k.points == k.max_points) == (k.nature == "good") for k in scored)
    assert report.points == sum(k.points for k in scored)
    assert report.percent_rounded_5 == round(report.points / 36 * 100 / 5) * 5


@pytest.mark.parametrize(
    ("groom", "bride", "nature"),
    [(40.0, 42.0, "good"), (0.0, 30.0, "bad"), (110.0, 100.0, "good"), (140.0, 100.0, "bad")],
)
def test_kuja_comparison(groom, bride, nature):
    assert compare_kuja(groom, bride).nature == nature


def test_no_result_text_predicts_death_or_misfortune():
    banned = ("death", "die", "poverty", "loss of children", "misery", "widow")
    for g in range(27):
        sign = SIGN_NAMES[g * 4 // 9]
        report = match(person(sign, NAKSHATRA_NAMES[g]), person("Libra", "Swaati"))
        for k in report.kutas:
            assert not any(w in f"{k.basis} {k.about}".lower() for w in banned), k


def test_real_charts_end_to_end_is_deterministic():
    adapter = ToolkitAdapter()
    other = BirthDetails(local_datetime=datetime(1970, 1, 1, 6, 0), timezone="Asia/Kolkata",
                         latitude=28.6139, longitude=77.209)  # fmt: skip
    first = match(adapter.facts(EXAMPLE_118), adapter.facts(other))
    again = match(adapter.facts(EXAMPLE_118), adapter.facts(other))
    assert first == again
    assert all(k.basis for k in first.kutas)
    assert first.groom_kuja_units == 107.5  # the hand-checked value from test_kuja
