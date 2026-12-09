"""A scripted stand-in for ChatProvider: no network, records what the orchestrator sent."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from app.llm.provider import LLMReply

Step = LLMReply | Exception | Callable[[list[dict[str, Any]], list[dict[str, Any]]], LLMReply]


def reply(text: str | None = None, *calls: tuple[str, dict[str, Any]], model: str = "fake-model") -> LLMReply:
    tool_calls = tuple({"id": f"call_{i}", "name": n, "arguments": json.dumps(a)} for i, (n, a) in enumerate(calls))
    return LLMReply(text, tool_calls, model, {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15})


class ScriptedModel:
    """Returns the scripted steps in order; a callable step builds its reply from the messages it receives."""

    name = "fake"

    def __init__(self, *steps: Step) -> None:
        self.steps = list(steps)
        self.calls: list[tuple[list[dict[str, Any]], list[dict[str, Any]]]] = []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMReply:
        self.calls.append(([dict(m) for m in messages], list(tools)))
        step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
        if isinstance(step, Exception):
            raise step
        return step(messages, tools) if callable(step) else step


def tool_contents(messages: list[dict[str, Any]]) -> list[str]:
    """The tool messages the orchestrator fed back to the model (JSON text, possibly truncated)."""
    return [m["content"] for m in messages if m["role"] == "tool"]
