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

# --- Diagnostic engine (D01+): off | shadow | gather | full — default off ---
DIAGNOSTIC_ENGINE_MODE: str = _env("DIAGNOSTIC_ENGINE_MODE", "off")
DIAGNOSTIC_MIN_CONFIDENCE: float = float(
    _env("DIAGNOSTIC_MIN_CONFIDENCE", "0.85")
)
DIAGNOSTIC_MAX_PROBES: int = int(_env("DIAGNOSTIC_MAX_PROBES", "5"))
DIAGNOSTIC_USE_DASHBOARD_SEED: bool = _env(
    "DIAGNOSTIC_USE_DASHBOARD_SEED", "true"
).lower() in {"1", "true", "yes"}
DIAGNOSTIC_STRICT_SCOPE: bool = _env(
    "DIAGNOSTIC_STRICT_SCOPE", "true"
).lower() in {"1", "true", "yes"}

# --- Dashboard-first diagnosis (DD1+): run the deterministic engine at scan
# time and attach a `diagnosis` to each app card. Default off = unchanged. ---
DASHBOARD_DIAGNOSIS: bool = _env("DASHBOARD_DIAGNOSIS", "false").lower() in {
    "1",
    "true",
    "yes",
}
# DD3: seconds between background dashboard scans and cache TTL. 0 = disabled
# (no background scan; each request scans live — today's behavior).
DASHBOARD_SCAN_INTERVAL_SEC: int = int(_env("DASHBOARD_SCAN_INTERVAL_SEC", "0"))

# --- Production Runtime Lite (P8): cache-first serving + per-NS scheduler.
# Default off = request path unchanged. When on, GET serves cache and
# background workers refresh WATCH_NAMESPACES.
ENABLE_CACHE_FIRST_RUNTIME: bool = _env(
    "ENABLE_CACHE_FIRST_RUNTIME", "false"
).lower() in {"1", "true", "yes"}
# Used when cache-first is on and DASHBOARD_SCAN_INTERVAL_SEC is 0.
RUNTIME_SCAN_INTERVAL_SEC: int = int(_env("RUNTIME_SCAN_INTERVAL_SEC", "30"))
RUNTIME_MAX_NAMESPACE_WORKERS: int = int(
    _env("RUNTIME_MAX_NAMESPACE_WORKERS", "4")
)
# Healthy apps skip enrichment; warn/degraded skip log tails; fail gets full.
# Default off so existing full-scan enrichment behavior is unchanged until opted in.
ENABLE_SMART_ENRICHMENT: bool = _env(
    "ENABLE_SMART_ENRICHMENT", "false"
).lower() in {"1", "true", "yes"}
# DD4: bounded LLM assist for apps the deterministic engine leaves inconclusive.
# Runs only inside the background scan (never on the request path). Default off.
DASHBOARD_LLM_FALLBACK: bool = _env("DASHBOARD_LLM_FALLBACK", "false").lower() in {
    "1",
    "true",
    "yes",
}
DASHBOARD_LLM_FALLBACK_MAX_APPS: int = int(
    _env("DASHBOARD_LLM_FALLBACK_MAX_APPS", "3")
)

# --- App card enrichment (AE1+): attach pod/app metrics + full OCP resource
# inventory to each app card. Default off = report byte-identical to today. ---
# SA1: attach image digest (from pod imageID) onto change_context.
DASHBOARD_CHANGE_DIGEST: bool = _env(
    "DASHBOARD_CHANGE_DIGEST", "true"
).lower() in {"1", "true", "yes"}
# SA1: What-changed block (RS previous image + scan-over-scan delta). Default on.
DASHBOARD_WHAT_CHANGED: bool = _env(
    "DASHBOARD_WHAT_CHANGED", "true"
).lower() in {"1", "true", "yes"}

