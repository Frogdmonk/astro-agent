"""Index pages, agent guide, status report and machine manifest for the generated knowledge base."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

from . import render
from .render import Ref
from .source import Source

if TYPE_CHECKING:
    from .build import Doc


def _w(out: Path, path: str, text: str) -> None:
    target = out / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _stats(docs: list[Doc], source: Source) -> dict[str, int]:
    counts = Counter(d.doc_type for d in docs)
    rule_g = Counter(d.grounding for d in docs if d.doc_type == "rule")
    return {
        "videos": len(source.videos),
        "transcripts": sum(v.transcript is not None for v in source.videos),
        "extracted": sum(v.extraction is not None for v in source.videos),
        "transcript_only": sum(v.transcript is not None and v.extraction is None for v in source.videos),
        "no_transcript": sum(v.transcript is None for v in source.videos),
        "lessons": counts["lesson"],
        "rules": counts["rule"],
        "concepts": counts["concept"],
        "case_studies": counts["case_study"],
        "topics": counts["topic"],
        "rules_strong": rule_g["strong"],
        "rules_partial": rule_g["partial"],
        "rules_weak": rule_g["weak"],
        "rules_unscored": rule_g["unscored_devanagari"],
    }


def _folder_index(out: Path, folder: str, title: str, docs: list[Doc], intro: str) -> None:
    path = f"{folder}/README.md"
    refs = [Ref(d.path, d.title, d.summary[:120]) for d in sorted(docs, key=lambda d: d.path)]
    _w(
        out,
        path,
        render.frontmatter({"type": "index", "title": title, "entries": len(refs)})
        + f"# {title}\n\n{intro}\n\n{render.ref_list(path, refs)}\n",
    )


def _topic_index(out: Path, docs: list[Doc]) -> None:
    path = "topics/README.md"
    groups: dict[str, list[Ref]] = {}
    for d in sorted((d for d in docs if d.doc_type == "topic" and d.path.startswith("topics/")), key=lambda d: d.path):
        groups.setdefault(d.summary, []).append(Ref(d.path, d.title))
    body = "".join(f"\n## {kind.title()}\n{render.ref_list(path, refs)}\n" for kind, refs in groups.items())
    _w(
        out,
        path,
        render.frontmatter({"type": "index", "title": "Topics"})
        + "# Topics\n\nOne page per planet, house, sign, nakshatra, yoga and theme, listing every rule, concept, example and lesson tagged with it.\n"
        + body,
    )


def _status_page(out: Path, source: Source, stats: dict[str, int]) -> None:
    rows = []
    for v in source.videos:
        state = (
            "extracted" if v.extraction else "transcript only (not analysed)" if v.transcript else "**no transcript**"
        )
        script = v.transcript.script if v.transcript else "-"
        rows.append(
            f"| {v.seq} | [{v.title[:70]}]({render.rel('_meta/source_status.md', render.lesson_path(v))}) | {state} | {script} |"
        )
    _w(
        out,
        "_meta/source_status.md",
        render.frontmatter({"type": "status", **stats})
        + f"""# Source status

| Count | Value |
|---|---|
| Videos in playlist | {stats["videos"]} |
| Transcripts available | {stats["transcripts"]} |
| Analysed by the extraction pipeline | {stats["extracted"]} |
| Transcript but not analysed | {stats["transcript_only"]} |
| No transcript (nothing ingested) | {stats["no_transcript"]} |
| Rules: strong / partial / weak / unscored source agreement | {stats["rules_strong"]} / {stats["rules_partial"]} / {stats["rules_weak"]} / {stats["rules_unscored"]} |

The playlist is **not fully ingested**. Lessons without transcripts contribute nothing.

| # | Lesson | State | Caption script |
|---|---|---|---|
"""
        + "\n".join(rows)
        + "\n",
    )


def _exceptions_page(out: Path, source: Source, docs: list[Doc]) -> None:
    path = "exceptions_and_conflicts.md"
    by_seq = {v.seq: v for v in source.videos}
    notes = []
    for c in source.conflicts:
        v = by_seq.get(c.seq)
        link = f" ([lesson {c.seq}]({render.rel(path, render.lesson_path(v))}))" if v else ""
        notes.append(f"- **{c.topic}**: {c.statement}{link}")
    rules_with_exc = [
        Ref(d.path, d.title) for d in docs if d.doc_type == "rule" and "## Exceptions\n- _None" not in d.content
    ]
    _w(
        out,
        path,
        render.frontmatter({"type": "exceptions", "notes": len(notes)})
        + f"""# Exceptions, caveats and conflicts

