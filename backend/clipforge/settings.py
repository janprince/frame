"""Runtime settings — API keys, model choices, output directories.

Priority: explicit set via POST /settings > env var > default. The Tauri shell
pushes the OpenAI key into the sidecar on startup via /settings so that the
key stored in the macOS keychain never touches disk on the Python side.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from threading import RLock

from clipforge.models import LLMProvider


def _default_data_dir() -> Path:
    # ~/Library/Application Support/ClipForge on macOS; falls back to CWD/data
    # when running outside of a user session (e.g. CI).
    home = Path.home()
    mac = home / "Library" / "Application Support" / "ClipForge"
    if home.exists():
        mac.mkdir(parents=True, exist_ok=True)
        return mac
    fallback = Path.cwd() / "data"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def _default_provider() -> LLMProvider:
    env = os.environ.get("CLIPFORGE_LLM_PROVIDER", "").lower()
    try:
        return LLMProvider(env) if env else _auto_provider()
    except ValueError:
        return _auto_provider()


def _auto_provider() -> LLMProvider:
    if os.environ.get("OPENAI_API_KEY"):
        return LLMProvider.openai
    if os.environ.get("ANTHROPIC_API_KEY"):
        return LLMProvider.anthropic
    return LLMProvider.heuristic


@dataclass
class Settings:
    llm_provider: LLMProvider = field(default_factory=_default_provider)
    openai_api_key: str | None = field(
        default_factory=lambda: os.environ.get("OPENAI_API_KEY")
    )
    openai_model: str = field(
        default_factory=lambda: os.environ.get("CLIPFORGE_OPENAI_MODEL", "gpt-4o-mini")
    )
    anthropic_api_key: str | None = field(
        default_factory=lambda: os.environ.get("ANTHROPIC_API_KEY")
    )
    anthropic_model: str = field(
        default_factory=lambda: os.environ.get(
            "CLIPFORGE_ANTHROPIC_MODEL", "claude-haiku-4-5"
        )
    )
    whisper_model: str = field(
        default_factory=lambda: os.environ.get("CLIPFORGE_WHISPER", "base")
    )
    data_dir: Path = field(default_factory=_default_data_dir)

    @property
    def jobs_dir(self) -> Path:
        d = self.data_dir / "jobs"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def has_provider_key(self) -> bool:
        if self.llm_provider == LLMProvider.openai:
            return bool(self.openai_api_key)
        if self.llm_provider == LLMProvider.anthropic:
            return bool(self.anthropic_api_key)
        return False  # heuristic needs no key


_lock = RLock()
_current = Settings()


def get_settings() -> Settings:
    with _lock:
        return _current


def update_settings(**kwargs) -> Settings:
    global _current
    with _lock:
        for k, v in kwargs.items():
            if hasattr(_current, k) and v is not None:
                setattr(_current, k, v)
        return _current


def redacted() -> dict:
    """Settings safe to return over the wire — no raw keys."""
    s = get_settings()
    return {
        "llm_provider": s.llm_provider.value,
        "openai_model": s.openai_model,
        "anthropic_model": s.anthropic_model,
        "whisper_model": s.whisper_model,
        "has_openai_key": bool(s.openai_api_key),
        "has_anthropic_key": bool(s.anthropic_api_key),
    }