APP_CARD_ENRICHMENT: bool = _env("APP_CARD_ENRICHMENT", "false").lower() in {
    "1",
    "true",
    "yes",
}
# Startup triage (Stage 2): deterministic failed-app analysis from pod state,
# events, and recent pod logs. Default on when enrichment is enabled.
DASHBOARD_STARTUP_TRIAGE: bool = _env("DASHBOARD_STARTUP_TRIAGE", "true").lower() in {
    "1",
    "true",
    "yes",
}
DASHBOARD_LOG_TAIL_LINES: int = int(_env("DASHBOARD_LOG_TAIL_LINES", "50"))
DASHBOARD_TRIAGE_MAX_PODS: int = int(_env("DASHBOARD_TRIAGE_MAX_PODS", "2"))

# --- Agentic dashboard deep diagnosis (AD0+): default off for safe rollout. ---
DASHBOARD_AGENTIC_DIAG: bool = _env("DASHBOARD_AGENTIC_DIAG", "false").lower() in {
    "1",
    "true",
    "yes",
}
DASHBOARD_AGENTIC_APP_MAX_TIME_SEC: int = int(
    _env("DASHBOARD_AGENTIC_APP_MAX_TIME_SEC", "45")
)
DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS: int = int(
    _env("DASHBOARD_AGENTIC_APP_MAX_MCP_CALLS", "10")
)
DASHBOARD_AGENTIC_APP_MAX_RETRIES: int = int(
    _env("DASHBOARD_AGENTIC_APP_MAX_RETRIES", "1")
)
DASHBOARD_AGENTIC_MAX_CONCURRENCY: int = int(
    _env("DASHBOARD_AGENTIC_MAX_CONCURRENCY", "3")
)
DASHBOARD_AGENTIC_QUEUE_TTL_SEC: int = int(
    _env("DASHBOARD_AGENTIC_QUEUE_TTL_SEC", "300")
)
DASHBOARD_AGENTIC_ONLY_FAILED: bool = _env(
    "DASHBOARD_AGENTIC_ONLY_FAILED", "true"
).lower() in {"1", "true", "yes"}
DASHBOARD_AGENTIC_PROGRESSIVE_UPDATES: bool = _env(
    "DASHBOARD_AGENTIC_PROGRESSIVE_UPDATES", "true"
).lower() in {"1", "true", "yes"}
DASHBOARD_AGENTIC_AUTO_ENQUEUE: bool = _env(
    "DASHBOARD_AGENTIC_AUTO_ENQUEUE", "false"
).lower() in {"1", "true", "yes"}
DASHBOARD_AGENTIC_USE_REDIS: bool = _env(
    "DASHBOARD_AGENTIC_USE_REDIS", "false"
).lower() in {"1", "true", "yes"}
DASHBOARD_AGENTIC_REDIS_URL: str = _env(
    "DASHBOARD_AGENTIC_REDIS_URL", "redis://localhost:6379/0"
)
DASHBOARD_AGENTIC_AUDIT_LOG_PATH: str = _env(
    "DASHBOARD_AGENTIC_AUDIT_LOG_PATH", "./data/agentic_approvals.log"
)
# E7: when true, Approve may execute allowlisted mutations (oc scale / delete pod).
# Default false = audit + copy/handoff only (never mutate the cluster).
DASHBOARD_AGENTIC_EXECUTE_APPROVED: bool = _env(
    "DASHBOARD_AGENTIC_EXECUTE_APPROVED", "false"
).lower() in {"1", "true", "yes"}
# RP0+: multi-step remediation playbooks on agent analysis (crash_loop / image_pull /
# selector_mismatch first). Default off until enabled for sandbox.
DASHBOARD_AGENTIC_REMEDIATION_PLAN: bool = _env(
    "DASHBOARD_AGENTIC_REMEDIATION_PLAN", "false"
).lower() in {"1", "true", "yes"}
# RP3: execute real read-only MCP calls for playbook read/verify steps.
# Requires DASHBOARD_AGENTIC_REMEDIATION_PLAN. Default off.
DASHBOARD_AGENTIC_LIVE_MCP_READS: bool = _env(
    "DASHBOARD_AGENTIC_LIVE_MCP_READS", "false"
).lower() in {"1", "true", "yes"}

