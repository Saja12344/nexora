"""Application configuration, read from environment variables only.

Secrets (API keys, signing keys) are never hard-coded. See `.env.example`.
"""
from __future__ import annotations

import os
import secrets
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    """Minimal .env loader (no extra dependency). Existing env vars win."""
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv()


def _bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


# OpenAI-compatible providers with a free tier. Model ids change: override with NEXORA_AI_MODEL
# (check the provider console for the models your key can use for free).
PRESETS: dict[str, dict[str, str]] = {
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
               "model": "gemini-3.1-flash-lite", "key_env": "GEMINI_API_KEY"},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "model": "openai/gpt-oss-120b", "key_env": "GROQ_API_KEY"},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "model": "", "key_env": "OPENROUTER_API_KEY"},
}
PROVIDERS = ("anthropic", *PRESETS, "openai_compat")


def _pick_provider() -> str:
    chosen = (os.getenv("NEXORA_AI_PROVIDER") or "").strip().lower()
    if chosen in PROVIDERS:
        return chosen
    if os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic"
    for name, p in PRESETS.items():
        if os.getenv(p["key_env"]):
            return name
    if os.getenv("NEXORA_AI_API_KEY") and os.getenv("NEXORA_AI_BASE_URL"):
        return "openai_compat"
    return "anthropic"


def _provider_key(provider: str) -> str | None:
    if provider == "anthropic":
        return os.getenv("ANTHROPIC_API_KEY") or None
    env = PRESETS.get(provider, {}).get("key_env")
    return os.getenv("NEXORA_AI_API_KEY") or (os.getenv(env) if env else None) or None


# Set per request to answer in demo mode (limit reached, provider failure).
_demo_override: ContextVar[bool] = ContextVar("nexora_demo_override", default=False)


@contextmanager
def demo_mode():
    token = _demo_override.set(True)
    try:
        yield
    finally:
        _demo_override.reset(token)


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: os.getenv("NEXORA_DATABASE_URL", f"sqlite:///{BASE_DIR / 'nexora.db'}")
    )
    # Signing key for auth tokens. A random key is generated per process if not set
    # (tokens then do not survive restarts, which is acceptable for local demo use).
    secret_key: str = field(default_factory=lambda: os.getenv("NEXORA_SECRET_KEY") or secrets.token_hex(32))
    token_ttl_minutes: int = field(default_factory=lambda: int(os.getenv("NEXORA_TOKEN_TTL_MINUTES", "720")))

    # ---- AI provider. Keys are read from the environment only and never sent to the frontend.
    # NEXORA_AI_PROVIDER: anthropic | gemini | groq | openrouter | openai_compat
    # (unset = pick the first provider whose key is present).
    ai_provider: str = field(default_factory=lambda: _pick_provider())
    anthropic_api_key: str | None = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY") or None)
    ai_api_key: str | None = field(default_factory=lambda: _provider_key(_pick_provider()))
    ai_base_url: str | None = field(default_factory=lambda: os.getenv("NEXORA_AI_BASE_URL")
                                    or PRESETS.get(_pick_provider(), {}).get("base_url"))
    ai_model: str = field(default_factory=lambda: os.getenv("NEXORA_AI_MODEL")
                          or PRESETS.get(_pick_provider(), {}).get("model") or "claude-opus-5-5")
    # Backup models tried in order when the main one is overloaded or unavailable (comma-separated).
    ai_model_fallbacks: list[str] = field(default_factory=lambda: [
        m.strip() for m in os.getenv("NEXORA_AI_MODEL_FALLBACKS", "").split(",") if m.strip()])
    ai_effort: str = field(default_factory=lambda: os.getenv("NEXORA_AI_EFFORT", "medium"))
    ai_use_fallbacks: bool = field(default_factory=lambda: _bool("NEXORA_AI_FALLBACKS", True))
    # Output cap per call for OpenAI-compatible (free-tier) providers: keeps each call inside
    # small per-minute token limits.
    ai_max_tokens: int = field(default_factory=lambda: int(os.getenv("NEXORA_AI_MAX_TOKENS", "2048")))
    # Force demo mode even when a key is present (useful for offline demos).
    ai_force_demo: bool = field(default_factory=lambda: _bool("NEXORA_AI_FORCE_DEMO", False))
    # When the provider fails or a limit is reached, answer in demo mode with a notice instead of an error.
    ai_fallback_to_demo: bool = field(default_factory=lambda: _bool("NEXORA_AI_FALLBACK_TO_DEMO", True))

    # ---- Usage limits (0 = no limit). Counted in memory per server process, reset daily (UTC).
    ai_user_daily_limit: int = field(default_factory=lambda: int(os.getenv("NEXORA_AI_USER_DAILY_LIMIT", "20")))
    ai_daily_request_limit: int = field(default_factory=lambda: int(os.getenv("NEXORA_AI_DAILY_REQUEST_LIMIT", "200")))
    ai_minute_request_limit: int = field(default_factory=lambda: int(os.getenv("NEXORA_AI_MINUTE_REQUEST_LIMIT", "10")))

    seed_on_startup: bool = field(default_factory=lambda: _bool("NEXORA_SEED_ON_STARTUP", True))
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip()
            for o in os.getenv("NEXORA_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
            if o.strip()
        ]
    )

    @property
    def ai_key_present(self) -> bool:
        if self.ai_provider == "anthropic":
            return bool(self.anthropic_api_key)
        return bool(self.ai_api_key) and bool(self.ai_base_url)

    @property
    def ai_live(self) -> bool:
        return self.ai_key_present and not self.ai_force_demo and not _demo_override.get()


settings = Settings()
