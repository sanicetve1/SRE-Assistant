

---

# Phase 8 – Production Cache & Background Scan Engine

## Context

We are building an AI-powered OpenShift SRE platform.

The application already contains:

- FastAPI backend
- LangGraph orchestration
- OpenShift MCP read-only tools
- Deterministic application investigation
- Application summaries
- Deep investigation endpoints
- Namespace scanning

Currently the platform performs live OpenShift API calls for every request. This is acceptable for development but is not suitable for production environments.

This phase is dedicated entirely to redesigning the runtime so the platform can efficiently support hundreds of applications and multiple namespaces while minimizing OpenShift API usage.

**Do not modify any investigation logic in this phase.**

Only redesign how data is collected, cached, refreshed, and served.

---



# Overall Goal

Transform the application from a request-driven scanner into an event-driven cached platform.

Current architecture:

```
User Request

↓

FastAPI

↓

OpenShift API

↓

Response
```

Target architecture:

```
                    Scheduler
                        │
                        ▼
              Background Scan Engine
                        │
                        ▼
               OpenShift API (read only)
                        │
                        ▼
              Distributed Cache Layer
                        │
        ┌───────────────┴───────────────┐
        ▼                               ▼
 REST API                       AI Investigation

        │                               │

        └───────────────► Cache ◄──────────────
```

The REST API should almost never communicate directly with OpenShift.

Instead:

- background workers collect data
- cache stores current state
- APIs read cache
- investigations enrich only when necessary

---



# Architecture Requirements

The implementation must be modular.

Create separate modules for:

```
cache/

    cache_manager.py

    redis_provider.py

    memory_provider.py

scanner/

    scheduler.py

    namespace_worker.py

    enrichment_worker.py

    scan_profiles.py

models/

    cache_models.py

services/

    application_service.py

config/

    runtime_config.py
```

Avoid putting business logic inside FastAPI routes.

---



# Feature 1 — Cache Layer

Design an abstraction so cache implementation can be swapped.

Define an interface similar to:

```
CacheProvider

get()

set()

delete()

exists()

expire()

lock()

unlock()
```

Provide two implementations:

Memory cache

Redis cache

The application should switch providers using configuration.

No code changes should be required.

---



# Feature 2 — Namespace Cache

Current cache is effectively global.

Redesign so every namespace has isolated state.

Example:

```
cache

    namespace-a

        applications

        health

        summary

        timestamps

    namespace-b

    namespace-c
```

Each namespace maintains:

Application list

Application summary

Health score

Investigation metadata

Last scan timestamp

Scan duration

Cache version

Resource counts

---



# Feature 3 — Background Scheduler

Implement a scheduler responsible for scanning namespaces continuously.

Requirements:

Scheduler starts automatically.

Namespaces are independently scheduled.

Scanning one namespace must not block another.

Support configurable intervals.

Example:

```
dev

30 sec

prod

10 sec

uat

60 sec
```

Workers must execute independently.

---



# Feature 4 — Incremental Scanning

Do not rebuild namespace state every cycle.

Instead:

```
Deployment changed?

↓

Only update deployment cache
```

```
Pod changed?

↓

Only update pod data
```

```
Route changed?

↓

Only update route information
```

If nothing changed, avoid unnecessary processing.

Design the architecture so incremental updates can later leverage Kubernetes watch events.

Do not implement watches yet.

Simply prepare for them.

---



# Feature 5 — Scan Profiles

Implement configurable scan modes.

Example:

Fast

```
scan every 10 seconds

minimal enrichment
```

Balanced

```
30 seconds

normal enrichment
```

Economy

```
120 seconds

summary only
```

The profile controls:

scan frequency

resource collection

enrichment depth

metrics collection

event collection

---



# Feature 6 — Smart Enrichment

Healthy applications should not receive expensive enrichment.

Example:

Healthy

Collect:

Route

Service

Pods

Deployment

Skip:

Events

Logs

Metrics

Warnings

Critical

Collect:

Everything

This should dramatically reduce OpenShift API traffic.

Implement enrichment policies that are configurable.

---



# Feature 7 — Investigation Priority Queue

Create an internal priority queue.

Priority:

Critical

Warning

Healthy

Background workers should process important applications first.

Example:

```
Critical

↓

Events

↓

Logs

↓

Metrics
```

Healthy applications should be processed last.

---



# Feature 8 — Cache Expiration

Every cache object should contain metadata.

Example:

```
last_updated

ttl

source

scan_duration

version

status

checksum
```

The system should determine freshness without requiring API requests.

---



# Feature 9 — Cache Invalidation

Design a clean invalidation strategy.

