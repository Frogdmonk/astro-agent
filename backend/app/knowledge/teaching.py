"""A knowledge-base page as a structured teaching: id, source, alignment, conditions, exceptions, excerpt.

Rules, case studies and concepts are generated markdown with fixed headings, so each field is read from its
heading. Nothing is summarised or reworded: a missing section stays empty rather than being filled in.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAX_EXCERPT_CHARS = 400
NONE_RECORDED = "_None recorded"
YOUTUBE_AT = re.compile(r"https://www\.youtube\.com/watch\?v=[\w-]+&t=\d+s")
BOLD_FIELD = re.compile(r"^\*\*(?P<name>[^*:]+):?\*\*:?\s*(?P<value>.*)$")


@dataclass(frozen=True)
class Teaching:
    id: str
    kind: str  # rule | concept | case_study
    title: str
    alignment: str | None  # transcript agreement: strong | partial | weak | unscored_devanagari | None (not measured)
    lesson: int | None
    timestamp: str | None
    url: str | None
    statement: str
    interpretation: str
    conditions: tuple[str, ...]
    exceptions: tuple[str, ...]
    excerpt: str
    steps: tuple[str, ...] = ()


def _block(text: str, heading: str) -> str:
    m = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m.group(1).strip() if m else ""


def _bullets(block: str) -> tuple[str, ...]:
    items = (line[2:].strip() for line in block.splitlines() if line.startswith("- "))
    return tuple(i for i in items if not i.startswith(NONE_RECORDED))


def _excerpt(text: str) -> str:
    quote = " ".join(line[2:].strip() for line in text.splitlines() if line.startswith("> "))
    return quote[:MAX_EXCERPT_CHARS] + (" …" if len(quote) > MAX_EXCERPT_CHARS else "")


def _concept_fields(text: str) -> dict[str, str]:
    """Bold-labelled fields of a concept's first lesson section ('**Definition:** …')."""
    section = _block(text, "From lesson") or text.split("\n## ", 2)[-1]
    fields: dict[str, str] = {}
    current = None
    for line in section.splitlines():
        if m := BOLD_FIELD.match(line):
            current = m["name"]
            fields[current] = m["value"]
        elif current and line.strip() and not line.startswith(("Source:", ">")):
            fields[current] += "\n" + line
        elif line.startswith("Transcript"):
            current = None
    return fields


def load_teaching(kb_dir: Path, entry: dict[str, Any]) -> Teaching:
    text = (kb_dir / entry["path"]).read_text(encoding="utf-8")
    source = (entry.get("sources") or [{}])[0]
    url = (YOUTUBE_AT.search(text) or [None])[0] or source.get("url")
    base = dict(id=Path(entry["path"]).stem, kind=entry["type"], title=entry["title"],
                alignment=entry.get("grounding"), lesson=source.get("lesson_seq"),
                timestamp=source.get("timestamp"), url=url, excerpt=_excerpt(text))  # fmt: skip
    if entry["type"] == "rule":
        return Teaching(**base, statement=_block(text, "Statement"),
                        interpretation=_block(text, "Interpretation"),
                        conditions=_bullets(_block(text, "Conditions")),
                        exceptions=_bullets(_block(text, "Exceptions")))  # fmt: skip
    if entry["type"] == "case_study":
        return Teaching(**base, statement=_block(text, "Inputs"), interpretation=_block(text, "Conclusion"),
                        conditions=(), exceptions=(), steps=_bullets(_block(text, "Steps")))  # fmt: skip
    f = _concept_fields(text)
    rules = _bullets("\n".join(f.get("Rules and conditions", "").splitlines()))
    principles = _bullets("\n".join(f.get("Principles", "").splitlines()))
    return Teaching(
        **base,
        statement=f.get("Definition", "").strip(),
        interpretation=" ".join(principles + rules),
        conditions=(),
        exceptions=_bullets("\n".join(f.get("Exceptions and limitations", "").splitlines())),
    )
