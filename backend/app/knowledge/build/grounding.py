"""Check extracted knowledge against the raw transcript it cites.

The score is the share of a record's content words that occur in the transcript within a window around the
cited timestamp. It is a cheap, deterministic signal, not proof: paraphrases score lower than they deserve and
Devanagari-script transcripts cannot be scored lexically (they return None).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .source import Transcript

WINDOW_SECONDS = 90
STRONG = 0.6
PARTIAL = 0.35
_STOP = frozenset(
    [
        "a",
        "an",
        "the",
        "of",
        "in",
        "on",
        "at",
        "to",
        "is",
        "are",
        "be",
        "by",
        "for",
        "with",
        "and",
        "or",
        "not",
        "as",
        "it",
        "its",
        "this",
        "that",
        "these",
        "those",
        "from",
        "into",
        "can",
        "may",
        "will",
        "which",
        "when",
        "if",
        "then",
        "than",
        "their",
        "they",
        "them",
        "he",
        "she",
        "his",
        "her",
        "has",
        "have",
        "had",
        "was",
        "were",
        "been",
        "also",
        "only",
        "each",
        "any",
        "all",
        "more",
        "most",
        "such",
        "other",
        "some",
        "no",
        "nor",
        "so",
        "very",
        "just",
        "one",
        "two",
        "three",
        "four",
        "first",
        "second",
        "house",
        "houses",
        "planet",
        "planets",
        "sign",
        "signs",
    ]
)


@dataclass(frozen=True)
class Grounding:
    score: float | None  # None = not scorable (no transcript, Devanagari script, or no content words)
    label: str  # strong | partial | weak | unscored_devanagari | no_transcript | timestamp_out_of_range


def to_seconds(timestamp: str) -> int:
    parts = [int(p) for p in timestamp.strip().split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    h, m, s = parts
    return h * 3600 + m * 60 + s


def content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in _STOP}


def window_text(transcript: Transcript, seconds: float, before: float, after: float) -> str:
    return " ".join(s.text for s in transcript.segments if seconds - before <= s.start <= seconds + after)


def ground(text: str, transcript: Transcript | None, timestamp: str) -> Grounding:
    if transcript is None:
        return Grounding(None, "no_transcript")
    t = to_seconds(timestamp)
    if t > transcript.end + 5:
        return Grounding(None, "timestamp_out_of_range")
    if transcript.script == "devanagari":
        return Grounding(None, "unscored_devanagari")
    words = content_words(text)
    if not words:
        return Grounding(None, "weak")
    near = content_words(window_text(transcript, t, WINDOW_SECONDS, WINDOW_SECONDS))
    score = round(len(words & near) / len(words), 2)
    label = "strong" if score >= STRONG else "partial" if score >= PARTIAL else "weak"
    return Grounding(score, label)


def excerpt(transcript: Transcript | None, timestamp: str, before: float = 10, after: float = 50) -> str:
    """Verbatim transcript text around a timestamp, for display beside a rule or concept."""
    if transcript is None:
        return ""
    return window_text(transcript, to_seconds(timestamp), before, after).strip()
