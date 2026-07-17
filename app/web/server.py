"""OCP Agent API server + dev UI.

Production API (Phase 6):
    POST /api/chat/stream     SSE stream: thinking / tool_call / evidence /
                              clarification / answer / done / error events.
                              thread_id = "{user_id}:{conversation_id}".

Platform API (Phase 12):
    GET  /api/connection/status   cluster reachability and version
    GET  /api/health              full health report for dashboard
    GET  /api/health/summary        lightweight status counts

Dev/validation endpoints:
    GET  /                    chat UI (static HTML)
    POST /api/chat            one turn, plain JSON (kept for scripts/tests)
    GET  /api/state           inspect persisted session state for a thread
    POST /api/tests           run the pytest suite and return the output
    GET  /api/tools           list registered tools and their policy status
    GET  /api/info            mode, model, providers
"""

import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s"
)

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

from app import config as app_config
from app.agent.graph import build_graph, graph_mode
from app.agent.orchestrator import run_turn
from app.agent.session_store import SqliteSessionStore
from app.agent.state import create_initial_state
from app.connection.validate import validate_connection
from app.scanner.app_flows import AppFlowScanner
from app.scanner.health import HealthScanner
from app.web.events import EventTracker, events_from_update, format_sse
from app.tools.policy import build_policy_engine
from app.tools.registry import build_default_registry

logger = logging.getLogger(__name__)

_STATIC_DIR = Path(__file__).parent / "static"
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


@asynccontextmanager
async def lifespan(_app: FastAPI):
    status = validate_connection()
    if status.reachable:
        logger.info(
            "startup: cluster connected (mode=%s, version=%s)",
            status.mode,
            status.cluster_version,
        )
    else:
        logger.warning("startup: cluster not reachable — %s", status.message)

    scan_task: asyncio.Task | None = None
    interval = app_config.DASHBOARD_SCAN_INTERVAL_SEC
    if interval and interval > 0:
        scan_task = asyncio.create_task(_scheduled_scan_loop(interval))
        logger.info("startup: dashboard scheduled scan every %ss", interval)

    try:
        yield
    finally:
        if scan_task is not None:
            scan_task.cancel()
            try:
                await scan_task
            except (asyncio.CancelledError, Exception):
                pass


async def _scheduled_scan_loop(interval: int) -> None:
    """Refresh the default dashboard scan into the cache on a fixed interval."""
    from app.scanner import app_flows_cache

    while True:
        try:
            report = await asyncio.to_thread(_scheduled_scan_once)
            app_flows_cache.store(
                namespace=None, app_filter="all", probe=None, report=report
            )
            logger.info("scheduled scan: dashboard cache refreshed")
        except Exception:
            # Keep the last cache; a transient cluster issue must not kill the loop.
            logger.warning("scheduled scan failed; keeping last cache", exc_info=True)
        await asyncio.sleep(interval)


def _scheduled_scan_once() -> dict:
    """Run one dashboard scan and apply the optional LLM fallback (DD4)."""
    report = (
        AppFlowScanner()
        .run(namespace_filter=None, app_filter="all", probe_routes=None)
        .model_dump()
    )
    if app_config.DASHBOARD_LLM_FALLBACK:
        from app.diagnostic.llm_fallback import apply_llm_fallback

        report = apply_llm_fallback(report)
    return report


app = FastAPI(title="OCP Agent API (Phase 6)", lifespan=lifespan)
_store = SqliteSessionStore()


class ChatRequest(BaseModel):
    thread_id: str
    message: str
    diagnosis_seed: dict | None = None


class StreamChatRequest(BaseModel):
    conversation_id: str
    message: str
    user_id: str = "anonymous"  # replaced by OAuth identity later
    diagnosis_seed: dict | None = None

    @property
    def thread_id(self) -> str:
        return f"{self.user_id}:{self.conversation_id}"


class TestRequest(BaseModel):
    suite: str = "all"  # "all" | "phase01" | ... | "phase06"


@app.get("/")
async def index():
    return FileResponse(_STATIC_DIR / "index.html")


@app.get("/api/info")
async def info():
    mode = graph_mode()
    return {
        "mode": mode,  # "llm" | "deterministic"
        "model": app_config.LLM_MODEL if mode == "llm" else None,
        "max_tool_iterations": app_config.MAX_TOOL_ITERATIONS,
        "providers": app_config.TOOL_PROVIDERS,
        "fact_extractor_profile": app_config.FACT_EXTRACTOR_PROFILE,
        "mcp_server_url": app_config.MCP_SERVER_URL,
        "watch_namespaces": app_config.WATCH_NAMESPACES,
        "connection_mode": app_config.CONNECTION_MODE,
        "dashboard_probe_routes": app_config.DASHBOARD_PROBE_ROUTES,
        "dashboard_probe_samples": app_config.DASHBOARD_PROBE_SAMPLES,
    }


@app.get("/api/connection/status")
async def connection_status():
    return validate_connection().model_dump()


@app.get("/api/health")
async def health_report(
    namespace: str | None = Query(default=None),
    scope: str | None = Query(default=None, description="cluster | namespace | all"),
):
    report = HealthScanner().run(namespace_filter=namespace, scope=scope)
    return report.model_dump()