Check this page whenever a rule is applied. A caveat here can weaken or cancel a rule's conclusion.
Where two teachings disagree, report both with their sources; do not merge them.

## Instructor caveats (from the source's conflict list)
{chr(10).join(notes)}

## Rules that state their own exceptions
{render.ref_list(path, rules_with_exc)}
""",
    )


AGENT_GUIDE = """# Vedic Astrology Knowledge Base (agent guide)

Generated from `ASTROLOGY_KNOWLEDGE_BASE/` by `backend/app/knowledge/build`. Do not edit by hand: rerun the builder.
Source: the "Astrology Classes" YouTube playlist (instructor channel: Vasishtha Astrologer).

## Status
{status}

## Layout
| Path | Use it for |
|---|---|
| `placements/` | **Start here for a computed chart.** `moon-in-house-09.md`, `lord-09-in-house-10.md`: teachings that match a specific placement |
| `topics/planets/`, `topics/houses/`, `topics/signs/`, `topics/nakshatras/`, `topics/yogas/` | All teachings about one entity |
| `topics/themes/` | Life areas and techniques: marriage, career, wealth, health, dasha, transit, dignity, aspect, ... |
| `rules/` | One rule per file: conditions, exceptions, source excerpt, source-agreement level |
| `concepts/` | Definitions and explanations, one section per lesson that teaches the concept |
| `case_studies/` | The instructor's worked examples and reasoning steps |
| `lessons/` | One file per video: what it teaches plus the full timestamped transcript |
| `exceptions_and_conflicts.md` | Caveats to check before concluding |
| `glossary.md` | Sanskrit terms and their meanings |
| `manifest.json` | Machine index of every page with tags (planets, houses, signs, yogas, themes, placements) and sources |
| `_meta/source_status.md` | Per-video coverage |

## Rules for using this knowledge
1. **Calculated facts come from the toolkit, never from these pages.** These pages give interpretation principles only.
2. **Cite the lesson and timestamp** for every principle you use (each page carries them).
3. **Check source agreement on rules.** `weak` means the extracted rule does not match the transcript well: do not let it be the only support for a claim. `unscored_devanagari` means verify against the transcript excerpt.
4. **Read the conditions and exceptions** before applying a rule to a chart, and check `exceptions_and_conflicts.md`.
5. **Keep teachings separate.** If lessons or traditions disagree (e.g. the instructor vs. the toolkit's conventions), present both.
6. **If nothing here covers a factor, say so.** Do not fill the gap with general astrology knowledge.
7. **Pages with an "Audit note"** contain a known extraction problem; follow the note.
"""


def write_indexes(docs: list[Doc], source: Source, out: Path) -> dict[str, int]:
    from .build import dump_manifest

    stats = _stats(docs, source)
    status = (
        f"{stats['videos']} videos; {stats['transcripts']} with transcripts; {stats['extracted']} analysed; "
        f"{stats['transcript_only']} transcript-only; {stats['no_transcript']} without any transcript. "
        f"{stats['rules']} rules, {stats['concepts']} concepts, {stats['case_studies']} worked examples, "
        f"{stats['topics']} topic and placement pages."
    )
    _w(out, "README.md", AGENT_GUIDE.format(status=status))
    by_type = lambda t: [d for d in docs if d.doc_type == t]  # noqa: E731
    _folder_index(
        out,
        "rules",
        "Rules",
        by_type("rule"),
        "Every extracted rule. The summary shows the source-agreement level.",
    )
    _folder_index(out, "concepts", "Concepts", by_type("concept"), "Concepts merged by name across lessons.")
    _folder_index(out, "case_studies", "Worked examples", by_type("case_study"), "The instructor's worked examples.")
    _folder_index(out, "lessons", "Lessons", by_type("lesson"), "One page per video in playlist order.")
    _folder_index(
        out,
        "placements",
        "Placements",
        [d for d in docs if d.path.startswith("placements/")],
        "Planet-in-house and lord-in-house pages, for matching against a computed chart.",
    )
    _topic_index(out, docs)
    _status_page(out, source, stats)
    _exceptions_page(out, source, docs)
    _w(out, "glossary.md", render.frontmatter({"type": "glossary"}) + source.glossary_md)
    dump_manifest(docs, out)
    return stats
