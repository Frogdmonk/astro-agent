"""Pure markdown renderers. Every page starts with YAML front matter (JSON-flow values, valid YAML)."""

from __future__ import annotations

import json
import posixpath
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .entities import Tags
from .grounding import Grounding, to_seconds
from .source import CaseStudy, Rule, Transcript, Video

PARAGRAPH_SECONDS = 45
GROUNDING_TEXT = {
    "strong": "strong agreement with the transcript at the cited time",
    "partial": "partial agreement with the transcript at the cited time; verify against the excerpt",
    "weak": "LOW agreement with the transcript at the cited time; do not use as sole support",
    "unscored_devanagari": "not scored (transcript is English speech written in Devanagari); verify against the excerpt",
    "no_transcript": "no transcript available",
    "timestamp_out_of_range": "cited timestamp is beyond the end of the transcript; citation unreliable",
}


@dataclass(frozen=True)
class Ref:
    """A link from one generated page to another, with a one-line summary."""

    path: str
    label: str
    summary: str = ""


def frontmatter(meta: Mapping[str, Any]) -> str:
    lines = [f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in meta.items()]
    return "---\n" + "\n".join(lines) + "\n---\n\n"


def rel(from_path: str, to_path: str) -> str:
    return posixpath.relpath(to_path, posixpath.dirname(from_path) or ".")


def lesson_path(video: Video) -> str:
    return f"lessons/{video.seq:03d}-{video.video_id}.md"


def yt(video: Video, timestamp: str) -> str:
    return f"[{timestamp}]({video.url}&t={to_seconds(timestamp)}s)"


def tags_meta(tags: Tags) -> dict[str, Any]:
    return {
        "planets": list(tags.planets),
        "houses": list(tags.houses),
        "signs": list(tags.signs),
        "nakshatras": list(tags.nakshatras),
        "yogas": list(tags.yogas),
        "themes": list(tags.themes),
        "placements": list(tags.placements),
    }


def bullets(items: Iterable[str]) -> str:
    rows = [f"- {i}" for i in items if i]
    return "\n".join(rows) if rows else "- _None recorded in the source._"


def ref_list(from_path: str, refs: Sequence[Ref]) -> str:
    if not refs:
        return "- _None._"
    return "\n".join(f"- [{r.label}]({rel(from_path, r.path)})" + (f": {r.summary}" if r.summary else "") for r in refs)


def source_line(from_path: str, video: Video, timestamp: str) -> str:
    return f"[Lesson {video.seq}: {video.title}]({rel(from_path, lesson_path(video))}) at {yt(video, timestamp)}"


def quote(text: str) -> str:
    return "\n".join(f"> {line}" for line in text.splitlines()) if text else "> _No transcript text available._"


def rule_md(
    path: str,
    rule: Rule,
    video: Video,
    grounding: Grounding,
    excerpt: str,
    tags: Tags,
    audit_note: str | None,
) -> str:
    meta = {
        "type": "rule",
        "id": rule.rule_id,
        "title": rule.name,
        "domain": rule.domain,
        "video_id": video.video_id,
        "lesson_seq": video.seq,
        "timestamp": rule.timestamp,
        "grounding": grounding.label,
        "grounding_score": grounding.score,
        "has_audit_note": audit_note is not None,
        **tags_meta(tags),
    }
    note = f"\n> **Audit note:** {audit_note}\n" if audit_note else ""
    return (
        frontmatter(meta)
        + f"""# {rule.name}

`{rule.rule_id}` | Domain: {rule.domain or "unspecified"} | Source agreement: **{GROUNDING_TEXT[grounding.label]}**{f" (score {grounding.score})" if grounding.score is not None else ""}
{note}
## Statement
{rule.description or "_No description in the source._"}

## Conditions
{bullets(rule.conditions)}

## Interpretation (as extracted)
{rule.interpretation or "_None recorded._"}

## Exceptions
{bullets(rule.exceptions)}

## Depends on
{bullets(rule.dependencies)}

## Source
{source_line(path, video, rule.timestamp)}

Transcript at the cited time (verbatim auto-captions):

{quote(excerpt)}
"""
    )


def concept_md(
    path: str, name: str, entries: Sequence[tuple[Video, Mapping[str, Any], Grounding, str]], tags: Tags
) -> str:
    meta = {
        "type": "concept",
        "title": name,
        "sources": len(entries),
        "lessons": [v.seq for v, *_ in entries],
        **tags_meta(tags),
    }
    parts = [
        frontmatter(meta)
        + f"# {name}\n\nTaught in {len(entries)} lesson(s). Each section below is one lesson's teaching; they are kept separate so differences stay visible.\n"
    ]
    for video, c, g, excerpt in entries:
        ts = c.get("timestamp", "00:00:00")
        parts.append(f"""
## From lesson {video.seq}
Source: {source_line(path, video, ts)} | Source agreement: {GROUNDING_TEXT[g.label]}

**Definition:** {c.get("definition") or "_none_"}

{c.get("detailed_explanation") or ""}

**Principles**
{bullets(_as_list(c.get("fundamental_principles")))}

**Rules and conditions**
{bullets(_as_list(c.get("rules_and_conditions")))}

**Exceptions and limitations**
{bullets(_as_list(c.get("exceptions_and_limitations")))}

**Instructor observations:** {c.get("important_observations") or "_none_"}

**Common mistakes:** {c.get("common_mistakes") or "_none_"}

Transcript at the cited time:

{quote(excerpt)}
""")
    return "".join(parts)


