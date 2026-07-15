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

# --- Phase 12: connection layer + health dashboard ---
CONNECTION_MODE: str = _env("CONNECTION_MODE", "external")  # external | in-cluster
OCP_API_URL: str = _env("OCP_API_URL", "")
OCP_TOKEN: str = _env("OCP_TOKEN", "")
KUBECONFIG: str = _env("KUBECONFIG", "")
VERIFY_SSL: bool = _env("VERIFY_SSL", "true").lower() in {"1", "true", "yes"}

# --- Phase 14: route HTTP probes on dashboard ---
DASHBOARD_PROBE_ROUTES: bool = _env("DASHBOARD_PROBE_ROUTES", "false").lower() in {
    "1",
    "true",
    "yes",
}
DASHBOARD_PROBE_SAMPLES: int = int(_env("DASHBOARD_PROBE_SAMPLES", "5"))
DASHBOARD_PROBE_TIMEOUT_SEC: float = float(_env("DASHBOARD_PROBE_TIMEOUT_SEC", "5"))
DASHBOARD_PROBE_INSECURE: bool = _env("DASHBOARD_PROBE_INSECURE", "true").lower() in {
    "1",
    "true",
    "yes",
}


def llm_configured() -> bool:
    """True when an API key is present and LLM mode can be used."""
    return bool(OPENAI_API_KEY and not OPENAI_API_KEY.startswith("sk-REPLACE"))


def ensure_db_dir() -> None:
    """Create the parent directory for the checkpoint DB if missing."""
    parent = Path(SESSION_DB_PATH).parent
    parent.mkdir(parents=True, exist_ok=True)
