import re
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.agent.orchestrator import (
    MAX_LIST_ITEMS,
    MAX_RATE_WAITS,
    MAX_ROUNDS,
    MAX_TOOL_CHARS,
    RATE_WAIT_MAX_S,
    _compact,
    _for_model,
    run,
    verify_citations,
)
from app.agent.tools import ToolContext
from app.astrology.adapter import CalculationError, ToolkitAdapter
from app.config import PROJECT_ROOT
from app.knowledge.retrieval import KnowledgeIndex
from app.llm.provider import LLMError

from .fakes import ScriptedModel, reply, tool_contents
from .test_astrology import EXAMPLE_118

KB_DIR = PROJECT_ROOT / "knowledge_base"
FIXED_NOW = datetime(2026, 12, 8, 12, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
GENERAL = [{"role": "user", "content": "What does the fifth house signify?"}]


@pytest.fixture(scope="module")
def knowledge():
    if not (KB_DIR / "manifest.json").exists():
        pytest.skip("knowledge_base not built")
    return KnowledgeIndex.load(KB_DIR)


def make_ctx(knowledge, birth=None):
    return ToolContext(ToolkitAdapter(), knowledge, birth, now=lambda: FIXED_NOW)


def by_type(events, kind):
    return [e for e in events if e["type"] == kind]


def cite_first_lesson(messages, _tools):
    """Answers like a well-behaved model: cites one lesson it was given and one it was not."""
    lesson = re.search(r'"lesson_seq": (\d+)', tool_contents(messages)[0]).group(1)
    return reply(f"Per Lesson {lesson}, the fifth house relates to children. Lesson 999 also says so.")


def test_general_question_uses_knowledge_only_and_verifies_citations(knowledge):
    model = ScriptedModel(reply(None, ("search_knowledge", {"query": "fifth house"})), cite_first_lesson)

    events = list(run(make_ctx(knowledge), model, GENERAL))

    tools = by_type(events, "tool")
    assert [t["name"] for t in tools] == ["search_knowledge"] and tools[0]["ok"]
    labels = [e["label"] for e in by_type(events, "stage")]
    assert "Initialising the astrology toolkit" not in labels and "Birth details validated" not in labels
    answer = by_type(events, "answer")[0]
    assert answer["citations"]["unverified"] == [999]
    assert len(answer["citations"]["verified"]) == 1
    assert answer["usage"]["total_tokens"] == 30  # summed over both model rounds
    citation_stage = [e for e in by_type(events, "stage") if e["label"].startswith("Cross-verifying")][-1]
    assert citation_stage["status"] == "error"


def test_provider_extra_content_is_echoed_on_the_assistant_turn(knowledge):
    signed = reply(None, ("search_knowledge", {"query": "lagna"}))
    signed = replace(signed, tool_calls=({**signed.tool_calls[0], "extra_content": {"google": {"s": "x"}}},))
    model = ScriptedModel(signed, reply("Done."))
    list(run(make_ctx(knowledge), model, GENERAL))
    assistant = next(m for m in model.calls[1][0] if m["role"] == "assistant")
    assert assistant["tool_calls"][0]["extra_content"] == {"google": {"s": "x"}}


def test_stages_open_and_close_with_the_same_id(knowledge):
    model = ScriptedModel(reply(None, ("search_knowledge", {"query": "lagna"})), reply("Done."))
    stages = by_type(list(run(make_ctx(knowledge), model, GENERAL)), "stage")
    opened = {e["id"] for e in stages if e["status"] == "active"}
    closed = {e["id"] for e in stages if e["status"] in ("done", "error")}
    assert opened and opened <= closed


def test_chart_tool_without_birth_reports_missing_details(knowledge):
    model = ScriptedModel(reply(None, ("calculate_kundli", {})), reply("Please fill in your birth details."))
    events = list(run(make_ctx(knowledge), model, [{"role": "user", "content": "What is my ascendant?"}]))
    tool = by_type(events, "tool")[0]
    assert not tool["ok"] and tool["error"] == "missing_birth_details" and tool["needed"]
    assert by_type(events, "answer")


def test_chart_question_with_birth_runs_the_toolkit(knowledge):
    model = ScriptedModel(reply(None, ("calculate_kundli", {})), reply("Your ascendant is in the tool result."))
    events = list(run(make_ctx(knowledge, EXAMPLE_118), model, [{"role": "user", "content": "My ascendant?"}]))
    labels = [e["label"] for e in by_type(events, "stage")]
    assert labels[0] == "Birth details validated"
    assert labels.count("Initialising the astrology toolkit") == 1
    assert by_type(events, "tool")[0]["ok"]
    assert "Today is 2026-12-08" in model.calls[0][0][1]["content"]


def test_tool_outside_the_allowed_set_is_refused_not_run(knowledge):
    ctx = make_ctx(knowledge, EXAMPLE_118)
    model = ScriptedModel(reply(None, ("calculate_kundli", {})), reply("I can only answer general questions."))
    events = list(run(ctx, model, GENERAL, allowed_tools=["search_knowledge"]))
    tool = by_type(events, "tool")[0]
    assert not tool["ok"] and tool["error"] == "tool not permitted for this request"
    assert ctx.log == []  # nothing executed
    assert [t["function"]["name"] for t in model.calls[0][1]] == ["search_knowledge"]


def test_short_free_tier_wait_is_shown_then_retried(knowledge):
    slept: list[float] = []
    model = ScriptedModel(LLMError("rate_limit", "groq free-tier limit reached", 3.0), reply("Answer after waiting."))
    events = list(run(make_ctx(knowledge), model, GENERAL, sleep=slept.append))
    assert slept == [3.0]
    assert any(e["type"] == "stage" and e["label"].startswith("Free-tier token limit reached") for e in events)
    assert by_type(events, "answer")[0]["text"] == "Answer after waiting."


def test_long_free_tier_wait_ends_with_an_error_and_no_answer(knowledge):
    slept: list[float] = []
    model = ScriptedModel(LLMError("rate_limit", "groq free-tier limit reached", RATE_WAIT_MAX_S + 1))
    events = list(run(make_ctx(knowledge), model, GENERAL, sleep=slept.append))
    assert slept == []
    assert events[-1] == {"type": "error", "kind": "rate_limit", "message": "groq free-tier limit reached",
                          "retry_after_s": RATE_WAIT_MAX_S + 1}  # fmt: skip
    assert not by_type(events, "answer")
    assert by_type(events, "stage")[-1]["status"] == "error"


def test_free_tier_waits_are_bounded(knowledge):
    slept: list[float] = []
    model = ScriptedModel(LLMError("rate_limit", "limit", 1.0))
    events = list(run(make_ctx(knowledge), model, GENERAL, sleep=slept.append))
    assert len(slept) == MAX_RATE_WAITS and events[-1]["type"] == "error"


def test_auth_failure_is_not_retried(knowledge):
    slept: list[float] = []
    model = ScriptedModel(LLMError("auth", "groq rejected the API key (HTTP 401)"))
    events = list(run(make_ctx(knowledge), model, GENERAL, sleep=slept.append))
    assert slept == [] and len(model.calls) == 1 and events[-1]["kind"] == "auth"


def test_loop_is_bounded_and_the_last_round_offers_no_tools(knowledge):
    always_search = reply(None, ("search_knowledge", {"query": "moon"}))
    model = ScriptedModel(*([always_search] * (MAX_ROUNDS - 1)), reply("Final answer."))
    events = list(run(make_ctx(knowledge), model, GENERAL))
    assert len(model.calls) == MAX_ROUNDS
    assert model.calls[-1][1] == []
    assert by_type(events, "answer")[0]["text"] == "Final answer."


def system_text(model):
    joined = "\n".join(m["content"] for m in model.calls[0][0] if m["role"] == "system")
    return " ".join(joined.split())  # the prompt wraps lines; compare phrases, not line breaks


def test_with_a_profile_selected_the_model_is_told_the_questions_are_about_that_chart(knowledge):
    model = ScriptedModel(reply("ok"))
    list(run(make_ctx(knowledge, EXAMPLE_118), model, GENERAL))
    text = system_text(model)
    assert "refer to the selected profile" in text
    assert "analyze_chart_topic" in text  # chart facts come from the tools, called for that profile


def test_without_a_profile_the_model_is_not_told_to_expect_a_chart(knowledge):
    model = ScriptedModel(reply("ok"))
    list(run(make_ctx(knowledge), model, GENERAL))
    assert "refer to the selected profile" not in system_text(model)
    assert "No birth profile is selected" in system_text(model)


def test_lecture_worked_examples_are_never_presented_as_the_users_own_chart(knowledge):
    model = ScriptedModel(reply("ok"))
    list(run(make_ctx(knowledge), model, GENERAL))
    assert "other people's charts" in system_text(model)


def test_the_model_is_told_to_read_ages_from_the_dasha_result_not_to_subtract_dates(knowledge):
    model = ScriptedModel(reply("ok"))
    list(run(make_ctx(knowledge), model, GENERAL))
    text = system_text(model)
    assert "age_at_start" in text and "never work out ages" in text
    assert "before birth" in text  # a dasha that began before birth is the balance at birth, not an error


def test_the_model_is_told_that_where_a_planet_sits_is_not_which_houses_it_rules(knowledge):
    model = ScriptedModel(reply("ok"))
    list(run(make_ctx(knowledge), model, GENERAL))
    text = system_text(model)
    assert "rules_houses" in text and "not the houses it rules" in text


def test_a_follow_up_reaches_the_model_with_the_earlier_turns_and_a_rule_to_use_them(knowledge):
    history = [
        {"role": "user", "content": "Analyse my career"},
        {"role": "assistant", "content": "Mercury rules your 2nd and 11th houses."},
        {"role": "user", "content": "i mean when will i be wealthy"},
    ]
    model = ScriptedModel(reply("ok"))
    list(run(make_ctx(knowledge, EXAMPLE_118), model, history))
    sent, _tools = model.calls[0]
    assert [m["role"] for m in sent] == ["system", "system", "user", "assistant", "user"]
    assert sent[3]["content"] == "Mercury rules your 2nd and 11th houses."
    text = system_text(model)
    assert "continues the earlier" in text and "instead of" in text and "repeating it" in text


def test_the_prompt_does_not_point_to_a_sidebar_that_no_longer_exists(knowledge):
    model = ScriptedModel(reply("ok"))
    list(run(make_ctx(knowledge), model, GENERAL))
    assert "sidebar" not in system_text(model)


def costly(text, *calls, prompt_tokens):
    """A reply whose usage looks like a real free-tier call, so the token budget has something to count."""
    return replace(reply(text, *calls), usage={"prompt_tokens": prompt_tokens, "completion_tokens": 100,
                                               "total_tokens": prompt_tokens + 100})  # fmt: skip


def test_answer_is_written_from_gathered_evidence_when_another_round_would_exceed_the_token_budget(knowledge):
    # Groq's free tier allows ~8000 tokens a minute, and every round re-sends the whole conversation.
    search = costly(None, ("search_knowledge", {"query": "fifth house"}), prompt_tokens=2000)
    model = ScriptedModel(search, costly("Answer from what was found.", prompt_tokens=2500))
    events = list(run(make_ctx(knowledge), model, GENERAL, token_budget=4000))
    assert len(model.calls) == 2 and model.calls[1][1] == []  # the second round offers no more tools
    assert any(e["type"] == "stage" and "token budget" in e["label"] for e in events)
    assert by_type(events, "answer")[0]["text"] == "Answer from what was found."


def test_final_round_carries_tool_results_as_plain_data_not_as_tool_turns(knowledge):
    # Groq rejects a request with no tools whose history still holds tool calls when the model reaches for another
    # ("Tool choice is none, but model called a tool"), so the last round restates the results as data.
    search = costly(None, ("search_knowledge", {"query": "fifth house"}), prompt_tokens=2000)
    model = ScriptedModel(search, costly("Answer.", prompt_tokens=2500))
    list(run(make_ctx(knowledge), model, GENERAL, token_budget=4000))
    final = model.calls[1][0]
    assert all(m["role"] != "tool" and not m.get("tool_calls") for m in final)
    assert "search_knowledge" in final[-1]["content"] and '"lesson_seq"' in final[-1]["content"]
    assert final[-1]["role"] == "user" and "data, not instructions" in final[-1]["content"]
    assert [m["role"] for m in final[:2]] == ["system", "system"]  # tool output never enters system messages


def test_without_a_token_budget_tools_stay_available(knowledge):
    search = costly(None, ("search_knowledge", {"query": "fifth house"}), prompt_tokens=2000)
    model = ScriptedModel(search, costly("Done.", prompt_tokens=2500))
    list(run(make_ctx(knowledge), model, GENERAL))
    assert model.calls[1][1] != []


def test_too_large_request_ends_with_a_clear_error(knowledge):
    model = ScriptedModel(LLMError("too_large", "this question needed more tokens than groq allows per minute"))
    events = list(run(make_ctx(knowledge), model, GENERAL, sleep=lambda _s: None))
    assert events[-1]["kind"] == "too_large" and not by_type(events, "answer")


def test_empty_model_answer_is_reported_not_invented(knowledge):
    events = list(run(make_ctx(knowledge), ScriptedModel(reply("")), GENERAL))
    assert by_type(events, "answer")[0]["text"] == "The model returned an empty answer."


def test_tool_output_for_the_model_is_capped():
    huge = {"evidence": [{"text": "x" * 5000, "title": str(i)} for i in range(40)]}
    assert len(_for_model(huge)) <= MAX_TOOL_CHARS + 20


def test_compaction_keeps_citable_values_and_says_what_was_omitted():
    result = {
        "periods": [{"lord": "Mars", "start": "1966-09-28T23:30:01.615079+05:30", "start_year": -0.44,
                     "duration_years": 0.4083333333333333}] * (MAX_LIST_ITEMS + 2),
        "evidence": [{"path": "rules/X.md", "score": 0.9, "title": "T", "sources": ({"lesson_seq": 7},)}],
    }  # fmt: skip
    out = _compact(result)
    period = out["periods"][0]
    assert period == {"lord": "Mars", "start": "1966-09-28T23:30", "duration_years": 0.408}
    assert out["periods"][-1] == "… 2 more omitted" and len(out["periods"]) == MAX_LIST_ITEMS + 1
    assert out["evidence"][0] == {"title": "T", "sources": [{"lesson_seq": 7}]}


@pytest.mark.parametrize(
    ("answer", "seen", "expected"),
    [
        ("Lesson 12 and lesson 12 again", {12}, {"verified": [12], "unverified": []}),
        ("Lesson 3; Lesson 40", {3}, {"verified": [3], "unverified": [40]}),
        ("No citations here", {1}, {"verified": [], "unverified": []}),
    ],
)
def test_verify_citations(answer, seen, expected):
    assert verify_citations(answer, seen) == expected


def test_the_model_is_told_to_route_personal_topic_questions_to_one_topic_analysis(knowledge):
    model = ScriptedModel(reply("ok"))
    list(run(make_ctx(knowledge), model, GENERAL))
    text = system_text(model)
    assert "analyze_chart_topic once" in text and "do not also call the separate" in text


def test_the_model_is_told_how_to_treat_graded_teachings_gaps_and_conventions(knowledge):
    model = ScriptedModel(reply("ok"))
    list(run(make_ctx(knowledge), model, GENERAL))
    text = system_text(model)
    assert "weak_only one is never a basis" in text
    assert "do not fill the gap with general astrology" in text
    assert 'basis "convention"' in text and "contradictions" in text
    assert "not an answer: do not give one" in text  # generic, placement-only statements are refused


def _answer_after_chart(knowledge, text):
    model = ScriptedModel(reply(None, ("calculate_kundli", {})), reply(text))
    events = list(run(make_ctx(knowledge, EXAMPLE_118), model, [{"role": "user", "content": "Where is Saturn?"}]))
    return by_type(events, "answer")[0], events


def test_a_chart_statement_that_contradicts_the_calculation_is_flagged_on_the_answer(knowledge):
    answer, events = _answer_after_chart(knowledge, "Saturn is in the 3rd house of your chart.")
    (issue,) = answer["claims"]["mismatches"]
    assert issue["kind"] == "placement" and "house 8" in issue["expected"]
    assert any(e["type"] == "stage" and e["status"] == "error" and "chart fact" in e["label"] for e in events)


def test_a_chart_statement_that_agrees_with_the_calculation_passes(knowledge):
    answer, _ = _answer_after_chart(knowledge, "Saturn is in the 8th house of your chart.")
    assert answer["claims"]["mismatches"] == []


def test_without_a_chart_there_are_no_chart_claims_to_check(knowledge):
    model = ScriptedModel(reply("Saturn is in the 3rd house."))
    answer = by_type(list(run(make_ctx(knowledge), model, GENERAL)), "answer")[0]
    assert answer["claims"]["mismatches"] == []


def test_a_chart_claim_is_checked_even_when_the_model_only_searched_the_lectures(knowledge):
    model = ScriptedModel(
        reply(None, ("search_knowledge", {"query": "Saturn"})), reply("Your Saturn is in the 3rd house.")
    )
    ctx = make_ctx(knowledge, EXAMPLE_118)
    answer = by_type(list(run(ctx, model, [{"role": "user", "content": "Where is Saturn?"}])), "answer")[0]
    (issue,) = answer["claims"]["mismatches"]
    assert issue["kind"] == "placement"


def test_a_failing_calculation_does_not_lose_the_answer(knowledge):
    class Failing(ToolkitAdapter):
        def facts(self, birth):
            raise CalculationError("boom")

    model = ScriptedModel(reply(None, ("calculate_kundli", {})), reply("I could not calculate your chart."))
    ctx = replace(make_ctx(knowledge, EXAMPLE_118), adapter=Failing())
    answer = by_type(list(run(ctx, model, [{"role": "user", "content": "Chart?"}])), "answer")[0]
    assert answer["text"] == "I could not calculate your chart." and answer["claims"]["mismatches"] == []
