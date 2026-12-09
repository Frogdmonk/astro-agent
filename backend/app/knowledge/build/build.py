"""Build the agent-facing markdown knowledge base from the original extraction output.

Idempotent: the output directory is regenerated from scratch on every run. It is only ever deleted when it
contains the marker file written by a previous run, so a wrong path can never wipe unrelated files.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import render
from .entities import NAKSHATRAS, PLANETS, SIGNS, THEMES, Tags, merge, tag, yoga_key
from .grounding import excerpt, ground
from .render import Ref
from .source import Source, Video, load_source

log = logging.getLogger(__name__)
MARKER = ".generated-by-kb-builder"

# Findings from manual review against the transcripts (docs/KNOWLEDGE_BASE_AUDIT.md). Never applied silently:
# they are printed on the rule page beside the original text.
AUDIT_NOTES: dict[str, str] = {
    "ASTROL-011": "The exception 'if the twelfth lord is in the twelfth house the yoga is not formed' is not "
    "stated at the cited time. The instructor says the 12th lord must be in the 6th or 8th house "
    "and afflicted. Treat the exception as an extraction-pipeline analogy, not a teaching.",
}


@dataclass
class Doc:
    path: str
    doc_type: str
    title: str
    tags: Tags
    summary: str = ""
    sources: list[dict[str, Any]] = field(default_factory=list)
    grounding: str | None = None
    content: str = ""
    has_teaching: bool = True  # False for lessons with no transcript: listed in lessons/, never in topic pages


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80] or "untitled"


def concept_key(name: str) -> str:
    words = re.sub(r"[^a-z0-9 ]+", " ", name.lower()).split()
    return " ".join(w for w in words if w not in {"the", "a", "an", "in", "of", "s"})


class Builder:
    def __init__(self, source: Source) -> None:
        self.src = source
        self.videos = {v.video_id: v for v in source.videos}
        self.docs: list[Doc] = []
        self.rules_by_video: dict[str, list[Ref]] = defaultdict(list)
        self.concepts_by_video: dict[str, list[Ref]] = defaultdict(list)
        self.cases_by_video: dict[str, list[Ref]] = defaultdict(list)
        self.rule_path_by_name: dict[str, str] = {}

    def build(self) -> list[Doc]:
        self._rules()
        self._concepts()
        self._cases()
        self._lessons()
        self._topics()
        self._placements()
        return self.docs

    def _rules(self) -> None:
        for r in self.src.rules:
            video = self.videos[r.video_id]
            text = " ".join([r.name, r.description, *r.conditions, r.interpretation, *r.exceptions])
            g = ground(f"{r.name} {r.description} {' '.join(r.conditions)}", video.transcript, r.timestamp)
            tags = tag(text)
            path = f"rules/{r.rule_id}.md"
            content = render.rule_md(
                path, r, video, g, excerpt(video.transcript, r.timestamp), tags, AUDIT_NOTES.get(r.rule_id)
            )
            self.docs.append(
                Doc(
                    path,
                    "rule",
                    r.name,
                    tags,
                    r.description[:160],
                    [_src(video, r.timestamp)],
                    g.label,
                    content,
                )
            )
            ref = Ref(path, f"{r.name} (`{r.rule_id}`)", r.description[:140])
            self.rules_by_video[r.video_id].append(ref)
            self.rule_path_by_name[r.name.lower()] = path

    def _concepts(self) -> None:
        groups: dict[str, list[tuple[Video, Mapping[str, Any]]]] = defaultdict(list)
        names: dict[str, str] = {}
        for video in self.src.videos:
            for c in (video.extraction or {}).get("concepts") or []:
                key = concept_key(c.get("concept_name", ""))
                if key:
                    groups[key].append((video, c))
                    names.setdefault(key, c["concept_name"].strip())
        for key, items in sorted(groups.items()):
            path = f"concepts/{slug(key)}.md"
            entries, tag_parts = [], []
            for video, c in items:
                ts = c.get("timestamp", "00:00:00")
                fields = ("concept_name", "definition", "detailed_explanation")
                body = " ".join(str(c.get(f, "")) for f in fields)
                entries.append((video, c, ground(body, video.transcript, ts), excerpt(video.transcript, ts)))
                tag_parts.append(tag(body + " " + " ".join(map(str, c.get("rules_and_conditions") or []))))
            tags = merge(*tag_parts)
            best = _best_label([e[2].label for e in entries])
            definition = str(items[0][1].get("definition", ""))[:160]
            sources = [_src(video, c.get("timestamp", "00:00:00")) for video, c, _, _ in entries]
            self.docs.append(
                Doc(
                    path,
                    "concept",
                    names[key],
                    tags,
                    definition,
                    sources,
                    best,
                    render.concept_md(path, names[key], entries, tags),
                )
            )
            for video, _ in items:
                ref = Ref(path, names[key], definition)
                if ref not in self.concepts_by_video[video.video_id]:
                    self.concepts_by_video[video.video_id].append(ref)

    def _cases(self) -> None:
        for case in self.src.cases:
            video = self.videos[case.video_id]
            path = f"case_studies/{case.case_id}.md"
            matched = [
                Ref(self.rule_path_by_name[n.lower()], n)
                for n in case.rules_applied
                if n.lower() in self.rule_path_by_name
            ]
            unmatched = [n for n in case.rules_applied if n.lower() not in self.rule_path_by_name]
            tags = tag(" ".join([case.title, case.inputs, *case.steps, case.conclusion]))
            self.docs.append(
                Doc(
                    path,
                    "case_study",
                    case.title,
                    tags,
                    case.conclusion[:160],
                    [_src(video, case.timestamp)],
                    None,
                    render.case_md(path, case, video, matched, unmatched),
                )
            )
            self.cases_by_video[case.video_id].append(Ref(path, case.title, case.conclusion[:140]))

    def _lessons(self) -> None:
        for video in self.src.videos:
            ex = video.extraction or {}
            primary = tag(" ".join([video.title, str(ex.get("main_topic", "")), *map(str, ex.get("subtopics") or [])]))
            path = render.lesson_path(video)
            content = render.lesson_md(
                path,
                video,
                primary,
                self.rules_by_video[video.video_id],
                self.concepts_by_video[video.video_id],
                self.cases_by_video[video.video_id],
            )
            summary = str(ex.get("main_topic") or ("transcript only" if video.transcript else "no transcript"))
            self.docs.append(
                Doc(
                    path,
                    "lesson",
                    f"Lesson {video.seq}: {video.title}",
                    primary,
                    summary,
                    [_src(video, "00:00:00")],
                    None,
                    content,
                    has_teaching=video.transcript is not None,
                )
            )

    def _knowledge(self) -> list[Doc]:
        """Pages that carry teaching content and may be linked from topic and placement pages."""
        kinds = {"rule", "concept", "case_study", "lesson"}
        return [d for d in self.docs if d.doc_type in kinds and d.has_teaching]

    def _topics(self) -> None:
        knowledge = self._knowledge()
        specs: list[tuple[str, str, str, Any]] = []
        specs += [("planets", p, f"topics/planets/{slug(p)}.md", lambda t, p=p: p in t.planets) for p in PLANETS]
        specs += [
            ("houses", f"House {h}", f"topics/houses/house-{h:02d}.md", lambda t, h=h: h in t.houses)
            for h in range(1, 13)
        ]
        specs += [("signs", s, f"topics/signs/{slug(s)}.md", lambda t, s=s: s in t.signs) for s in SIGNS]
        specs += [
            (
                "themes",
                th.replace("_", " ").title(),
                f"topics/themes/{slug(th)}.md",
                lambda t, th=th: th in t.themes,
            )
            for th in THEMES
        ]
        found_nak = {n for d in knowledge for n in d.tags.nakshatras}
        specs += [
            ("nakshatras", n, f"topics/nakshatras/{slug(n)}.md", lambda t, n=n: n in t.nakshatras)
            for n in NAKSHATRAS
            if n in found_nak
        ]
        yogas = {yoga_key(y): y for d in knowledge for y in d.tags.yogas}
        specs += [
            (
                "yogas",
                name,
                f"topics/yogas/{slug(name)}.md",
                lambda t, key=key: key in {yoga_key(y) for y in t.yogas},
            )
            for key, name in sorted(yogas.items())
        ]
        for kind, title, path, pred in specs:
            self._topic_page(kind, title, path, [d for d in knowledge if pred(d.tags)])

    def _topic_page(self, kind: str, title: str, path: str, docs: list[Doc], intro: str = "") -> None:
        sections = {
            heading: [Ref(d.path, d.title, _summary(d)) for d in docs if d.doc_type == t]
            for heading, t in (
                ("Rules", "rule"),
                ("Concepts", "concept"),
                ("Worked examples", "case_study"),
                ("Lessons", "lesson"),
            )
        }
        intro = intro or (
            f"Everything in the knowledge base tagged **{title}**. "
            "Rules list their source-agreement level; check it before relying on a rule."
        )
        self.docs.append(
            Doc(
                path,
                "topic",
                title,
                Tags(),
                kind,
                content=render.topic_md(path, kind, title, sections, intro),
            )
        )

    def _placements(self) -> None:
        knowledge = self._knowledge()
        keys = sorted({p for d in knowledge for p in d.tags.placements})
        for key in keys:
            who, house = key.split("@")
            if who.startswith("L"):
                title, path = (
                    f"Lord of house {who[1:]} in house {house}",
                    f"placements/lord-{int(who[1:]):02d}-in-house-{int(house):02d}.md",
                )
            else:
                title, path = (
                    f"{who} in house {house}",
                    f"placements/{slug(who)}-in-house-{int(house):02d}.md",
                )
            intro = (
                f"Teachings about **{title}**. The agent opens this page when the computed chart "
                "contains this placement. A placement page is evidence to weigh with the conditions "
                "on each rule, not a verdict."
            )
            self._topic_page("placement", title, path, [d for d in knowledge if key in d.tags.placements], intro)


def _src(video: Video, timestamp: str) -> dict[str, Any]:
    return {"video_id": video.video_id, "lesson_seq": video.seq, "timestamp": timestamp, "url": video.url}


def _best_label(labels: list[str]) -> str:
    order = ["strong", "partial", "unscored_devanagari", "weak", "timestamp_out_of_range", "no_transcript"]
    return min(labels, key=order.index)


def _summary(doc: Doc) -> str:
    agreement = f" [source agreement: {doc.grounding}]" if doc.doc_type == "rule" and doc.grounding else ""
    return (doc.summary[:140] + agreement).strip()


def _prepare_output(out: Path) -> None:
    """Empty `out` for a rebuild. Only a directory that is empty or carries our marker is touched.

    The marker is deleted last, so a cleanup interrupted midway (e.g. a file locked on Windows) still leaves
    a directory the next run is allowed to finish cleaning.
    """
    if out.exists() and any(out.iterdir()) and not (out / MARKER).exists():
        raise RuntimeError(f"Refusing to overwrite {out}: it was not created by this builder")
    out.mkdir(parents=True, exist_ok=True)
    for child in out.iterdir():
        if child.name == MARKER:
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    (out / MARKER).write_text("Generated directory. Edit the builder, not these files.\n", encoding="utf-8")


def write(docs: list[Doc], source: Source, out: Path) -> dict[str, int]:
    _prepare_output(out)
    for d in docs:
        target = out / d.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(d.content, encoding="utf-8")
    from .indexes import write_indexes  # local import keeps index rendering separate from page rendering

    return write_indexes(docs, source, out)


def build_knowledge_base(kb_root: Path, out: Path) -> dict[str, int]:
    source = load_source(kb_root)
    docs = Builder(source).build()
    stats = write(docs, source, out)
    log.info("knowledge base written to %s: %s", out, stats)
    return stats


def manifest_entry(d: Doc) -> dict[str, Any]:
    return {
        "path": d.path,
        "type": d.doc_type,
        "title": d.title,
        "summary": d.summary,
        "grounding": d.grounding,
        "sources": d.sources,
        **render.tags_meta(d.tags),
    }


def dump_manifest(docs: list[Doc], out: Path) -> None:
    entries = [manifest_entry(d) for d in docs]
    (out / "manifest.json").write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
