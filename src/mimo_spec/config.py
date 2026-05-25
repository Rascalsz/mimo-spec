"""Central configuration loaded from environment / .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


class ReasoningDepth(Enum):
    SHALLOW = "shallow"   # ~50 K tokens — route summaries
    BALANCED = "balanced"  # ~200 K tokens — models + examples
    DEEP = "deep"         # ~500 K tokens — full edge-case enumeration


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings."""

    api_key: str = field(default_factory=lambda: os.getenv("MIMO_API_KEY", ""))
    base_url: str = field(
        default_factory=lambda: os.getenv("MIMO_BASE_URL", "https://api.xiaomimimo.com/v1")
    )
    model: str = field(default_factory=lambda: os.getenv("MIMO_MODEL", "MiMo-V2.5-Pro"))
    reasoning_depth: ReasoningDepth = field(
        default_factory=lambda: ReasoningDepth(os.getenv("MIMO_REASONING_DEPTH", "deep"))
    )
    max_concurrency: int = field(
        default_factory=lambda: int(os.getenv("MIMO_MAX_CONCURRENCY", "4"))
    )
    trace_dir: Path | None = field(
        default_factory=lambda: Path(d) if (d := os.getenv("MIMO_TRACE_DIR")) else None
    )
    web_host: str = field(default_factory=lambda: os.getenv("MIMO_WEB_HOST", "127.0.0.1"))
    web_port: int = field(default_factory=lambda: int(os.getenv("MIMO_WEB_PORT", "8765")))

    def validate(self) -> None:
        if not self.api_key:
            raise EnvironmentError(
                "MIMO_API_KEY is not set. Copy .env.example → .env and add your key."
            )


settings = Settings()
