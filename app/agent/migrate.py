"""State schema migration. v1 is the initial schema, so this is a no-op today.

When schema_version bumps to 2+, add migration steps keyed by source version
(e.g. legacy scalar focus_pod -> active_subjects[0]).
"""

from app.agent.state import SCHEMA_VERSION, AgentState

CURRENT_VERSION = SCHEMA_VERSION


def migrate_state(state: AgentState) -> AgentState:
    """Upgrade a loaded state to CURRENT_VERSION. No-op for v1."""
    version = state.get("schema_version", 1)
    if version > CURRENT_VERSION:
        raise ValueError(
            f"Checkpoint schema_version {version} is newer than supported "
            f"version {CURRENT_VERSION}"
        )
    # v1 -> v1: nothing to do. Future migrations chain here.
    state["schema_version"] = CURRENT_VERSION
    return state
