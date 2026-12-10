import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.agent.tools import MAX_CALLS_PER_REQUEST, REGISTRY, ToolContext, execute, llm_tool_schemas
from app.astrology.adapter import ToolkitAdapter
from app.knowledge.build.build import build_knowledge_base
from app.knowledge.retrieval import KnowledgeIndex, match_key

from .test_astrology import EXAMPLE_118

KB_SOURCE = Path(__file__).resolve().parents[2] / "ASTROLOGY_KNOWLEDGE_BASE"
pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def index(tmp_path_factory):
    if not KB_SOURCE.exists():
        pytest.skip("ASTROLOGY_KNOWLEDGE_BASE not present")
    out = tmp_path_factory.mktemp("kb") / "knowledge_base"
    build_knowledge_base(KB_SOURCE, out)
    return KnowledgeIndex.load(out)


@pytest.fixture
def ctx(index):
    fixed_now = datetime(2026, 12, 8, 12, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    return ToolContext(adapter=ToolkitAdapter(), knowledge=index, birth=EXAMPLE_118, now=lambda: fixed_now)


def test_every_tool_has_a_valid_function_schema():
    schemas = llm_tool_schemas()
    assert {s["function"]["name"] for s in schemas} == set(REGISTRY)
    for s in schemas:
        assert s["type"] == "function" and s["function"]["description"]
        assert s["function"]["parameters"]["type"] == "object"
        json.dumps(s)  # serialisable for the provider APIs


def test_chart_knowledge_reasons_are_backed_by_real_chart_facts(ctx):
    out = execute(ctx, "find_chart_knowledge", {"themes": ["career"]}, reason="career question")
    assert out["ok"], out
    result = out["result"]
    assert result["evidence"], "expected matching teachings for the golden chart"
    keys = ToolkitAdapter().facts(EXAMPLE_118).kb_keys()
    described = {f"{k.split('@')[0]} in house {k.split('@')[1]}" for k in keys if not k.startswith("L")}
    for item in result["evidence"]:
        assert item["citation"] and item["reasons"]
        for reason in item["reasons"]:
            if reason.startswith("chart has ") and "lord" not in reason:
                assert reason.removeprefix("chart has ") in described, reason
    for gap in result["gaps"]:
        assert gap.startswith(("The source material does not establish", "The toolkit detects ")), gap


def test_detected_yogas_are_matched_to_lectures_or_reported_as_gaps(index):
    facts = ToolkitAdapter().facts(EXAMPLE_118)
    result = index.for_chart(facts, limit=200)
    yoga_reasons = {r for e in result.evidence for r in e.reasons if r.startswith("toolkit detects")}
    assert "toolkit detects Budha-Aaditya (conditions met)" in yoga_reasons
    yoga_gaps = [g for g in result.gaps if g.startswith("The toolkit detects")]
    for y in facts.yogas_met:
        matched = f"toolkit detects {y.name} (conditions met)" in yoga_reasons
        gapped = any(g.startswith(f"The toolkit detects {y.name} ") for g in yoga_gaps)
        assert matched != gapped, y.name  # exactly one: taught, or explicitly not covered


def test_search_needs_no_birth_details(index):
    ctx = ToolContext(adapter=ToolkitAdapter(), knowledge=index, birth=None)
    out = execute(ctx, "search_knowledge", {"query": "ninth house luck religion"})
    assert out["ok"] and out["result"]["evidence"]


def test_chart_tool_without_birth_reports_what_is_missing(index):
    ctx = ToolContext(adapter=ToolkitAdapter(), knowledge=index, birth=None)
    out = execute(ctx, "calculate_kundli", {})
    assert out == {
        "ok": False,
        "error": "missing_birth_details",
        "needed": ["date of birth", "time of birth", "birthplace"],
    }


def test_invalid_unknown_and_malformed_calls_fail_safely(ctx):
    assert "invalid arguments" in execute(ctx, "get_vimshottari_dasha", {"depth": 7})["error"]
    assert "unknown tool" in execute(ctx, "delete_everything", {})["error"]
    assert "JSON object" in execute(ctx, "calculate_kundli", "{not json")["error"]
    assert "calculation failed" in execute(ctx, "get_divisional_chart", {"varga": 13})["error"]
    assert [c.ok for c in ctx.log] == [False, False, False, False]


def test_repeated_calls_are_cached_and_logged_with_reason(ctx):
    first = execute(ctx, "calculate_kundli", "{}", reason="ascendant question")
    second = execute(ctx, "calculate_kundli", {}, reason="follow-up")
    assert first == second and first["result"]["ascendant"]["sign"] == "Leo"
    assert [(c.cached, c.reason) for c in ctx.log] == [(False, "ascendant question"), (True, "follow-up")]


def test_call_limit_prevents_runaway_loops(ctx):
    for _ in range(MAX_CALLS_PER_REQUEST):
        execute(ctx, "detect_yogas", {})
    assert "limit" in execute(ctx, "detect_yogas", {})["error"]


def test_dasha_and_transit_tools_use_session_clock(ctx):
    dasha = execute(ctx, "get_vimshottari_dasha", {"depth": 1})["result"]
    assert len(dasha["running"]) == 2
    transit = execute(ctx, "get_transits", {})["result"]
    assert transit["at"].startswith("2026-12-08") and set(transit["planets"]) >= {"Saturn", "Jupiter"}


PARTNER = EXAMPLE_118.model_copy(update={"local_datetime": datetime(1970, 1, 1, 6, 0), "latitude": 28.6139,
                                         "longitude": 77.209})  # fmt: skip


def test_kuja_tool_returns_units_and_the_lectures_own_mangal_dosh_teaching(ctx):
    out = execute(ctx, "get_kuja_dosha", {})
    assert out["ok"] and out["result"]["total_units"] == 107.5
    paths = [e["path"] for e in out["result"]["lecture_teachings"]]
    assert "rules/VEDICA-025.md" in paths  # "Mars in the eighth house is termed Mangal Dosh"


def test_match_tool_needs_partner_and_roles_from_the_session(index):
    no_partner = ToolContext(adapter=ToolkitAdapter(), knowledge=index, birth=EXAMPLE_118)
    assert execute(no_partner, "match_compatibility", {})["error"] == "missing_partner_birth_details"
    no_role = ToolContext(adapter=ToolkitAdapter(), knowledge=index, birth=EXAMPLE_118, partner=PARTNER)
    assert execute(no_role, "match_compatibility", {})["error"] == "missing_roles"


def test_match_tool_assigns_roles_as_the_user_said(index):
    as_groom = ToolContext(adapter=ToolkitAdapter(), knowledge=index, birth=EXAMPLE_118, partner=PARTNER,
                           user_role="groom")  # fmt: skip
    as_bride = ToolContext(adapter=ToolkitAdapter(), knowledge=index, birth=EXAMPLE_118, partner=PARTNER,
                           user_role="bride")  # fmt: skip
    g = execute(as_groom, "match_compatibility", {})["result"]
    b = execute(as_bride, "match_compatibility", {})["result"]
    assert g["groom_kuja_units"] == b["bride_kuja_units"] == 107.5
    assert g["max_points"] == 36 and len(g["kutas"]) == 14


def test_toolkit_and_lecture_yoga_names_match():
    assert match_key("Gaja-Kesari") == match_key("Gajkesari Yoga") == match_key("Gaj Kesari Yog")
    assert match_key("Budha-Aaditya") == match_key("Budha Aditya Yoga")
    assert match_key("Vipareeta_Raaja_base") == match_key("Vipreet Rajyoga")
    assert match_key("daridra_08") == match_key("Daridra Yoga")
    assert match_key("Vipareeta_Raaja_base") != match_key("Harsha Vipreet Rajyoga")


def test_search_uses_hybrid_ranking_and_can_return_transcript_passages_when_it_is_attached(tmp_path):
    from app.knowledge.hybrid import HybridSearch

    from .kbfixture import build, entry

    kb = build(tmp_path, [entry("rule", "R-1", "Saturn in 10", "strong", [10], ["Saturn"], ["career"])])
    assert [e.title for e in kb.search("Saturn", 3)] == ["Saturn in 10"]  # legacy keyword search, no hybrid attached
    kb.hybrid = HybridSearch.build(kb, None)
    found = kb.search("saturn career", 3)
    assert found and found[0].title == "Saturn in 10" and "keyword match" in found[0].reasons


def test_loading_with_an_unavailable_embedder_falls_back_to_keyword_ranking(tmp_path):
    from .kbfixture import build, entry

    kb = build(tmp_path, [entry("rule", "R-1", "Saturn in 10", "strong", [10], ["Saturn"])])
    loaded = KnowledgeIndex.load(tmp_path, embedding_model="not/a-real-model")
    assert loaded.hybrid is not None and loaded.hybrid.embedder is None
    assert kb.search("Saturn", 1)


def test_chart_knowledge_grades_dasha_lords_and_dispositors_and_reports_gaps(ctx):
    out = execute(ctx, "find_chart_knowledge", {"themes": ["career"]}, reason="career question")
    assert out["ok"], out
    factors = out["result"]["factors"]
    kinds = [f["kind"] for f in factors]
    assert kinds.count("dasha_lord") == 3 and kinds.count("dispositor") == 1
    facts = ToolkitAdapter().facts(EXAMPLE_118)
    for f in factors:
        assert f["house"] == facts.planets[f["planet"]].house  # placements come from the calculation
        assert f["knowledge"]["quality"] in {"strong", "moderate", "limited", "unsupported"}
        if f["knowledge"]["quality"] == "unsupported":
            assert f["gap"].startswith("The source material does not establish")
            assert not f["knowledge"].get("teachings")
    assert {f["gap"] for f in factors if "gap" in f} <= set(out["result"]["gaps"])


def test_topic_dates_outside_the_supported_span_are_rejected_without_raising(ctx):
    out = execute(ctx, "analyze_chart_topic", {"topic": "career", "from_date": "9999-12-20"}, reason="x")
    assert out["ok"] is False
