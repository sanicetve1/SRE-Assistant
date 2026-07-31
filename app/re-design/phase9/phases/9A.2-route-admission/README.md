# Phase 9A.2 — Route admitted reason

Detect OpenShift Route `status.ingress[].conditions[type=Admitted]` failures and surface reason/message (e.g. HostAlreadyClaimed). Cause: `route_not_admitted`.
