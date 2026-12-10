"""One client for Groq, Gemini and Hugging Face: each exposes an OpenAI-compatible /chat/completions API with tools.

Failures surface as LLMError with a kind the UI can explain. At a free-tier limit the error is reported; there is
no switch to any paid service. Fallback only moves to the next configured (free) model when one is unavailable.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx
from pydantic import SecretStr

RETRYABLE_STATUS = frozenset({500, 502, 503, 504})
MODEL_UNAVAILABLE_STATUS = frozenset({404})
CREDITS_EXHAUSTED_STATUS = 402
TOO_LARGE_STATUS = 413  # Groq: one request bigger than the free tier's tokens-per-minute allowance
MAX_RETRIES = 2
BACKOFF_S = 1.5
ERROR_TEXT_CHARS = 300
# Provider error messages name the account ("organization `org_…`"); that is not the user's business to see in a page.
ACCOUNT_ID = re.compile(r"\b(?:org|proj|user)_[A-Za-z0-9]+\b")

ErrorKind = Literal["rate_limit", "too_large", "auth", "unavailable", "bad_request", "bad_response"]


class LLMError(RuntimeError):
    def __init__(self, kind: ErrorKind, message: str, retry_after_s: float | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.retry_after_s = retry_after_s


@dataclass(frozen=True)
class LLMReply:
    content: str | None
    tool_calls: tuple[dict[str, Any], ...]
    model: str
    usage: dict[str, int] = field(default_factory=dict)
    latency_ms: int = 0


@dataclass(frozen=True)
class ProviderConfig:
    name: Literal["groq", "gemini", "glm", "huggingface"]
    base_url: str
    api_key: SecretStr
    models: tuple[str, ...]
    timeout_s: float = 60.0


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    try:
        return float(value) if value else None
    except ValueError:
        return None


def _error_text(response: httpx.Response) -> str:
    """The provider's own error message (not the raw body), shortened and without account identifiers."""
    try:
        message = response.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        message = response.text
    return ACCOUNT_ID.sub("[account]", str(message))[:ERROR_TEXT_CHARS]


def _parse(body: dict[str, Any], model: str, started: float) -> LLMReply:
    try:
        message = body["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError("bad_response", "provider returned no message") from exc
    calls = tuple(
        {"id": c["id"], "name": c["function"]["name"], "arguments": c["function"].get("arguments") or "{}"}
        # Gemini 3.x puts a thought_signature here and rejects the next turn unless it is echoed back unchanged.
        | ({"extra_content": c["extra_content"]} if "extra_content" in c else {})
        for c in message.get("tool_calls") or []
    )
    usage = {k: int(v) for k, v in (body.get("usage") or {}).items() if isinstance(v, int)}
    return LLMReply(message.get("content"), calls, body.get("model", model), usage,
                    int((time.perf_counter() - started) * 1000))  # fmt: skip


class ChatProvider:
    """Tool-calling chat completions against one OpenAI-compatible provider."""

    def __init__(self, config: ProviderConfig, client: httpx.Client | None = None) -> None:
        self.config = config
        self._client = client or httpx.Client(timeout=config.timeout_s)

    @property
    def name(self) -> str:
        return self.config.name

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMReply:
        last: LLMError | None = None
        for model in self.config.models:
            try:
                return self._complete_with(model, messages, tools)
            except LLMError as exc:
                if exc.kind != "unavailable":
                    raise
                last = exc
        raise last or LLMError("unavailable", "no model configured")

    def _complete_with(self, model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMReply:
        payload: dict[str, Any] = {"model": model, "messages": messages, "temperature": 0.2}
        if tools:
            payload |= {"tools": tools, "tool_choice": "auto"}
        headers = {"Authorization": f"Bearer {self.config.api_key.get_secret_value()}"}
        for attempt in range(MAX_RETRIES + 1):
            started = time.perf_counter()
            try:
                r = self._client.post(f"{self.config.base_url}/chat/completions", json=payload, headers=headers)
            except httpx.TransportError as exc:
                if attempt == MAX_RETRIES:
                    raise LLMError("unavailable", f"{self.name} unreachable: {type(exc).__name__}") from exc
                time.sleep(BACKOFF_S * 2**attempt)
                continue
            if r.status_code == 200:
                return _parse(r.json(), model, started)
            if r.status_code == 429:
                raise LLMError("rate_limit", f"{self.name} free-tier limit reached", _retry_after(r))
            if r.status_code == CREDITS_EXHAUSTED_STATUS:  # Hugging Face: monthly free credits are used up
                raise LLMError("rate_limit", f"{self.name} free credits are used up for this month")
            if r.status_code == TOO_LARGE_STATUS:
                raise LLMError("too_large", f"this question needed more tokens than {self.name}'s free tier allows per "
                                            "minute; start a new conversation or ask a narrower question")  # fmt: skip
            if r.status_code in (401, 403):
                raise LLMError("auth", f"{self.name} rejected the API key (HTTP {r.status_code})")
            if r.status_code in MODEL_UNAVAILABLE_STATUS:
                raise LLMError("unavailable", f"{self.name} model {model} unavailable")
            if r.status_code in RETRYABLE_STATUS and attempt < MAX_RETRIES:
                time.sleep(BACKOFF_S * 2**attempt)
                continue
            if r.status_code in RETRYABLE_STATUS:
                raise LLMError("unavailable", f"{self.name} error HTTP {r.status_code}")
            raise LLMError("bad_request", f"{self.name} refused the request (HTTP {r.status_code}): {_error_text(r)}")
        raise LLMError("unavailable", f"{self.name} failed after retries")
