import json
from pathlib import Path

import pytest

from app.knowledge.build.build import MARKER, build_knowledge_base

KB_SOURCE = Path(__file__).resolve().parents[2] / "ASTROLOGY_KNOWLEDGE_BASE"
pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if not KB_SOURCE.exists():
        pytest.skip("ASTROLOGY_KNOWLEDGE_BASE not present")
    out = tmp_path_factory.mktemp("kb") / "knowledge_base"
    return out, build_knowledge_base(KB_SOURCE, out)


def test_counts_match_the_source(built):
    _, stats = built
    assert stats["videos"] == 148
    assert stats["transcripts"] == 131
    assert stats["extracted"] == 111
    assert stats["no_transcript"] == 17
    assert stats["lessons"] == 148
    assert stats["rules"] == 82
    assert stats["case_studies"] == 54


def test_every_manifest_entry_exists_and_cites_a_source(built):
    out, _ = built
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    for entry in manifest:
        assert (out / entry["path"]).is_file(), entry["path"]
        if entry["type"] in {"rule", "concept", "case_study"}:
            assert entry["sources"], entry["path"]


def test_lessons_without_transcript_say_so_and_contain_no_content(built):
    out, _ = built
    page = (out / "lessons" / "045-QdQr5o3D-kk.md").read_text(encoding="utf-8")
    assert 'status: "no_transcript"' in page
    assert "nothing has been fabricated" in page
    assert "## Transcript" not in page


def test_topic_pages_never_link_lessons_without_transcript(built):
    out, _ = built
    empty_lessons = [
        p.name for p in (out / "lessons").glob("*.md") if 'status: "no_transcript"' in p.read_text("utf-8")
    ]
    assert len(empty_lessons) == 17
    for page in [*(out / "topics").rglob("*.md"), *(out / "placements").glob("*.md")]:
        text = page.read_text("utf-8")
        assert not any(name in text for name in empty_lessons), page


def test_audit_note_is_shown_beside_original_rule(built):
    out, _ = built
    page = (out / "rules" / "ASTROL-011.md").read_text(encoding="utf-8")
    assert "**Audit note:**" in page
    assert "twelfth" in page.lower()  # original text is kept, not rewritten


def test_placement_page_exists_for_lesson_title(built):
    out, _ = built
    page = (out / "placements" / "moon-in-house-09.md").read_text(encoding="utf-8")
    assert "Lesson 85" in page


def test_rebuild_is_idempotent_and_guarded(built, tmp_path):
    out, stats = built
    assert build_knowledge_base(KB_SOURCE, out) == stats
    foreign = tmp_path / "not_ours"
    foreign.mkdir()
    (foreign / "keep.txt").write_text("x")
    with pytest.raises(RuntimeError):
        build_knowledge_base(KB_SOURCE, foreign)
    assert (foreign / "keep.txt").exists() and not (foreign / MARKER).exists()


def test_rebuild_recovers_after_interrupted_cleanup(built, tmp_path):
    out = tmp_path / "kb"
    out.mkdir()  # an empty leftover directory (e.g. cleanup was interrupted) is safe to build into
    stats = build_knowledge_base(KB_SOURCE, out)
    assert stats == built[1]
    (out / "rules" / "PLANET-001.md").unlink()  # partial cleanup: marker still present
    assert build_knowledge_base(KB_SOURCE, out) == stats
    assert (out / "rules" / "PLANET-001.md").exists()