# --- Reasoning system (R0+): Fact→Finding→Contract scoring.
# off = legacy scorers only (default, safe).
# shadow = legacy result + log compare with reasoner.
# on = use reasoner (symptom packs + contracts).
DIAGNOSTIC_REASONING: str = _env("DIAGNOSTIC_REASONING", "off").strip().lower()

# --- Platform diagnosis (PD0+): Tier-2 platform causes in the deterministic
# engine. Requires ``DASHBOARD_DIAGNOSIS`` for scan-time wiring. Default off. ---
DIAGNOSTIC_PLATFORM_CAUSES: bool = _env(
    "DIAGNOSTIC_PLATFORM_CAUSES", "false"
).lower() in {"1", "true", "yes"}

# --- Ingress fault correlation (IG1+): shared ingress snapshot + blast radius.
# Compact Healthy/Degraded indicator; when degraded correlates with app traffic
# failures as cause ``ingress_platform_degraded``. Default off. ---
DASHBOARD_INGRESS_CORRELATION: bool = _env(
    "DASHBOARD_INGRESS_CORRELATION", "false"
).lower() in {"1", "true", "yes"}

# --- RCA engine (detect + bounded ELK). No demo reports. ---
RCA_DETECT_ENABLED: bool = _env("RCA_DETECT_ENABLED", "true").lower() in {
    "1",
    "true",
    "yes",
}
RCA_DB_PATH: str = _env("RCA_DB_PATH", "./data/rca.db")
RCA_INCIDENTS_MAX_PER_APP: int = int(_env("RCA_INCIDENTS_MAX_PER_APP", "3"))
RCA_WINDOW_BEFORE_SEC: int = int(_env("RCA_WINDOW_BEFORE_SEC", "300"))
RCA_WINDOW_AFTER_SEC: int = int(_env("RCA_WINDOW_AFTER_SEC", "60"))
RCA_MAX_WINDOW_SEC: int = int(_env("RCA_MAX_WINDOW_SEC", "7200"))
RCA_MAX_HITS: int = int(_env("RCA_MAX_HITS", "300"))
RCA_ELK_TIMEOUT_SEC: float = float(_env("RCA_ELK_TIMEOUT_SEC", "10"))
RCA_PATTERNS_PATH: str = _env(
    "RCA_PATTERNS_PATH", "RCA-engine/catalog/patterns.yaml"
)
RCA_ELK_PROFILE_PATH: str = _env(
    "RCA_ELK_PROFILE_PATH", "RCA-engine/catalog/elk-profile.json"
)
ELK_URL: str = _env("ELK_URL", "")
ELK_API_KEY: str = _env("ELK_API_KEY", "")
ELK_USERNAME: str = _env("ELK_USERNAME", "")
ELK_PASSWORD: str = _env("ELK_PASSWORD", "")
ELK_INDEX_DEFAULT: str = _env("ELK_INDEX_DEFAULT", "app-logs-*")
ELK_INDEX_ALLOWLIST: str = _env("ELK_INDEX_ALLOWLIST", "app-logs-*")
ELK_VERIFY_SSL: bool = _env("ELK_VERIFY_SSL", "true").lower() in {
    "1",
    "true",
    "yes",
}
ELK_KIBANA_URL: str = _env("ELK_KIBANA_URL", "")


def llm_configured() -> bool:
    """True when an API key is present and LLM mode can be used."""
    return bool(OPENAI_API_KEY and not OPENAI_API_KEY.startswith("sk-REPLACE"))


def ensure_db_dir() -> None:
    """Create the parent directory for the checkpoint DB if missing."""
    parent = Path(SESSION_DB_PATH).parent
    parent.mkdir(parents=True, exist_ok=True)
