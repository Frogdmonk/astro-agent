"""The pipeline before the reasoning engine (old tool set, old prompt rules), for before/after runs."""

from app.agent import orchestrator

OLD_TOOLS = ["calculate_kundli", "detect_yogas", "find_chart_knowledge", "get_divisional_chart", "get_kuja_dosha",
             "get_planetary_strengths", "get_transits", "get_vimshottari_dasha", "match_compatibility",
             "search_knowledge"]  # fmt: skip
OLD_ROUTING = """- Call only the tools the question needs. General questions ("what does the 5th house mean?") need only
  search_knowledge and no birth details. One search with a good query is usually enough: search again only if the
  first results do not address the question.
"""
OLD_SEPARATION = ("- Keep these apart in your answer: calculated facts; what the lectures teach; your own synthesis; "
                  "uncertainty.\n")  # fmt: skip
OLD_NOTE = ("A birth profile is selected (birth time precision: {p}). Questions that say 'my', 'me', 'I' or 'this "
            "chart' refer to the selected profile: start from its chart (calculate_kundli, then the tool the question "
            "needs) before consulting the lectures, and answer about that chart.")  # fmt: skip


def baseline_prompt() -> str:
    text = orchestrator.SYSTEM_PROMPT
    a, b = text.index("- Choose tools by the kind"), text.index("- If a tool returns missing_birth_details")
    text = text[:a] + OLD_ROUTING + text[b:]
    a, b = text.index("- Keep these apart in your answer"), text.index("- Astrology is a traditional")
    return text[:a] + OLD_SEPARATION + text[b:]
