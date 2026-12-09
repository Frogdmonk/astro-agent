from app.knowledge.build.entities import find_yogas, merge, tag, yoga_key


def test_tags_planets_including_hindi_names():
    assert tag("Shani and Brihaspati with the Moon").planets == ("Moon", "Jupiter", "Saturn")


def test_tags_houses_from_ordinals_digits_and_lords():
    assert tag("the ninth house and the 12th house; tenth lord").houses == (9, 10, 12)


def test_planet_in_house_placement():
    assert tag("Moon in Ninth House in Astrology").placements == ("Moon@9",)


def test_lord_in_house_placement():
    assert tag("If the ninth lord is placed in the tenth house").placements == ("L9@10",)


def test_word_boundaries_avoid_false_matches():
    tags = tag("On Sunday the mesmerising sunset")
    assert "Sun" not in tags.planets
    assert "Aries" not in tags.signs  # 'mesh' must not match inside 'mesmerising'


def test_named_yogas_are_found_and_generic_phrases_dropped():
    found = find_yogas("Harsha Vipreet Rajyoga is formed. This yoga is good. Gaj Kesari Yoga too.")
    assert "Harsha Vipreet Rajyoga" in found
    assert "Gaj Kesari Yoga" in found
    assert all(not y.lower().startswith("this") for y in found)


def test_yoga_key_collapses_spelling_variants():
    assert yoga_key("Gaj Kesari Yoga") == yoga_key("Gaj-Kesari Yog") == yoga_key("GajKesari yoga")
    assert yoga_key("Budhaaditya Yoga") == yoga_key("Budhaditya Yog")


def test_chained_and_prefixed_yoga_names_are_split_cleanly():
    found = find_yogas("Gaj Kesari Yoga Gaj Kesari Yog. Is Gaj Kesari Yog strong? Eighth House Mangal Dosh.")
    keys = {yoga_key(y) for y in found}
    assert keys == {yoga_key("Gaj Kesari Yoga"), yoga_key("Mangal Dosh")}


def test_english_planet_prefix_is_dropped_but_hindi_names_kept():
    assert {yoga_key(y) for y in find_yogas("Mercury Amla Yog and Budh Aditya Yoga")} == {
        yoga_key("Amla Yog"),
        yoga_key("Budh Aditya Yoga"),
    }


def test_themes_and_merge_are_deterministic():
    a, b = tag("Venus and marriage"), tag("Saturn dasha and career")
    merged = merge(a, b)
    assert merged.planets == ("Venus", "Saturn")
    assert {"marriage", "dasha", "career"} <= set(merged.themes)
    assert merge(a, b) == merge(a, b)
