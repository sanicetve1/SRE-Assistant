"""CLI for manual Phase 1 testing.

Usage:
    python scripts/run_phase1_turn.py --thread-id "anonymous:test-001" --message "hello turn 1"
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agent.orchestrator import run_turn  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one Phase 1 conversation turn")
    parser.add_argument("--thread-id", required=True, help='e.g. "anonymous:test-001"')
    parser.add_argument("--message", required=True, help="User message for this turn")
    args = parser.parse_args()

    state = asyncio.run(run_turn(args.thread_id, args.message))

    print(json.dumps(state, indent=2))
    print(
        f"\n--- turn_count={state['turn_count']} "
        f"messages_recent={len(state['messages_recent'])} "
        f"schema_version={state['schema_version']} ---"
    )


if __name__ == "__main__":
    main()
