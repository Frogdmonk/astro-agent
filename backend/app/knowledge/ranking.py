"""Text ranking primitives: tokenising, BM25, and the planets/houses/themes a query names."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

STOPWORD_TEXT = ("a an the of in on at to for and or is are was be by with as it its this that what which does do "
                 "how my me i about from can will")  # fmt: skip
STOPWORDS = frozenset(STOPWORD_TEXT.split())
BM25_K1, BM25_B = 1.5, 0.75
PLANETS = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")
ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh",
            "twelfth")  # fmt: skip
THEME_WORDS = {
    "career": "career job profession work occupation employment",
    "marriage": "marriage spouse partner wife husband relationship",
    "wealth": "wealth money income finance financial",
    "health": "health disease illness",
    "education": "education study studies learning exam",
    "family": "family children child mother father sibling siblings",
    "spirituality": "spiritual spirituality moksha dharma",
    "personality": "personality character nature",
    "dasha": "dasha mahadasha antardasha",
    "transit": "transit transits gochar",
}
WORD_TO_THEME = {w: theme for theme, words in THEME_WORDS.items() for w in words.split()}
HOUSE_NUMBER = re.compile(r"(\d{1,2})(?:st|nd|rd|th)\s+house|house\s+(\d{1,2})", re.I)
HOUSE_WORD = re.compile(rf"\b({'|'.join(ORDINALS)})\s+house", re.I)


ORDINAL_WORD = re.compile(r"\b(" + "|".join(ORDINALS) + r")\b")
ORDINAL_DIGITS = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)\b")


def _normalise_ordinals(text: str) -> str:
    """'seventh' and '7th' both become 'h7', so a query in words matches a page in digits."""
    text = ORDINAL_WORD.sub(lambda m: f"h{ORDINALS.index(m[1]) + 1}", text)
    return ORDINAL_DIGITS.sub(lambda m: f"h{m[1]}", text)


def tokenize(text: str) -> list[str]:
    """Lower-case word tokens: ordinals unified, plural 's' dropped, stop words removed."""
    lowered = _normalise_ordinals(text.lower())
    words = (w[:-1] if len(w) > 3 and w.endswith("s") else w for w in re.findall(r"[a-z0-9]+", lowered))
    return [w for w in words if w not in STOPWORDS]


class BM25:
    def __init__(self, docs: list[list[str]]) -> None:
        self.docs = [Counter(d) for d in docs]
        self.lengths = [len(d) for d in docs]
        self.avg = sum(self.lengths) / max(1, len(docs))
        df = Counter(t for d in self.docs for t in d)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def scores(self, query: list[str]) -> list[float]:
        out = []
        for counts, length in zip(self.docs, self.lengths, strict=True):
            norm = BM25_K1 * (1 - BM25_B + BM25_B * length / max(1e-9, self.avg))
            out.append(sum(self.idf[t] * counts[t] * (BM25_K1 + 1) / (counts[t] + norm)
                           for t in set(query) if t in counts))  # fmt: skip
        return out


@dataclass(frozen=True)
class Entities:
    planets: set[str]
    houses: set[int]
    themes: set[str]


def query_entities(query: str) -> Entities:
    houses = {int(a or b) for a, b in HOUSE_NUMBER.findall(query)}
    houses |= {ORDINALS.index(w.lower()) + 1 for w in HOUSE_WORD.findall(query)}
    return Entities(
        {p for p in PLANETS if re.search(rf"\b{p}\b", query, re.I)},
        {h for h in houses if 1 <= h <= 12},
        {WORD_TO_THEME[w] for w in re.findall(r"[a-z]+", query.lower()) if w in WORD_TO_THEME},
    )
