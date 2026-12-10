"""Evaluation questions. Each states what a correct tool selection looks like, so selection is scored by code."""

from dataclasses import dataclass


@dataclass(frozen=True)
class EvalCase:
    id: str
    question: str
    personal: bool  # needs the chart; a general question must not call chart tools
    topic: str | None = None
    time_question: bool = False
    required: frozenset[str] = frozenset()  # tools that must run
    allowed: frozenset[str] = frozenset()  # tools that may run beyond `required`


TOPIC = frozenset({"analyze_chart_topic"})
OLD_TOPIC = frozenset(
    {
        "calculate_kundli",
        "find_chart_knowledge",
        "get_vimshottari_dasha",
        "get_divisional_chart",
        "get_planetary_strengths",
        "detect_yogas",
        "get_transits",
    }
)  # what the topic tool replaces
EVERYTHING = TOPIC | OLD_TOPIC | {"get_kuja_dosha", "search_knowledge"}

CASES: tuple[EvalCase, ...] = (
    EvalCase("generic-house", "What does the tenth house signify?", False, required=frozenset({"search_knowledge"}),
             allowed=frozenset({"search_knowledge"})),
    EvalCase("generic-saturn", "What does Saturn represent in Jyotish?", False,
             required=frozenset({"search_knowledge"}), allowed=frozenset({"search_knowledge"})),
    EvalCase("career", "What do my career prospects look like, and what does my current dasha mean for it?", True,
             "career", True, allowed=EVERYTHING),
    EvalCase("career-job-change", "Will I change jobs in 2027?", True, "career", True, allowed=EVERYTHING),
    EvalCase("career-compare", "Compare my career prospects in 2027 and 2028.", True, "career", True,
             allowed=EVERYTHING),
    EvalCase("career-past", "Why have I experienced repeated career difficulties?", True, "career", True,
             allowed=EVERYTHING),
    EvalCase("marriage", "What does my chart say about marriage, using my navamsa?", True, "marriage",
             allowed=EVERYTHING),
    EvalCase("wealth", "How does my chart look for wealth and income?", True, "wealth", allowed=EVERYTHING),
    EvalCase("education", "Which factors in my chart relate to education and learning?", True, "education",
             allowed=EVERYTHING),
    EvalCase("personality", "What does my chart say about my personality?", True, "personality",
             allowed=EVERYTHING),
    EvalCase("yogas", "Which yogas are in my chart?", True, required=frozenset({"detect_yogas"}),
             allowed=EVERYTHING),
    EvalCase("transit-career", "How is Saturn's current transit affecting my career?", True, "career", True,
             allowed=EVERYTHING),
)  # fmt: skip
