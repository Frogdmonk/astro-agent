"""A tiny hand-written knowledge base, so retrieval tests state exactly which teachings exist."""

import json
from pathlib import Path

from app.knowledge.retrieval import KnowledgeIndex

RULE = """---
type: "rule"
---

# {title}

`{id}` | Domain: x | Source agreement: **{alignment}**

## Statement
{statement}

## Conditions
- {condition}

## Interpretation (as extracted)
{interpretation}

## Exceptions
- {exception}

## Depends on
- nothing

## Source
[Lesson {lesson}: x](../lessons/x.md) at [00:01:00](https://www.youtube.com/watch?v=abc&t=60s)

Transcript at the cited time (verbatim auto-captions):

> {excerpt}
"""
CASE = """---
type: "case_study"
---

# {title}

`{id}` | Category: birth_chart | Source: [Lesson {lesson}: x](../lessons/x.md) at [00:02:00](https://www.youtube.com/watch?v=abc&t=120s)

## Inputs
{statement}

## Steps the instructor follows
- Identify the ascendant.
- Assess the planet.

## Conclusion
{interpretation}
"""


def entry(kind, id_, title, grounding, houses=(), planets=(), themes=(), placements=(), yogas=(), lesson=7):
    path = {"rule": f"rules/{id_}.md", "case_study": f"case_studies/{id_}.md"}[kind]
    return {"path": path, "type": kind, "title": title, "summary": title, "grounding": grounding,
            "sources": [{"video_id": "abc", "lesson_seq": lesson, "timestamp": "00:01:00",
                         "url": "https://www.youtube.com/watch?v=abc"}],
            "planets": list(planets), "houses": list(houses), "signs": [], "nakshatras": [], "yogas": list(yogas),
            "themes": list(themes), "placements": list(placements)}  # fmt: skip


def build(tmp_path: Path, entries: list[dict]) -> KnowledgeIndex:
    for e in entries:
        body = (RULE if e["type"] == "rule" else CASE).format(
            title=e["title"],
            id=Path(e["path"]).stem,
            alignment=f"{e['grounding']} agreement",
            statement=f"Statement of {e['title']}.",
            condition="Planet must not be afflicted.",
            interpretation=f"Interpretation of {e['title']}.",
            exception="Afflicted planet gives poor results.",
            lesson=e["sources"][0]["lesson_seq"],
            excerpt=f"Original words about {e['title']}.",
        )
        target = tmp_path / e["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    (tmp_path / "manifest.json").write_text(json.dumps(entries), encoding="utf-8")
    return KnowledgeIndex.load(tmp_path)
