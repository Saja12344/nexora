"""Application configuration, read from environment variables only.

Secrets (API keys, signing keys) are never hard-coded. See `.env.example`.
"""
from __future__ import annotations

import os
import secrets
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


@dataclass(frozen=True)
class StatusThresholds:
    """Achievement-% thresholds that map a score to a status. Deterministic and documented."""

    exceeded: float = 105.0  # >= 105%  -> Exceeded
    achieved: float = 100.0  # >= 100%  -> Achieved
    on_track: float = 90.0  # >= 90%   -> On Track
    at_risk: float = 75.0  # >= 75%   -> At Risk
    # < 75% -> Below Target


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: os.getenv("NEXORA_DATABASE_URL", f"sqlite:///{BASE_DIR / 'nexora.db'}")
    )
    # Signing key for auth tokens. A random key is generated per process if not set
    # (tokens then do not survive restarts, which is acceptable for local demo use).
    secret_key: str = field(default_factory=lambda: os.getenv("NEXORA_SECRET_KEY") or secrets.token_hex(32))
    token_ttl_minutes: int = field(default_factory=lambda: int(os.getenv("NEXORA_TOKEN_TTL_MINUTES", "720")))

    # AI provider. The key is read from the environment only and never sent to the frontend.
    anthropic_api_key: str | None = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY") or None)
    ai_model: str = field(default_factory=lambda: os.getenv("NEXORA_AI_MODEL", "claude-opus-5-5"))
    ai_effort: str = field(default_factory=lambda: os.getenv("NEXORA_AI_EFFORT", "medium"))
    ai_use_fallbacks: bool = field(default_factory=lambda: _bool("NEXORA_AI_FALLBACKS", True))
    # Force demo mode even when a key is present (useful for offline demos).
    ai_force_demo: bool = field(default_factory=lambda: _bool("NEXORA_AI_FORCE_DEMO", False))

    seed_on_startup: bool = field(default_factory=lambda: _bool("NEXORA_SEED_ON_STARTUP", True))
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip()
            for o in os.getenv("NEXORA_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
            if o.strip()
        ]
    )
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("NEXORA_MAX_UPLOAD_MB", "10")))
    pdf_font_path: str | None = field(default_factory=lambda: os.getenv("NEXORA_PDF_FONT") or None)
    thresholds: StatusThresholds = field(default_factory=StatusThresholds)

    @property
    def ai_live(self) -> bool:
        return bool(self.anthropic_api_key) and not self.ai_force_demo


settings = Settings()
