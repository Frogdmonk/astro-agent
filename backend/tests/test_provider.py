import json

import httpx
import pytest
from pydantic import SecretStr

from app.llm import provider as provider_module
from app.llm.provider import ChatProvider, LLMError, ProviderConfig

FAKE_KEY = "test-key-not-real"
OK_BODY = {
    "model": "m1",
    "choices": [{"message": {"content": None, "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "search_knowledge", "arguments": '{"query":"x"}'}}]}}],
    "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10, "queue_time": 0.01},
}  # fmt: skip


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(provider_module.time, "sleep", lambda _s: None)


def make(handler, models=("m1", "m2")):
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request, len(seen))

    config = ProviderConfig("groq", "https://example.test/v1", SecretStr(FAKE_KEY), models)
    return ChatProvider(config, httpx.Client(transport=httpx.MockTransport(record))), seen


def test_parses_tool_calls_and_integer_usage_and_sends_auth():
    chat, seen = make(lambda _r, _n: httpx.Response(200, json=OK_BODY))
    out = chat.complete([{"role": "user", "content": "hi"}], [{"type": "function"}])
    assert out.tool_calls == ({"id": "c1", "name": "search_knowledge", "arguments": '{"query":"x"}'},)
    assert out.usage == {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10}
    body = json.loads(seen[0].content)
    assert body["tool_choice"] == "auto" and body["model"] == "m1"
    assert seen[0].headers["authorization"] == f"Bearer {FAKE_KEY}"
    assert str(seen[0].url) == "https://example.test/v1/chat/completions"


def test_gemini_thought_signature_is_kept_for_the_next_turn():
    body = json.loads(json.dumps(OK_BODY))
    body["choices"][0]["message"]["tool_calls"][0]["extra_content"] = {"google": {"thought_signature": "sig"}}
    chat, _ = make(lambda _r, _n: httpx.Response(200, json=body))
    out = chat.complete([], [])
    assert out.tool_calls[0]["extra_content"] == {"google": {"thought_signature": "sig"}}


def test_no_tools_means_no_tool_fields():
    chat, seen = make(lambda _r, _n: httpx.Response(200, json=OK_BODY))
    chat.complete([{"role": "user", "content": "hi"}], [])
    assert "tools" not in json.loads(seen[0].content)


def test_rate_limit_is_reported_with_retry_after_and_not_retried():
    chat, seen = make(lambda _r, _n: httpx.Response(429, headers={"retry-after": "7"}))
    with pytest.raises(LLMError) as exc:
        chat.complete([], [])
    assert exc.value.kind == "rate_limit" and exc.value.retry_after_s == 7.0
    assert len(seen) == 1  # no switch to another model or service at a free-tier limit


def test_unavailable_model_falls_back_to_the_next_configured_model():
    chat, seen = make(lambda _r, n: httpx.Response(404) if n == 1 else httpx.Response(200, json=OK_BODY))
    chat.complete([], [])
    assert [json.loads(r.content)["model"] for r in seen] == ["m1", "m2"]


def test_auth_failure_does_not_fall_back_or_leak_the_key():
    chat, seen = make(lambda _r, _n: httpx.Response(401, text="bad key"))
    with pytest.raises(LLMError) as exc:
        chat.complete([], [])
    assert exc.value.kind == "auth" and len(seen) == 1 and FAKE_KEY not in str(exc.value)


def test_server_errors_are_retried_then_succeed():
    chat, seen = make(lambda _r, n: httpx.Response(503) if n < 3 else httpx.Response(200, json=OK_BODY))
    chat.complete([], [])
    assert len(seen) == 3


def test_transport_errors_become_unavailable_after_retries():
    def boom(_r, _n):
        raise httpx.ConnectError("down")

    chat, seen = make(boom, models=("m1",))
    with pytest.raises(LLMError) as exc:
        chat.complete([], [])
    assert exc.value.kind == "unavailable" and len(seen) == provider_module.MAX_RETRIES + 1


def test_malformed_body_is_a_bad_response():
    chat, _ = make(lambda _r, _n: httpx.Response(200, json={"choices": []}))
    with pytest.raises(LLMError) as exc:
        chat.complete([], [])
    assert exc.value.kind == "bad_response"


def test_other_client_errors_are_bad_requests():
    chat, _ = make(lambda _r, _n: httpx.Response(400, text="tool schema invalid"))
    with pytest.raises(LLMError) as exc:
        chat.complete([], [])
    assert exc.value.kind == "bad_request" and "tool schema invalid" in str(exc.value)


GROQ_413 = {
    "error": {
        "message": "Request too large for model `openai/gpt-oss-120b` in organization `org_01abcDEF` "
        "service tier `on_demand` on tokens per minute (TPM): Limit 8000, Requested 9042"
    }
}


def test_a_request_bigger_than_the_per_minute_token_limit_is_reported_as_too_large():
    chat, seen = make(lambda _r, _n: httpx.Response(413, json=GROQ_413))
    with pytest.raises(LLMError) as exc:
        chat.complete([], [])
    assert exc.value.kind == "too_large" and "per minute" in str(exc.value)
    assert len(seen) == 1  # waiting cannot help a request that is itself over the limit, so it is not retried


@pytest.mark.parametrize("status", [400, 413])
def test_provider_error_text_never_carries_account_identifiers(status):
    chat, _ = make(lambda _r, _n: httpx.Response(status, json=GROQ_413))
    with pytest.raises(LLMError) as exc:
        chat.complete([], [])
    assert "org_01abcDEF" not in str(exc.value)


def test_exhausted_huggingface_credits_are_a_rate_limit_without_a_wait_or_a_retry():
    chat, seen = make(lambda _r, _n: httpx.Response(402, json={"error": "credits depleted"}))
    with pytest.raises(LLMError) as exc:
        chat.complete([], [])
    assert exc.value.kind == "rate_limit" and exc.value.retry_after_s is None
    assert len(seen) == 1
