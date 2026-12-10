"""Deterministic retrieval comparison, no model and no network: the old chart-knowledge lookup against the topic matrix.

Relevance of an item = its knowledge-base tags name the topic's theme or one of the topic's houses. Run:
    uv run python -m evals.offline
"""

from datetime import UTC, datetime

from app.agent.orchestrator import MAX_LIST_ITEMS
from app.astrology.adapter import ToolkitAdapter
from app.config import PROJECT_ROOT
from app.knowledge.retrieval import TEACHING_TYPES, KnowledgeIndex
from app.reasoning.analysis import analyze_topic
from app.reasoning.topics import TOPICS

from .charts import CHARTS

NOW = datetime(2026, 12, 9, 6, 30, tzinfo=UTC)


def relevant(entry: dict, topic) -> bool:
    return topic.name in entry["themes"] or bool(set(entry["houses"]) & set(topic.house_numbers))


def old_items(kb: KnowledgeIndex, adapter: ToolkitAdapter, birth, topic) -> list[dict]:
    """What the model saw before: the first MAX_LIST_ITEMS teachings of find_chart_knowledge(themes=[topic])."""
    result = kb.for_chart(adapter.facts(birth), (topic.name,))
    by_path = {e["path"]: e for e in kb.entries}
    return [by_path[e.path] for e in result.evidence if e.doc_type in TEACHING_TYPES][:MAX_LIST_ITEMS]


def new_items(kb: KnowledgeIndex, matrix: dict) -> list[dict]:
    ids = {t["id"] for row in (*matrix["houses"], *matrix["planets"]) for t in row["knowledge"].get("teachings", [])}
    return [e for e in kb.entries if e["path"].rsplit("/", 1)[-1].removesuffix(".md") in ids]


def share(items: list[dict], topic) -> str:
    return f"{sum(relevant(e, topic) for e in items)}/{len(items)}"


def main() -> None:
    kb, adapter = KnowledgeIndex.load(PROJECT_ROOT / "knowledge_base"), ToolkitAdapter()
    print(f"{'chart':14} {'topic':12} {'old relevant':>13} {'new relevant':>13} {'new gaps':>9} {'new exact':>10}")
    totals = [0, 0, 0, 0]
    for name, birth in CHARTS.items():
        for topic in TOPICS.values():
            matrix = analyze_topic(adapter, kb, birth, topic.name, NOW)
            old, new = old_items(kb, adapter, birth, topic), new_items(kb, matrix)
            rows = (*matrix["houses"], *matrix["planets"])
            exact = sum(r["knowledge"].get("basis") == "exact" for r in rows)
            print(
                f"{name:14} {topic.name:12} {share(old, topic):>13} {share(new, topic):>13} "
                f"{len(matrix['knowledge_gaps']):>9} {exact:>10}"
            )
            totals = [
                totals[0] + sum(relevant(e, topic) for e in old),
                totals[1] + len(old),
                totals[2] + sum(relevant(e, topic) for e in new),
                totals[3] + len(new),
            ]
    print(
        f"\nOverall relevance: old {totals[0]}/{totals[1]} = {totals[0] / max(1, totals[1]):.0%}; "
        f"new {totals[2]}/{totals[3]} = {totals[2] / max(1, totals[3]):.0%}"
    )


if __name__ == "__main__":
    main()
