"""Application configuration loaded from environment variables (.env supported)."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


SESSION_DB_PATH: str = _env("SESSION_DB_PATH", "./data/checkpoints.db")
CURRENT_SCHEMA_VERSION: int = int(_env("CURRENT_SCHEMA_VERSION", "1"))
MESSAGES_RECENT_MAX: int = int(_env("MESSAGES_RECENT_MAX", "20"))
TOOL_PROVIDERS: list[str] = [
    p.strip() for p in _env("TOOL_PROVIDERS", "mock-math").split(",") if p.strip()
]

# --- Phase 3: LLM ---
OPENAI_API_KEY: str = _env("OPENAI_API_KEY", _env("LLM_API_KEY", ""))
LLM_MODEL: str = _env("LLM_MODEL", "gpt-4o-mini")
LLM_API_BASE: str = _env("LLM_API_BASE", "")  # empty = OpenAI default
MAX_TOOL_ITERATIONS: int = int(_env("MAX_TOOL_ITERATIONS", "10"))

# --- Phase 4: reference resolution + session memory ---
FACT_EXTRACTOR_PROFILE: str = _env("FACT_EXTRACTOR_PROFILE", "math")
RESOLUTION_CONFIDENCE_THRESHOLD: float = float(
    _env("RESOLUTION_CONFIDENCE_THRESHOLD", "0.6")
)
ACTIVE_SUBJECTS_MAX: int = int(_env("ACTIVE_SUBJECTS_MAX", "10"))
FACTS_MAX: int = int(_env("FACTS_MAX", "100"))

# --- Phase 7: OCP MCP ---
MCP_SERVER_URL: str = _env("MCP_SERVER_URL", "http://localhost:8080")
WATCH_NAMESPACES: list[str] = [
    ns.strip() for ns in _env("WATCH_NAMESPACES", "").split(",") if ns.strip()
]


def llm_configured() -> bool:
    """True when an API key is present and LLM mode can be used."""
    return bool(OPENAI_API_KEY and not OPENAI_API_KEY.startswith("sk-REPLACE"))


def ensure_db_dir() -> None:
    """Create the parent directory for the checkpoint DB if missing."""
    parent = Path(SESSION_DB_PATH).parent
    parent.mkdir(parents=True, exist_ok=True)