def _as_list(value: Any) -> list[str]:
    if not value:
        return []
    return [value] if isinstance(value, str) else [str(v) for v in value]


def transcript_md(video: Video, transcript: Transcript) -> str:
    paras, current, start = [], [], None
    for seg in transcript.segments:
        if start is None:
            start = seg.start
        current.append(seg.text.strip())
        if seg.start + seg.duration - start >= PARAGRAPH_SECONDS:
            paras.append((start, " ".join(current)))
            current, start = [], None
    if current and start is not None:
        paras.append((start, " ".join(current)))
    return "\n\n".join(f"**{yt(video, _ts(s))}** {text}" for s, text in paras)


def _ts(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def lesson_md(
    path: str, video: Video, tags: Tags, rules: Sequence[Ref], concepts: Sequence[Ref], cases: Sequence[Ref]
) -> str:
    ex = video.extraction or {}
    t = video.transcript
    status = "extracted" if ex else ("transcript_only" if t else "no_transcript")
    meta = {
        "type": "lesson",
        "lesson_seq": video.seq,
        "video_id": video.video_id,
        "title": video.title,
        "url": video.url,
        "duration_s": video.duration_s,
        "status": status,
        "transcript_script": t.script if t else None,
        **tags_meta(tags),
    }
    head = (
        frontmatter(meta)
        + f"# Lesson {video.seq}: {video.title}\n\n[Watch on YouTube]({video.url}) | Duration {_ts(video.duration_s)} | Status: `{status}`\n"
    )
    if t is None:
        return (
            head
            + "\n> No transcript exists for this video in the source material. Nothing from it is in the knowledge base, and nothing has been fabricated.\n"
        )
    body = [head]
    if ex:
        body.append(
            f"\n## Main topic\n{ex.get('main_topic', '')}\n\n**Subtopics**\n{bullets(_as_list(ex.get('subtopics')))}\n"
        )
        body.append(f"\n## Rules taught\n{ref_list(path, rules)}\n\n## Concepts taught\n{ref_list(path, concepts)}\n")
        body.append(_methodology(ex))
        body.append(_conflicts(video, ex))
        body.append(f"\n## Worked examples\n{ref_list(path, cases)}\n")
    else:
        body.append(
            "\n> This lesson has a transcript but was **not analysed** by the extraction pipeline. Use the transcript below directly; no rules or concepts were extracted from it.\n"
        )
    if t.script == "devanagari":
        body.append(
            "\n> The captions are English speech auto-transcribed in Devanagari script (e.g. 'हाउस' = house). Read them phonetically.\n"
        )
    body.append(f"\n## Transcript (YouTube auto-captions, unedited)\n\n{transcript_md(video, t)}\n")
    return "".join(body)


def _methodology(ex: Mapping[str, Any]) -> str:
    rows = []
    for m in ex.get("teaching_methodologies") or []:
        rows.append(f"""- Starts from: {m.get("analysis_start_point", "")}
  - First examines: {", ".join(_as_list(m.get("first_factors_examined"))) or "n/a"}
  - Combines factors by: {m.get("factor_combination_logic", "n/a")}
  - Modifiers: {", ".join(_as_list(m.get("interpretation_modifiers"))) or "n/a"}
  - Exceptions to check: {", ".join(_as_list(m.get("exceptions_to_check"))) or "n/a"}""")
    return "\n## How the instructor reasons\n" + ("\n".join(rows) if rows else "- _Not recorded._") + "\n"


def _conflicts(video: Video, ex: Mapping[str, Any]) -> str:
    rows = [
        f"- **{c.get('topic', '')}**: {c.get('statement', '')}"
        + (f" ({yt(video, c['timestamp'])})" if c.get("timestamp") else "")
        for c in ex.get("potential_conflicts_or_exceptions") or []
    ]
    return "\n## Caveats and exceptions mentioned\n" + ("\n".join(rows) if rows else "- _None recorded._") + "\n"


def case_md(path: str, case: CaseStudy, video: Video, rule_refs: Sequence[Ref], unmatched: Sequence[str]) -> str:
    meta = {
        "type": "case_study",
        "id": case.case_id,
        "title": case.title,
        "category": case.category,
        "video_id": video.video_id,
        "lesson_seq": video.seq,
        "timestamp": case.timestamp,
    }
    unmatched_txt = "".join(f"\n- {u} _(named in the source, but no matching rule record exists)_" for u in unmatched)
    return (
        frontmatter(meta)
        + f"""# {case.title}

`{case.case_id}` | Category: {case.category} | Source: {source_line(path, video, case.timestamp)}

## Inputs
{case.inputs or "_none recorded_"}

## Steps the instructor follows
{bullets(case.steps)}

## Rules applied
{ref_list(path, rule_refs) if rule_refs else ""}{unmatched_txt}

## Conclusion
{case.conclusion or "_none recorded_"}
"""
    )


def topic_md(path: str, kind: str, title: str, sections: Mapping[str, Sequence[Ref]], intro: str = "") -> str:
    total = sum(len(v) for v in sections.values())
    meta = {"type": "topic", "topic_kind": kind, "title": title, "entries": total}
    body = [frontmatter(meta) + f"# {title}\n\n{intro}\n"]
    for heading, refs in sections.items():
        if refs:
            body.append(f"\n## {heading} ({len(refs)})\n{ref_list(path, refs)}\n")
    if total == 0:
        body.append("\n_The source material does not establish any principle for this topic._\n")
    return "".join(body)
