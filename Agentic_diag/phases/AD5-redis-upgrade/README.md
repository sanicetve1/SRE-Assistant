# AD5 — Redis Queue/State Upgrade

## Scope

Move in-memory queue/state to Redis for durability, multi-process correctness, and enterprise scale.

## Implementation Tasks

1. Introduce Redis-backed job store and queue.
2. Add dedupe locks per `{namespace, app, scan_id}`.
3. Add TTL + heartbeat + orphan reaper.
4. Add startup checks and graceful degradation when Redis unavailable.

## Pass Criteria

- Worker restart does not lose all running state.
- Duplicate enqueue for same app/scan is prevented.
- Redis outage does not crash dashboard request path.

## Real Test Cases

- `TC-AD5-01`: Restart worker during running job -> job recovered or safely retried.
- `TC-AD5-02`: Duplicate enqueue race -> one active job only.
- `TC-AD5-03`: Redis unavailable -> deterministic dashboard still loads, agentic status degrades gracefully.
- `TC-AD5-04`: TTL cleanup removes stale jobs and locks.

## Rollback

- Disable Redis mode + disable agentic master switch.