@app.get("/api/apps/flows")
async def app_flows_report(
    namespace: str | None = Query(default=None),
    filter: str | None = Query(default="all", alias="filter"),
    probe: bool | None = Query(default=None),
    refresh: bool = Query(default=False),
):
    app_filter = filter if filter in {"all", "failing", "routes", "demo"} else "all"

    def _scan() -> dict:
        return AppFlowScanner().run(
            namespace_filter=namespace,
            app_filter=app_filter,
            probe_routes=probe if probe is not None else None,
        ).model_dump()

    from app.scanner import app_flows_cache

    return await asyncio.to_thread(
        app_flows_cache.get_report,
        _scan,
        namespace=namespace,
        app_filter=app_filter,
        probe=probe,
        ttl_sec=app_config.DASHBOARD_SCAN_INTERVAL_SEC,
        refresh=refresh,
    )


@app.post("/api/apps/scan")
async def app_flows_scan(
    namespace: str | None = Query(default=None),
    filter: str | None = Query(default="all", alias="filter"),
    probe: bool | None = Query(default=None),
):
    """Manual 'Run check now' — force a fresh scan and update the cache."""
    app_filter = filter if filter in {"all", "failing", "routes", "demo"} else "all"

    def _scan() -> dict:
        return AppFlowScanner().run(
            namespace_filter=namespace,
            app_filter=app_filter,
            probe_routes=probe if probe is not None else None,
        ).model_dump()

    from app.scanner import app_flows_cache

    return await asyncio.to_thread(
        app_flows_cache.get_report,
        _scan,
        namespace=namespace,
        app_filter=app_filter,
        probe=probe,
        ttl_sec=app_config.DASHBOARD_SCAN_INTERVAL_SEC,
        refresh=True,
    )


@app.get("/api/health/summary")
async def health_summary():
    report = HealthScanner().run()
    return {
        "generated_at": report.generated_at,
        "connection_mode": report.connection_mode,
        "cluster_version": report.cluster_version,
        "summary": report.summary.model_dump(),
        "worst_status": _worst_status(report),
    }


def _worst_status(report) -> str:
    priority = {"fail": 4, "warn": 3, "no_access": 2, "unavailable": 1, "pass": 0}
    if not report.checks:
        return "unavailable"
    return max(report.checks, key=lambda c: priority.get(c.status, 0)).status


async def _stream_turn(
    thread_id: str, message: str, diagnosis_seed: dict | None = None
):
    """Run one turn, yielding SSE events as each graph node completes."""
    graph = build_graph(_store)
    input_state = create_initial_state()
    input_state["current_question"] = message
    if diagnosis_seed:
        input_state["diagnosis_seed"] = diagnosis_seed
    tracker = EventTracker()

    try:
        async for chunk in graph.astream(
            input_state,
            config={"configurable": {"thread_id": thread_id}},
            stream_mode="updates",
        ):
            for node, update in chunk.items():
                for event, payload in events_from_update(node, update, tracker):
                    yield format_sse(event, payload)
    except Exception as exc:
        logger.exception("stream turn failed for thread %s", thread_id)
        yield format_sse("error", {"message": str(exc)})


@app.post("/api/chat/stream")
async def chat_stream(req: StreamChatRequest):
    return StreamingResponse(
        _stream_turn(req.thread_id, req.message, req.diagnosis_seed),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/chat")
async def chat(req: ChatRequest):
    state = await run_turn(
        req.thread_id,
        req.message,
        store=_store,
        diagnosis_seed=req.diagnosis_seed,
    )
    last_assistant = next(
        (m for m in reversed(state["messages_recent"]) if m["role"] == "assistant"),
        None,
    )
    return {
        "answer": last_assistant["content"] if last_assistant else "",
        "suggested_actions": state.get("suggested_actions") or [],
        "diagnosis": state.get("diagnosis"),
        "turn_count": state["turn_count"],
        "state": state,
    }


@app.get("/api/state")
async def get_state(thread_id: str):
    state = await _store.load(thread_id)
    if state is None:
        return JSONResponse({"error": f"no session for thread '{thread_id}'"}, 404)
    return state


@app.get("/api/tools")
async def list_tools():
    registry = build_default_registry()
    policy = build_policy_engine()
    tools = []
    for tool in await registry.list_tools():
        allowed, reason = policy.check(tool["qualified_name"])
        tools.append(
            {
                "qualified_name": tool["qualified_name"],
                "description": tool["description"],
                "category": tool["category"],
                "allowed": allowed,
                "policy_reason": reason,
            }
        )
    return {"providers": registry.provider_names, "tools": tools}


@app.post("/api/tests")
async def run_tests(req: TestRequest):
    target = (
        f"tests/{req.suite}"
        if req.suite.startswith("phase") and (_PROJECT_ROOT / "tests" / req.suite).is_dir()
        else "tests"
    )

    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "pytest",
        target,
        "-v",
        "--tb=short",
        cwd=str(_PROJECT_ROOT),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    stdout, _ = await proc.communicate()
    return {
        "suite": req.suite,
        "exit_code": proc.returncode,
        "passed": proc.returncode == 0,
        "output": stdout.decode(errors="replace"),
    }
