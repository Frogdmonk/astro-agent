"""Raw lecture transcripts as timestamped passages, each with its own YouTube link.

Every lesson page ends with the auto-captions in paragraphs of roughly 45 seconds. They are unedited and may contain
caption errors, so a passage is evidence of what was said, ranked below an extracted rule.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

PARAGRAPH = re.compile(r"^\*\*\[(?P<ts>[\d:]+)\]\((?P<url>[^)]+)\)\*\*\s+(?P<text>.+)$", re.M)
FRONT_LIST = re.compile(r"^(?P<key>planets|houses|themes): \[(?P<items>[^\]]*)\]$", re.M)


@dataclass(frozen=True)
class Passage:
    lesson_seq: int
    video_id: str
    title: str
    timestamp: str
    url: str
    text: str
    analysed: bool  # False for a lesson the extraction pipeline did not analyse (transcript only)
    planets: frozenset[str]
    houses: frozenset[int]
    themes: frozenset[str]


def _field(front: str, key: str) -> str:
    m = re.search(rf'^{key}: "?([^"\n]*)"?$', front, re.M)
    return m.group(1) if m else ""


def _lists(front: str) -> dict[str, list[str]]:
    return {
        m["key"]: [i.strip().strip('"') for i in m["items"].split(",") if i.strip()] for m in FRONT_LIST.finditer(front)
    }


def load_passages(kb_dir: Path) -> list[Passage]:
    passages: list[Passage] = []
    for path in sorted((kb_dir / "lessons").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        front, _, body = text.removeprefix("---\n").partition("\n---\n")
        if not (seq := _field(front, "lesson_seq")):
            continue
        lists = _lists(front)
        common = dict(lesson_seq=int(seq), video_id=_field(front, "video_id"), title=_field(front, "title"),
                      analysed=_field(front, "status") == "extracted", planets=frozenset(lists.get("planets", [])),
                      houses=frozenset(int(h) for h in lists.get("houses", []) if h.isdigit()),
                      themes=frozenset(lists.get("themes", [])))  # fmt: skip
        passages += [
            Passage(timestamp=m["ts"], url=m["url"], text=m["text"].strip(), **common) for m in PARAGRAPH.finditer(body)
        ]
    return passages
