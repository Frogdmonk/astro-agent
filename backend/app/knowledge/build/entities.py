"""Deterministic tagging of astrological entities in English (and common Hindi-English) text.

Tags are used to file knowledge into topic pages and to match rules against computed chart data.
No LLM is involved, so the same text always yields the same tags.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PLANETS: dict[str, tuple[str, ...]] = {
    "Sun": ("sun", "surya"),
    "Moon": ("moon", "chandra", "chandrama"),
    "Mars": ("mars", "mangal", "mangala", "kuja"),
    "Mercury": ("mercury", "budh", "budha"),
    "Jupiter": ("jupiter", "brihaspati"),
    "Venus": ("venus", "shukra"),
    "Saturn": ("saturn", "shani"),
    "Rahu": ("rahu",),
    "Ketu": ("ketu",),
}

SIGNS: dict[str, tuple[str, ...]] = {
    "Aries": ("aries", "mesha", "mesh"),
    "Taurus": ("taurus", "vrishabha", "vrishabh"),
    "Gemini": ("gemini", "mithuna", "mithun"),
    "Cancer": ("cancer", "karka", "kark"),
    "Leo": ("leo", "simha"),
    "Virgo": ("virgo", "kanya"),
    "Libra": ("libra", "tula"),
    "Scorpio": ("scorpio", "vrishchika", "vrischik", "vrishchik"),
    "Sagittarius": ("sagittarius", "dhanu", "dhanus"),
    "Capricorn": ("capricorn", "makara", "makar"),
    "Aquarius": ("aquarius", "kumbha", "kumbh"),
    "Pisces": ("pisces", "meena", "meen"),
}

NAKSHATRAS: dict[str, tuple[str, ...]] = {
    "Ashwini": ("ashwini", "aswini"),
    "Bharani": ("bharani",),
    "Krittika": ("krittika", "kritika"),
    "Rohini": ("rohini",),
    "Mrigashira": ("mrigashira", "mrigashirsha", "mrigasira"),
    "Ardra": ("ardra",),
    "Punarvasu": ("punarvasu",),
    "Pushya": ("pushya",),
    "Ashlesha": ("ashlesha", "aslesha"),
    "Magha": ("magha",),
    "Purva Phalguni": ("purva phalguni", "poorva phalguni"),
    "Uttara Phalguni": ("uttara phalguni",),
    "Hasta": ("hasta",),
    "Chitra": ("chitra",),
    "Swati": ("swati", "swaati"),
    "Vishakha": ("vishakha", "visakha"),
    "Anuradha": ("anuradha",),
    "Jyeshtha": ("jyeshtha", "jyeshta"),
    "Mula": ("mula", "moola"),
    "Purva Ashadha": ("purva ashadha", "purvashadha"),
    "Uttara Ashadha": ("uttara ashadha", "uttarashadha"),
    "Shravana": ("shravana", "sravana"),
    "Dhanishtha": ("dhanishtha", "dhanishta"),
    "Shatabhisha": ("shatabhisha", "satabhisha"),
    "Purva Bhadrapada": ("purva bhadrapada",),
    "Uttara Bhadrapada": ("uttara bhadrapada",),
    "Revati": ("revati",),
}

THEMES: dict[str, tuple[str, ...]] = {
    "dasha": ("dasha", "mahadasha", "antardasha", "pratyantar", "vimshottari", "vimsottari"),
    "transit": ("transit", "gochar", "sade sati", "sadesati"),
    "aspect": ("aspect", "drishti"),
    "conjunction": ("conjunct", "conjunction"),
    "dignity": ("exalted", "exaltation", "debilitat", "own sign", "swarashi", "moolatrikona", "neech"),
    "combustion": ("combust",),
    "retrograde": ("retrograde", "vakri"),
    "lordship": ("lord of", "house lord", "lordship"),
    "planetary_relationship": ("friend", "enemy", "neutral", "mitra", "shatru"),
    "divisional_chart": ("navamsa", "navamsha", "divisional", "d9", "d10", "dashamsha", "varga"),
    "nakshatra": ("nakshatra", "constellation", "pada"),
    "panchanga": ("panchang", "tithi", "karana", "muhurta", "muhurat"),
    "ascendant": ("ascendant", "lagna"),
    "marriage": ("marriage", "spouse", "married", "partner", "wife", "husband", "manglik", "mangal dosh"),
    "career": ("career", "profession", "job", "business", "occupation", "work"),
    "wealth": ("wealth", "money", "finance", "financial", "income", "gains", "riches"),
    "health": ("health", "disease", "illness", "medical", "body"),
    "education": ("education", "learning", "study", "studies", "intelligence", "knowledge"),
    "family": ("father", "mother", "sibling", "brother", "sister", "children", "child", "family"),
    "spirituality": ("spiritual", "religio", "moksha", "dharma", "ritual"),
    "personality": ("personality", "nature", "temperament", "character", "traits"),
}

ORDINALS: dict[int, tuple[str, ...]] = {
    1: ("first", "1st"),
    2: ("second", "2nd"),
    3: ("third", "3rd"),
    4: ("fourth", "4th"),
    5: ("fifth", "5th"),
    6: ("sixth", "6th"),
    7: ("seventh", "7th"),
    8: ("eighth", "8th"),
    9: ("ninth", "9th"),
    10: ("tenth", "10th"),
    11: ("eleventh", "11th"),
    12: ("twelfth", "12th"),
}

_ORD_ALT = "|".join(sorted((w for ws in ORDINALS.values() for w in ws), key=len, reverse=True))
_ORD_LOOKUP = {w: n for n, ws in ORDINALS.items() for w in ws}
_PLANET_ALT = "|".join(sorted((a for als in PLANETS.values() for a in als), key=len, reverse=True))
_PLANET_LOOKUP = {a: p for p, als in PLANETS.items() for a in als}

_HOUSE_RE = re.compile(rf"\b({_ORD_ALT})\s+(?:house|bhava|lord)\b")
_PLANET_IN_HOUSE_RE = re.compile(rf"\b({_PLANET_ALT})\s+(?:is\s+)?(?:placed\s+)?in\s+(?:the\s+)?({_ORD_ALT})\s+house\b")
_LORD_IN_HOUSE_RE = re.compile(
    rf"\b({_ORD_ALT})\s+(?:house\s+)?lord\s+(?:is\s+)?(?:placed\s+)?in\s+(?:the\s+)?({_ORD_ALT})\s+house\b"
)
_YOGA_RE = re.compile(r"\b((?:[A-Z][a-z]+[\s-]){0,3}[A-Z][a-z]+)[\s-]?(Raj\s?[Yy]oga?|[Yy]oga?|Dosha?)\b")
# Words that can precede a yoga name in prose but are not part of it (English planet names included:
# "Mercury Amla Yog" names the Amla yoga; Hindi names like "Budh" are kept because they are part of names).
_YOGA_NOISE = frozenset(
    "this the a an negative positive good bad these such any which some that of in and vedic astrology form "  # noqa: SIM905
    "forms certain is strong weak powerful auspicious formation formed called named about house houses lord "
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth "
    "sun moon mars mercury jupiter venus saturn".split()
)
_YOGA_WORD = re.compile(r"(raj)?yog(a|as)?|dosha?")
_GENERIC_SUFFIXES = {"yoga", "yog", "yogas", "dosha", "dosh"}


@dataclass(frozen=True)
class Tags:
    planets: tuple[str, ...] = ()
    houses: tuple[int, ...] = ()
    signs: tuple[str, ...] = ()
    nakshatras: tuple[str, ...] = ()
    yogas: tuple[str, ...] = ()
    themes: tuple[str, ...] = ()
    placements: tuple[str, ...] = ()  # e.g. "Moon@9" (planet in house) or "L9@10" (9th lord in 10th)

    def is_empty(self) -> bool:
        return not any((self.planets, self.houses, self.signs, self.nakshatras, self.yogas, self.themes))


def _has_word(text: str, phrase: str) -> bool:
    return re.search(rf"\b{re.escape(phrase)}\b", text) is not None


def _match_vocab(text: str, vocab: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
    return tuple(name for name, aliases in vocab.items() if any(_has_word(text, a) for a in aliases))


def yoga_key(name: str) -> str:
    """Canonical key: 'Gaj Kesari Yoga' = 'Gaj-Kesari Yog' = 'GajKesari yoga'; 'Budhaaditya' = 'Budhaditya'.

    Collapsing doubled letters can in principle merge two genuinely different names; with the ~20 names in
    the source this has not happened, and the topic index lists every page so a merge would be visible.
    """
    letters = re.sub(r"[^a-z]", "", name.lower())
    letters = re.sub(r"(.)\1+", r"\1", letters)  # transliteration doubles: aa, ii, ee, kk
    return re.sub(r"(rajyog|yog|dosh)a?s?$", r"\1", letters)


def _clean_yoga_words(words: list[str]) -> list[str]:
    """Keep only the name: text after an inner yoga word, minus leading English filler."""
    for i, w in enumerate(words[:-1]):
        if _YOGA_WORD.fullmatch(w.lower()):
            words = words[i + 1 :]  # "Gaj Kesari Yoga Gaj Kesari Yog" -> "Gaj Kesari Yog"
            break
    while words and words[0].lower() in _YOGA_NOISE:
        words = words[1:]
    return words


def find_yogas(text: str) -> tuple[str, ...]:
    """Named yogas/doshas, e.g. 'Harsha Vipreet Rajyoga'. Generic phrases ('this yoga') are dropped."""
    found: dict[str, str] = {}
    for m in _YOGA_RE.finditer(text):
        words = _clean_yoga_words([w for w in re.split(r"[\s-]+", m.group(0)) if w])
        if not words or (len(words) == 1 and words[0].lower() in _GENERIC_SUFFIXES):
            continue
        name = " ".join(words)
        found.setdefault(yoga_key(name), name)
    return tuple(sorted(found.values()))


def tag(text: str) -> Tags:
    """Tag a passage. Matching is case-insensitive except yoga names, which need capitalisation."""
    low = " ".join(text.lower().split())
    houses = sorted({_ORD_LOOKUP[m.group(1)] for m in _HOUSE_RE.finditer(low)})
    placements = {f"{_PLANET_LOOKUP[m.group(1)]}@{_ORD_LOOKUP[m.group(2)]}" for m in _PLANET_IN_HOUSE_RE.finditer(low)}
    placements |= {f"L{_ORD_LOOKUP[m.group(1)]}@{_ORD_LOOKUP[m.group(2)]}" for m in _LORD_IN_HOUSE_RE.finditer(low)}
    return Tags(
        planets=_match_vocab(low, PLANETS),
        houses=tuple(houses),
        signs=_match_vocab(low, SIGNS),
        nakshatras=_match_vocab(low, NAKSHATRAS),
        yogas=find_yogas(text),
        themes=tuple(t for t, kws in THEMES.items() if any(k in low for k in kws)),
        placements=tuple(sorted(placements)),
    )


def merge(*tags: Tags) -> Tags:
    def present(attr: str) -> set:
        return {v for t in tags for v in getattr(t, attr)}

    yogas: dict[str, str] = {}
    for t in tags:
        for y in t.yogas:
            yogas.setdefault(yoga_key(y), y)
    return Tags(
        planets=tuple(p for p in PLANETS if p in present("planets")),
        houses=tuple(sorted(present("houses"))),
        signs=tuple(s for s in SIGNS if s in present("signs")),
        nakshatras=tuple(n for n in NAKSHATRAS if n in present("nakshatras")),
        yogas=tuple(sorted(yogas.values())),
        themes=tuple(th for th in THEMES if th in present("themes")),
        placements=tuple(sorted(present("placements"))),
    )
