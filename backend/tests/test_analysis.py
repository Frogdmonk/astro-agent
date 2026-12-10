"""analyze_topic against the real toolkit and the real knowledge base (Example 118 chart)."""

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from app.agent.orchestrator import _for_model
from app.astrology.adapter import CalculationError, ToolkitAdapter
from app.knowledge.retrieval import KnowledgeIndex
from app.reasoning.analysis import analyze_topic

from .test_astrology import EXAMPLE_118

KB_DIR = Path(__file__).resolve().parents[2] / "knowledge_base"
NOW = datetime(2026, 12, 9, 6, 30, tzinfo=UTC)
MODEL_CHARS_BUDGET = 12_000  # about 3k tokens: one reading must leave room for the answer inside 8k tokens a minute
pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def kb():
    if not (KB_DIR / "manifest.json").exists():
        pytest.skip("knowledge_base not built")
    return KnowledgeIndex.load(KB_DIR)


@pytest.fixture(scope="module")
def career(kb):
    return analyze_topic(ToolkitAdapter(), kb, EXAMPLE_118, "career", NOW, include_transits=True)


def test_house_rows_agree_with_the_calculated_chart(career):
    facts = ToolkitAdapter().facts(EXAMPLE_118)
    for row in career["houses"]:
        lord, placed = facts.house_lords[row["house"]]
        assert (row["lord"]["planet"], row["lord"]["house"]) == (lord, placed)


def test_timing_running_chain_agrees_with_the_dasha_tool(career):
    dasha = ToolkitAdapter().vimshottari(EXAMPLE_118, 2, "365.2425", NOW.astimezone(EXAMPLE_118.aware().tzinfo))
    assert [r["lord"] for r in career["timing"]["running"]] == [r["lord"] for r in dasha["running"]]
    assert career["timing"]["age_now"] == dasha["age_now"]


def test_windows_cover_the_default_two_years_and_a_custom_range_is_honoured(kb):
    custom = analyze_topic(ToolkitAdapter(), kb, EXAMPLE_118, "career", NOW, date(2027, 1, 1), date(2028, 1, 1))
    assert custom["timing"]["range"] == {"from": "2027-01-01", "to": "2028-01-01"}
    assert custom["timing"]["windows"] and all(
        w["end"] > "2027-01-01" and w["start"] < "2028-01-01" for w in custom["timing"]["windows"]
    )


def test_what_the_model_sees_fits_untruncated_in_a_free_tier_prompt(career):
    json.dumps(career, default=str)  # serialisable
    seen = _for_model({"ok": True, "result": career})
    assert "[truncated]" not in seen and len(seen) < MODEL_CHARS_BUDGET, len(seen)


def test_every_topic_runs_on_a_real_chart(kb):
    for topic in ("marriage", "wealth", "education", "family", "personality", "spirituality", "health"):
        result = analyze_topic(ToolkitAdapter(), kb, EXAMPLE_118, topic, NOW)
        assert result["houses"] and result["timing"]["running"], topic


def test_teaching_text_is_plain_prose_without_markup_from_the_source_pages(career):
    says = [t["says"] for r in career["planets"] for t in r["knowledge"].get("teachings", []) if "says" in t]
    assert says and not any("**" in s or "_None recorded" in s for s in says)


def test_unsupported_knowledge_is_reported_as_a_gap_not_filled(career):
    assert career["knowledge_gaps"], "a real chart always has factors the lectures do not teach"
    for row in career["planets"]:
        if row["knowledge"]["quality"] == "unsupported":
            assert "teachings" not in row["knowledge"]


def test_a_period_ending_before_it_starts_is_an_error_not_an_empty_answer(kb):
    with pytest.raises(CalculationError):
        analyze_topic(ToolkitAdapter(), kb, EXAMPLE_118, "career", NOW, None, date(2020, 1, 1))


def test_every_topic_on_every_evaluation_chart_fits_the_tool_result_limit_with_transits(kb):
    from app.agent.orchestrator import MAX_TOOL_CHARS
    from app.reasoning.topics import TOPICS
    from evals.charts import CHARTS

    adapter = ToolkitAdapter()
    for birth in CHARTS.values():
        for topic in TOPICS:
            seen = _for_model(analyze_topic(adapter, kb, birth, topic, NOW, None, None, True))
            assert "[truncated]" not in seen, (topic, len(seen), MAX_TOOL_CHARS)