Support:

Namespace refresh

Application refresh

Deployment refresh

Manual invalidate

TTL expiration

Partial refresh

No global cache clears.

---



# Feature 10 — Background Metrics

Collect runtime metrics.

Track:

Scan duration

Applications scanned

Cache hit ratio

Cache misses

API requests

Worker utilization

Average enrichment time

Average namespace scan time

These metrics should be available via an internal endpoint.

---



# Feature 11 — Concurrency

Namespace workers must execute concurrently.

Requirements:

Scanning one namespace must never delay another.

Slow OpenShift responses should not block the platform.

Use configurable worker limits.

Prevent duplicate scans of the same namespace.

Implement distributed locking so multiple application replicas do not scan the same namespace simultaneously.

---



# Feature 12 — Production Redis Support

Support Redis as the primary production cache.

Requirements:

Connection pooling

Automatic reconnect

TTL support

Distributed locking

Serialization

Compression if required

Graceful fallback if Redis becomes unavailable.

The application should continue operating.

---



# Feature 13 — Resilience

Scanner failures should never crash the application.

Requirements:

Retry failed scans

Backoff strategy

Partial cache preservation

Worker recovery

Timeout handling

Circuit breaker around repeated OpenShift failures

Log failures with sufficient diagnostic information.

---



# Feature 14 — Runtime Configuration

All runtime behavior must be configurable.

Examples:

```
SCAN_INTERVAL

CACHE_PROVIDER

REDIS_URL

MAX_NAMESPACE_WORKERS

MAX_ENRICHMENT_WORKERS

CACHE_TTL

SUMMARY_TTL

ENABLE_REDIS

ENABLE_BACKGROUND_SCAN

ENABLE_INCREMENTAL_SCAN

ENABLE_SMART_ENRICHMENT
```

No hardcoded values.

---



# Feature 15 — API Changes

Existing API contracts should remain unchanged.

Internally:

```
GET /applications
```

must read cache.

Never trigger namespace scans.

Provide additional endpoints:

```
POST /cache/refresh

POST /cache/namespace/{name}/refresh

GET /cache/status

GET /cache/metrics

GET /cache/health
```

---



# Feature 16 — Observability

Add structured logs.

Every scan should record:

Namespace

Start time

Finish time

Duration

Applications

API calls

Cache writes

Errors

Worker ID

Reason for refresh

This should simplify production troubleshooting.

---



# Non-Functional Requirements

The implementation should satisfy the following production targets.

### Performance

- Application summary endpoint: under 200 ms from cache
- Namespace summary endpoint: under 500 ms
- Background scanning should not block REST APIs
- Support at least 500 applications across multiple namespaces
- Reduce OpenShift API traffic by at least 80% compared to current behavior



### Scalability

- Horizontal scaling with multiple API replicas
- Shared Redis cache
- Distributed locking to prevent duplicate scans
- Namespace-level concurrency
- Configurable worker pools



### Reliability

- Scanner failures should not interrupt API availability
- Cache survives worker failures
- Graceful degradation when OpenShift API is slow or temporarily unavailable



### Maintainability

- Clear separation between cache, scanning, enrichment, and API layers
- Dependency injection for cache providers
- Strong typing and documentation
- No business logic inside FastAPI routes

---



# Deliverables

At the end of this phase, the platform should provide:

1. A production-ready caching abstraction with memory and Redis providers
2. Background namespace scanning with configurable scheduling
3. Namespace-isolated cache model
4. Incremental scan architecture ready for future Kubernetes watch integration
5. Smart enrichment based on application health
6. Priority-based background processing
7. Distributed locking for multi-replica deployments
8. Cache invalidation and refresh mechanisms
9. Runtime metrics and health endpoints
10. Comprehensive structured logging and observability
11. Backward-compatible REST APIs that serve cached data by default

---



# Acceptance Criteria

This phase is complete only when:

- The API no longer performs full namespace scans during normal request handling.
- Cached responses are the default path for all summary endpoints.
- Background workers continuously refresh namespace state without blocking API requests.
- Multiple namespaces can be scanned concurrently.
- Redis can replace the in-memory cache without code changes.
- The platform demonstrates stable operation with hundreds of applications across multiple namespaces while significantly reducing OpenShift API traffic.
- The design provides a solid foundation for Phase 9 (Deterministic Investigation Engine) without requiring architectural rework.

**Implementation guidance:** Build this incrementally. Before writing code, produce an architecture design, identify the required refactoring, define interfaces and module boundaries, then implement one feature at a time with unit and integration tests for each milestone. Avoid introducing unnecessary abstractions or features outside the scope of this phase.