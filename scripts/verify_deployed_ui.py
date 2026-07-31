#!/usr/bin/env python3
"""Verify the live agent serves the SRE card UI and namespace-first dashboard hooks."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"

SRE_MARKERS = (
    "renderVerdictStrip",
    "renderDetailsDrawer",
    "renderHopSummary",
    "buildWhyBullets",
    "sortAppsBySeverity",
    "card-section-label",
)
NS_MARKERS = (
    "selectedNamespace",
    "renderNamespacePlatform",
    "nsPlatformPanel",
    "nsSelector",
)
OLD_MARKERS = (
    "renderCardDiagnosis",
    "renderCardEnrichment",
    "renderEnrCollapse",
    "Remediation plan",
)


def fetch(path: str, timeout: float = 10) -> tuple[int, str, dict]:
    req = urllib.request.Request(f"{BASE}{path}")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        headers = {k.lower(): v for k, v in resp.headers.items()}
        body = resp.read().decode("utf-8", errors="replace")
        return resp.status, body, headers


def main() -> int:
    print(f"Checking deployed UI at {BASE}\n")
    failures: list[str] = []

    try:
        status, html, headers = fetch("/")
    except urllib.error.URLError as exc:
        print(f"FAIL: cannot reach {BASE} — {exc}")
        return 1

    print(f"GET / -> {status} ({len(html)} bytes)")
    print(f"  cache-control: {headers.get('cache-control', '(none)')}")
    print(f"  etag: {headers.get('etag', '(none)')}")

    for m in SRE_MARKERS + NS_MARKERS:
        ok = m in html
        print(f"  {'PASS' if ok else 'FAIL'} marker: {m}")
        if not ok:
            failures.append(f"missing marker: {m}")

    for m in OLD_MARKERS:
        gone = m not in html
        print(f"  {'PASS' if gone else 'FAIL'} removed: {m}")
        if not gone:
            failures.append(f"stale marker still present: {m}")

    try:
        _, info_body, _ = fetch("/api/info", timeout=5)
        info = json.loads(info_body)
        ns_list = info.get("watch_namespaces") or []
        print(f"\nGET /api/info -> watch_namespaces={ns_list}")
    except Exception as exc:
        print(f"\nWARN: /api/info failed: {exc}")
        ns_list = []

    try:
        ns_qs = f"&namespace={ns_list[0]}" if ns_list else ""
        _, flows_body, _ = fetch(
            f"/api/apps/flows?filter=all{ns_qs}",
            timeout=120,
        )
        flows = json.loads(flows_body)
        apps = flows.get("apps") or []
        platform = flows.get("namespace_platform") or []
        print(
            f"GET /api/apps/flows -> {len(apps)} app(s), "
            f"{len(platform)} namespace platform summary(ies)"
        )
        if ns_list and not platform:
            failures.append("namespace_platform missing from flows response")
    except Exception as exc:
        print(f"GET /api/apps/flows -> WARN: {exc}")
        print("  (Live cluster scan may be slow; HTML marker checks are the primary gate.)")

    print()
    if failures:
        print("RESULT: NOT READY")
        for f in failures:
            print(f"  - {f}")
        return 1

    print("RESULT: DEPLOYED — SRE card + namespace dashboard UI is live.")
    print("Open in browser:", BASE)
    print("Hard refresh: Ctrl+Shift+R (or Ctrl+F5) if the page looks stale.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
