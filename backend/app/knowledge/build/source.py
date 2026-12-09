"""Typed, read-only loader for the original ASTROLOGY_KNOWLEDGE_BASE directory.

Status fields in the source catalog are unreliable (see docs/KNOWLEDGE_BASE_AUDIT.md), so availability is
recomputed from the files that actually exist.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

DEVANAGARI = re.compile(r"[ऀ-ॿ]")


@dataclass(frozen=True)
class Segment:
    start: float
    duration: float
    text: str


@dataclass(frozen=True)
class Transcript:
    video_id: str
    language: str
    segments: tuple[Segment, ...]

    @cached_property
    def script(self) -> str:
        text = " ".join(s.text for s in self.segments)
        dev = len(DEVANAGARI.findall(text))
        latin = sum(c.isascii() and c.isalpha() for c in text)
        return "devanagari" if dev > latin else "latin"

    @property
    def end(self) -> float:
        last = self.segments[-1]
        return last.start + last.duration


@dataclass(frozen=True)
class Video:
    seq: int
    video_id: str
    title: str
    url: str
    duration_s: int
    transcript: Transcript | None
    extraction: Mapping[str, Any] | None


@dataclass(frozen=True)
class Rule:
    rule_id: str
    name: str
    domain: str
    description: str
    conditions: tuple[str, ...]
    interpretation: str
    exceptions: tuple[str, ...]
    dependencies: tuple[str, ...]
    video_id: str
    timestamp: str


@dataclass(frozen=True)
class CaseStudy:
    case_id: str
    title: str
    category: str
    inputs: str
    steps: tuple[str, ...]
    rules_applied: tuple[str, ...]
    conclusion: str
    video_id: str
    timestamp: str


@dataclass(frozen=True)
class ConflictNote:
    topic: str
    seq: int
    statement: str


@dataclass(frozen=True)
class Source:
    root: Path
    videos: tuple[Video, ...]
    rules: tuple[Rule, ...]
    cases: tuple[CaseStudy, ...]
    conflicts: tuple[ConflictNote, ...]
    glossary_md: str


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _clean_list(values: Any) -> tuple[str, ...]:
    """Drop placeholder entries such as 'None specified.' that carry no information."""
    if isinstance(values, str):
        values = [values]
    items = (str(v).strip() for v in (values or []))
    return tuple(v for v in items if v and v.lower().rstrip(".") not in {"none", "none specified", "n/a"})


def _load_transcripts(root: Path) -> dict[str, Transcript]:
    out: dict[str, Transcript] = {}
    for p in sorted((root / "00_RAW_TRANSCRIPTS").glob("*.json")):
        d = _read(p)
        segs = tuple(Segment(float(s["start"]), float(s["duration"]), s["text"]) for s in d["segments"])
        if segs:
            out[d["video_id"]] = Transcript(d["video_id"], d.get("language", ""), segs)
    return out


def _load_extractions(root: Path) -> dict[str, Mapping[str, Any]]:
    out: dict[str, Mapping[str, Any]] = {}
    for p in sorted((root / "00_EXTRACTED_RAW").glob("*.json")):
        d = _read(p)
        out[d["video_metadata"]["video_id"]] = d
    return out


_CONFLICT_RE = re.compile(r"^- \*\*(?P<topic>.+?)\*\* \(Seq (?P<seq>\d+)\): (?P<statement>.+)$")


def load_source(root: Path) -> Source:
    transcripts = _load_transcripts(root)
    extractions = _load_extractions(root)
    videos = tuple(
        Video(
            seq=int(v["sequence_number"]),
            video_id=v["video_id"],
            title=v["title"].strip(),
            url=v["url"],
            duration_s=int(v.get("duration_seconds") or 0),
            transcript=transcripts.get(v["video_id"]),
            extraction=extractions.get(v["video_id"]),
        )
        for v in _read(root / "00_SOURCE_CATALOG" / "video_index.json")
    )
    rules = tuple(
        Rule(
            rule_id=r["rule_id"],
            name=r["rule_name"].strip(),
            domain=r.get("domain", ""),
            description=r.get("description", "").strip(),
            conditions=_clean_list(r.get("conditions")),
            interpretation=r.get("interpretation", "").strip(),
            exceptions=_clean_list(r.get("exceptions")),
            dependencies=_clean_list(r.get("dependencies")),
            video_id=r["source"]["video_id"],
            timestamp=r["source"]["timestamp"],
        )
        for r in _read(root / "11_ASTROLOGICAL_RULES" / "all_rules.json")
    )
    cases = tuple(
        CaseStudy(
            case_id=c["case_id"],
            title=c["example_title"].strip(),
            category=c.get("category", ""),
            inputs=str(c.get("inputs", "")).strip(),
            steps=_clean_list(c.get("analytical_steps")),
            rules_applied=_clean_list(c.get("rules_applied")),
            conclusion=str(c.get("conclusion", "")).strip(),
            video_id=c["source"]["video_id"],
            timestamp=c["source"]["timestamp"],
        )
        for c in _read(root / "12_CASE_STUDIES" / "case_studies.json")
    )
    conflict_text = (root / "14_AI_AGENT_GUIDANCE" / "conflict_resolution.md").read_text(encoding="utf-8")
    conflicts = tuple(
        ConflictNote(m["topic"], int(m["seq"]), m["statement"])
        for m in (_CONFLICT_RE.match(line.strip()) for line in conflict_text.splitlines())
        if m
    )
    glossary = (root / "15_GLOSSARY" / "terminology.md").read_text(encoding="utf-8")
    return Source(root, videos, rules, cases, conflicts, glossary)
