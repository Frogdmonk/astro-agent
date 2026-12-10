"""Settings from environment / backend/.env, validated at startup. Keys are SecretStr so they never print."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    groq_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    glm_api_key: SecretStr | None = None
    hf_token: SecretStr | None = None  # Hugging Face access token (HF_TOKEN), for Inference Providers
    # Verified against GET /models on 2026-12-08; override in .env when Groq or Google retire a model.
    groq_models: tuple[str, ...] = ("openai/gpt-oss-120b", "qwen/qwen3.8-27b")
    # gemini-2.5-flash is closed to new API users (HTTP 404, checked 2026-12-08); both of these return tool calls.
    gemini_models: tuple[str, ...] = ("gemini-3.5-flash", "gemini-3.5-flash-lite")
    # Gemini's free tier may use prompts to improve Google's products, so by default Gemini only gets general
    # questions. Set GEMINI_RECEIVES_PERSONAL_DATA=true to let it see birth and partner details (Groq always does).
    gemini_receives_personal_data: bool = False
    # Hugging Face routes each request to a third-party inference provider whose data policy varies, so it is kept
    # to general questions unless HF_RECEIVES_PERSONAL_DATA=true. Model ids need tool calling on at least one
    # provider; check the model page on huggingface.co, and override HF_MODELS in .env if one is retired.
    # GLM: an OpenAI-compatible endpoint the user supplied (key in GLM_API_KEY). Its data policy is not known to this
    # project, so like the others it is kept to general questions unless GLM_RECEIVES_PERSONAL_DATA=true.
    glm_models: tuple[str, ...] = ("zai-org/glm-5.3-flash",)
    glm_base_url: str = "https://api-sf1-cdn.deploy.com/api/v1"
    glm_receives_personal_data: bool = False
    glm_tokens_per_answer: int | None = None
    hf_models: tuple[str, ...] = ("openai/gpt-oss-120b", "Qwen/Qwen3-32B")
    hf_receives_personal_data: bool = False
    hf_base_url: str = "https://router.huggingface.co/v1"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    llm_timeout_s: float = 60.0
    # Most tokens one answer may use across its tool rounds. Groq's free tier allows 8000 tokens a minute on
    # gpt-oss-120b (seen in its HTTP 413 message, 2026-12-08); 7000 leaves room for the estimate being off.
    # Gemini's free tier counts requests rather than this, so it has no budget by default. Empty = no limit.
    groq_tokens_per_answer: int | None = 7000
    gemini_tokens_per_answer: int | None = None
    # The free Hugging Face allowance is a few cents of credit a month and has no overage, so answers stay small.
    hf_tokens_per_answer: int | None = 7000
    knowledge_dir: Path = PROJECT_ROOT / "knowledge_base"
    # Local embedding model for semantic search (runs on this computer, free). Empty = keyword ranking only.
    embedding_model: str | None = "BAAI/bge-small-en-v1.5"
    chat_requests_per_minute: int = 20

    @model_validator(mode="after")
    def _usable(self) -> Settings:
        if not any((self.groq_api_key, self.gemini_api_key, self.glm_api_key, self.hf_token)):
            raise ValueError("set GROQ_API_KEY, GEMINI_API_KEY, GLM_API_KEY or HF_TOKEN in backend/.env")
        if not (self.knowledge_dir / "manifest.json").exists():
            raise ValueError(f"{self.knowledge_dir}/manifest.json missing: run `python -m app.knowledge.build`")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
