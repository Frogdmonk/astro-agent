"""Run evaluation cases against a real model, with the new pipeline or the old one, and score them by code.

    uv run python -m evals.live --variant new --provider gemini --chart bengaluru1990 --cases career,marriage

Uses the configured free-tier provider (keys come from backend/.env via Settings; nothing is printed or stored
about them). Results, with the answers, go to evals/results/.
"""

import argparse
import json
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.agent import orchestrator
from app.agent.tools import ToolContext
from app.api.main import build_models
from app.astrology.adapter import ToolkitAdapter
from app.config import Settings
from app.knowledge.retrieval import KnowledgeIndex
from app.reasoning.topics import TOPICS
from app.reasoning.validator import DashaRecord

from .baseline import OLD_NOTE, OLD_TOOLS, baseline_prompt
from .charts import CHARTS
from .dataset import CASES, EvalCase
from .metrics import chart_anchors, score_answer

RESULTS = Path(__file__).parent / "results"
PAUSE_S = 65  # a free tier's per-minute token allowance


def selection_score(case: EvalCase, used: set[str]) -> float:
    ok = case.required <= used and (not case.allowed or used <= (case.allowed | case.required))
    return float(ok)


def truth_dasha(adapter: ToolkitAdapter, birth, now: datetime) -> DashaRecord:
    local = now.astimezone(birth.aware().tzinfo)
    return DashaRecord.from_results([("get_vimshottari_dasha", adapter.vimshottari(birth, 2, "365.2425", local))])


def run_case(case: EvalCase, chart: str, variant: str, model, kb, adapter, budget: int | None) -> dict[str, Any]:
    birth, now = CHARTS[chart], datetime.now(UTC)
    ctx = ToolContext(adapter, kb, birth if case.personal else None, now=lambda: now)
    allowed = OLD_TOOLS if variant == "old" else None
    started, events = (
        time.time(),
        list(orchestrator.run(ctx, model, [{"role": "user", "content": case.question}], allowed, token_budget=budget)),
    )
    answer = next((e for e in events if e["type"] == "answer"), None)
    tools = [e for e in events if e["type"] == "tool" and e["ok"]]
    out: dict[str, Any] = {"case": case.id, "chart": chart, "variant": variant, "seconds": round(time.time() - started),
                           "tools": [t["name"] for t in tools], "error": next(
                               (e["message"] for e in events if e["type"] == "error"), None)}  # fmt: skip
    if answer is None:
        return out
    out["answer"], out["selection"] = answer["text"], selection_score(case, set(out["tools"]))
    if case.personal:
        facts = adapter.facts(birth)
        topic = TOPICS.get(case.topic or "career")
        dasha = truth_dasha(adapter, birth, now)
        anchors = chart_anchors(facts, topic.house_numbers[0], dasha.running.get("mahadasha"))
        matrix = next((t["result"] for t in tools if t["name"] == "analyze_chart_topic"), None)
        seen = orchestrator._lessons_in([t["result"] for t in tools])
        out["scores"] = asdict(score_answer(answer["text"], facts, dasha, seen, anchors, matrix, answer["usage"],
                                            case.time_question))  # fmt: skip
        out["claim_issues"] = answer["claims"]["mismatches"]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=("new", "old"), required=True)
    ap.add_argument("--provider", choices=("groq", "gemini", "glm", "huggingface"), default="groq")
    ap.add_argument("--chart", choices=sorted(CHARTS), default="bengaluru1990")
    ap.add_argument("--cases", default=",".join(c.id for c in CASES))
    args = ap.parse_args()
    settings = Settings()
    model = build_models(settings)[args.provider]
    budget = {
        "groq": settings.groq_tokens_per_answer,
        "gemini": settings.gemini_tokens_per_answer,
        "glm": settings.glm_tokens_per_answer,
        "huggingface": settings.hf_tokens_per_answer,
    }[args.provider]
    kb, adapter = KnowledgeIndex.load(settings.knowledge_dir), ToolkitAdapter()
    if args.variant == "old":
        orchestrator.SYSTEM_PROMPT = baseline_prompt()
        orchestrator._context_note = lambda ctx: (  # the old context note, for a like-for-like prompt
            f"Today is {ctx.now().date().isoformat()}. "
            + (OLD_NOTE.format(p=ctx.birth.time_precision) if ctx.birth else "No birth profile is selected.")
        )
    wanted, results = args.cases.split(","), []
    for case in (c for c in CASES if c.id in wanted):
        results.append(run_case(case, args.chart, args.variant, model, kb, adapter, budget))
        print(json.dumps({k: v for k, v in results[-1].items() if k != "answer"}, default=str), flush=True)
        time.sleep(PAUSE_S if args.provider == "groq" else 5)
    RESULTS.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = RESULTS / f"{stamp}-{args.variant}-{args.provider}-{args.chart}.json"
    path.write_text(json.dumps(results, indent=1, default=str), encoding="utf-8")
    print("saved", path)


if __name__ == "__main__":
    main()
