from __future__ import annotations

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing_extensions import Literal

ENVIRONMENTS = Literal["development", "qa", "production"]

# ── Context window sizes (tokens) ─────────────────────────────────────────────
CONTEXT_WINDOWS: dict[str, int] = {
    "claude-opus-4-8": 200_000,
    "claude-sonnet-4-6": 200_000,
    "gpt-4o": 128_000,
    "gpt-4o-mini": 128_000,
    "llama3.2": 32_000,
    "qwen2.5-coder": 32_000,
}

EMBEDDING_PROVIDER_DEFAULTS: dict[str, str] = {
    "openai": "text-embedding-3-small",
    "gemini": "gemini-1.5-embedding",
}

# ── Document / embedding defaults ─────────────────────────────────────────────
# Module-level defaults consumed by harness.docs. The authoritative, env-driven
# values live on DocumentSettings; these constants keep the package importable
# without a populated .env.
DOC_FULL_LOAD_THRESHOLD: float = 0.5
EMBED_PROVIDER: str = "openai"
EMBED_MODEL: str = EMBEDDING_PROVIDER_DEFAULTS["openai"]


class AppSettings(BaseSettings):
    # App level settings
    app_name: str = "Ballast"
    app_version: str = "0.1.0"
    app_env: ENVIRONMENTS = "development"
    debug_mode: bool = True


class LLMSettings(BaseSettings):
    # LLM Settings

    anthropic_max_tokens: int
    anthropic_thinking: dict = {"type": "adaptive"}
    anthropic_api_key: str
    openai_api_key: str
    groq_api_key: str


class ContextSettings(BaseSettings):
    # Context compression settings
    context_window: int
    ctx_threshold_fraction: float
    ctx_recency_keep: int
    ctx_keep_score: float


class DocumentSettings(BaseSettings):
    # Document settings
    doc_full_load_threshold: float
    chroma_dir: str
    embed_provider: str
    embed_model: str


class SandboxSettings(BaseSettings):
    # Sandbox Settings
    sandbox_image: str
    sandbox_memory: str
    sandbox_cpu_qouta: int
    sandbox_network: bool


class CodeGraphSettings(BaseSettings):
    # Codegraph settings
    codegraph_root: str
    codegraph_langs: list[str]


class Settings(
    AppSettings,
    LLMSettings,
    ContextSettings,
    DocumentSettings,
    SandboxSettings,
    CodeGraphSettings,
):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        populate_by_name=True,
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
