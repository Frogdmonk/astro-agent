"""Local test server: streams agent events to the chat page.

Run from backend/: uv run uvicorn app.api.main:create_app --factory --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from app.agent.orchestrator import ChatModel, run
from app.agent.tools import REGISTRY, ToolContext
from app.astrology.adapter import ToolkitAdapter
from app.astrology.models import BirthDetails
from app.config import Settings, get_settings
from app.geo.localtime import check_local_time
from app.geo.models import Coordinates
from app.geo.timezone import TimezoneLookup
from app.knowledge.retrieval import KnowledgeIndex
from app.llm.provider import ChatProvider, ProviderConfig

log = logging.getLogger("jyotish.api")
STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
PUBLIC_ONLY_TOOLS = ["search_knowledge"]  # their output is lecture text, never personal data
MAX_MESSAGE_CHARS = 4000
MAX_EARLIER_ANSWER_CHARS = 3000  # an earlier reading is context, not input: keep its start and its conclusion
MAX_HISTORY = 30
RATE_WINDOW_S = 60.0


def clip_earlier_answer(text: str) -> str:
    """Shorten a long earlier answer to its opening and closing parts (a full reading runs to ~10k characters)."""
    if len(text) <= MAX_EARLIER_ANSWER_CHARS:
        return text
    head = MAX_EARLIER_ANSWER_CHARS * 6 // 10
    tail = MAX_EARLIER_ANSWER_CHARS - head - 5
    return f"{text[:head]}\n[…]\n{text[-tail:]}"


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)

    @model_validator(mode="after")
    def _bound_length(self) -> Message:
        if self.role == "assistant":
            return self.model_copy(update={"content": clip_earlier_answer(self.content)})
        if len(self.content) > MAX_MESSAGE_CHARS:
            raise ValueError(f"String should have at most {MAX_MESSAGE_CHARS} characters")
        return self


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=MAX_HISTORY)
    provider: Literal["groq", "gemini", "glm", "huggingface"] = "groq"
    birth: BirthDetails | None = None
    partner: BirthDetails | None = None
    user_role: Literal["groom", "bride"] | None = None

    @model_validator(mode="after")
    def _ends_with_user(self) -> ChatRequest:
        if self.messages[-1].role != "user":
            raise ValueError("the last message must be from the user")
        return self


class TimezoneAnswer(BaseModel):
    timezone: str | None = Field(description="IANA zone at the point, or null over open water")


class LocalTimeQuery(BaseModel):
    local_datetime: datetime = Field(description="Local civil time, without offset")
    timezone: str = Field(max_length=64, description="IANA zone name")


class LocalTimeAnswer(BaseModel):
    status: Literal["ok", "gap", "repeated"]
    offsets: list[str] = Field(description='UTC offsets such as "+05:30": two for a repeated hour, none for a gap')


class RateLimiter:
    """Sliding one-minute window for the single local user; protects the free-tier quota from runaway clients."""

    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self._hits: deque[float] = deque()
        self._lock = threading.Lock()

    def allow(self) -> bool:
        now = time.monotonic()
        with self._lock:
            while self._hits and now - self._hits[0] > RATE_WINDOW_S:
                self._hits.popleft()
            if len(self._hits) >= self.per_minute:
                return False
            self._hits.append(now)
            return True


class UsageMeter:
    """Token and error counts per provider since the server started (free-tier monitoring)."""

    def __init__(self) -> None:
        self._data: dict[str, dict[str, int]] = {}
        self._lock = threading.Lock()

    def record(self, provider: str, event: dict[str, Any]) -> None:
        with self._lock:
            row = self._data.setdefault(provider, {"answers": 0, "errors": 0})
            if event["type"] == "answer":
                row["answers"] += 1
                for k, v in (event.get("usage") or {}).items():
                    row[k] = row.get(k, 0) + v
            elif event["type"] == "error":
                row["errors"] += 1
                row[f"error_{event['kind']}"] = row.get(f"error_{event['kind']}", 0) + 1

    def snapshot(self) -> dict[str, dict[str, int]]:
        with self._lock:
            return {k: dict(v) for k, v in self._data.items()}


ENV_PREFIX = {"gemini": "GEMINI", "glm": "GLM", "huggingface": "HF"}


def build_models(settings: Settings) -> dict[str, ChatModel]:
    models: dict[str, ChatModel] = {}
    if settings.groq_api_key:
        models["groq"] = ChatProvider(ProviderConfig("groq", settings.groq_base_url, settings.groq_api_key,
                                                     settings.groq_models, settings.llm_timeout_s))  # fmt: skip
    if settings.gemini_api_key:
        models["gemini"] = ChatProvider(ProviderConfig("gemini", settings.gemini_base_url, settings.gemini_api_key,
                                                       settings.gemini_models, settings.llm_timeout_s))  # fmt: skip
    if settings.glm_api_key:
        models["glm"] = ChatProvider(ProviderConfig("glm", settings.glm_base_url, settings.glm_api_key,
                                                    settings.glm_models, settings.llm_timeout_s))  # fmt: skip
    if settings.hf_token:
        models["huggingface"] = ChatProvider(ProviderConfig("huggingface", settings.hf_base_url, settings.hf_token,
                                                            settings.hf_models, settings.llm_timeout_s))  # fmt: skip
    return models


def create_app(settings: Settings | None = None, models: dict[str, ChatModel] | None = None) -> FastAPI:
    settings = settings or get_settings()
    models = models if models is not None else build_models(settings)
    knowledge = KnowledgeIndex.load(settings.knowledge_dir, settings.embedding_model)
    adapter = ToolkitAdapter()
    limiter = RateLimiter(settings.chat_requests_per_minute)
    meter = UsageMeter()
    zones = TimezoneLookup()
    budgets = {"groq": settings.groq_tokens_per_answer, "gemini": settings.gemini_tokens_per_answer,
               "glm": settings.glm_tokens_per_answer, "huggingface": settings.hf_tokens_per_answer}  # fmt: skip
    personal_ok = {"groq": True, "gemini": settings.gemini_receives_personal_data,
                   "glm": settings.glm_receives_personal_data,
                   "huggingface": settings.hf_receives_personal_data}  # fmt: skip
    app = FastAPI(title="Jyotish agent (local test)", docs_url=None, redoc_url=None)

    def is_public_only(provider: str) -> bool:
        """Gemini's free tier may use prompts to improve Google's products, and Hugging Face forwards to third-party
        providers. Unless the user opted in, such a provider is kept to general questions and the one tool whose
        output is lecture text."""
        return not personal_ok[provider]

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        model_names = {
            "groq": settings.groq_models,
            "gemini": settings.gemini_models,
            "glm": settings.glm_models,
            "huggingface": settings.hf_models,
        }
        return {"ok": True, "knowledge_items": len(knowledge.entries), "tools": sorted(REGISTRY),
                "providers": {p: {"models": list(model_names[p]), "personal_data": not is_public_only(p)}
                              for p in models},
                "usage_since_start": meter.snapshot()}  # fmt: skip

    @app.post("/api/chat")
    def chat(req: ChatRequest) -> StreamingResponse:
        if not limiter.allow():
            raise HTTPException(429, f"more than {limiter.per_minute} questions a minute; wait a moment")
        if req.provider not in models:
            raise HTTPException(400, f"{req.provider} is not configured: add its key to backend/.env")
        public_only = is_public_only(req.provider)
        if public_only and (req.birth or req.partner):
            flag = f"{ENV_PREFIX[req.provider]}_RECEIVES_PERSONAL_DATA"
            raise HTTPException(400, f"{req.provider} is limited to general questions here: birth details are never "
                                     f"sent to it. Switch to Groq, or set {flag}=true in backend/.env "
                                     "and restart the server.")  # fmt: skip
        ctx = ToolContext(adapter, knowledge, req.birth, partner=req.partner, user_role=req.user_role)
        allowed = PUBLIC_ONLY_TOOLS if public_only else None
        history = [m.model_dump() for m in req.messages]
        budget = budgets[req.provider]
        return StreamingResponse(_stream(ctx, models[req.provider], history, allowed, meter, req.provider, budget),
                                 media_type="application/x-ndjson")  # fmt: skip

    @app.post("/api/timezone")
    def timezone_of_point(point: Coordinates) -> TimezoneAnswer:
        """POST rather than GET: a birthplace is personal data, so it stays out of URLs and access logs."""
        return TimezoneAnswer(timezone=zones.zone_at(point.latitude, point.longitude))

    @app.post("/api/local-time")
    def local_time(query: LocalTimeQuery) -> LocalTimeAnswer:
        """The UTC offset(s) in force at a local birth time, and whether a DST change skipped or repeated it."""
        try:
            check = check_local_time(query.local_datetime, query.timezone)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return LocalTimeAnswer(status=check.status, offsets=list(check.offsets))

    @app.middleware("http")
    async def revalidate_page_assets(request: Request, call_next: Any) -> Any:
        """The page and its scripts change together; "no-cache" makes the browser check its copy (ETag) every time,
        so an old script is never run against a new page."""
        response = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
        """422 with where and what only. FastAPI's default echoes the rejected input back, which fails (HTTP 500) for
        NaN, Infinity or a lone surrogate, and would repeat hostile text verbatim."""
        detail = [
            {"loc": list(e.get("loc", ())), "msg": e.get("msg", ""), "type": e.get("type", "")} for e in exc.errors()
        ]
        return JSONResponse({"detail": detail}, status_code=422)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


def _stream(
    ctx: ToolContext,
    model: ChatModel,
    history: list[dict[str, str]],
    allowed: list[str] | None,
    meter: UsageMeter,
    provider: str,
    token_budget: int | None,
) -> Iterator[str]:
    try:
        for event in run(ctx, model, history, allowed, token_budget=token_budget):
            meter.record(provider, event)
            yield json.dumps(event, ensure_ascii=False, default=str) + "\n"
    except Exception:  # a bug must still end the stream with a visible error, and be logged with its traceback
        log.exception("agent run failed")
        event = {"type": "error", "kind": "internal", "message": "internal error; see the server log"}
        meter.record(provider, event)
        yield json.dumps(event) + "\n"
