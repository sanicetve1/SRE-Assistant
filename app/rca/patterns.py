"""Validated known-error catalog and evidence matching."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class PatternRule:
    id: str
    title: str
    severity: str
    expression: str
    regex: re.Pattern[str]


def load_patterns(path: str) -> list[PatternRule]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("RCA pattern catalog must be a YAML list")
    rules: list[PatternRule] = []
    ids: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("Every RCA pattern must be an object")
        rule_id = str(item.get("id") or "").strip()
        expression = str(item.get("match") or "").strip()
        title = str(item.get("title") or "").strip()
        severity = str(item.get("severity") or "medium").strip().lower()
        if not rule_id or not title or not expression:
            raise ValueError("RCA patterns require id, title, and match")
        if rule_id in ids:
            raise ValueError(f"Duplicate RCA pattern id: {rule_id}")
        if severity not in {"critical", "high", "medium", "low"}:
            raise ValueError(f"Invalid severity for {rule_id}: {severity}")
        if len(expression) > 512:
            raise ValueError(f"Pattern {rule_id} exceeds 512 characters")
        try:
            compiled = re.compile(expression, re.IGNORECASE)
        except re.error as exc:
            raise ValueError(f"Invalid regex for {rule_id}: {exc}") from exc
        ids.add(rule_id)
        rules.append(PatternRule(rule_id, title, severity, expression, compiled))
    return rules


def match_logs(rules: list[PatternRule], logs: list[dict[str, Any]]) -> tuple[list[dict], list[dict]]:
    matches: list[dict] = []
    matched_rows: set[int] = set()
    for rule in rules:
        evidence: list[dict] = []
        all_timestamps: list[str] = []
        count = 0
        for idx, row in enumerate(logs):
            message = str(row.get("message") or "")
            hit = rule.regex.search(message)
            if not hit:
                continue
            count += 1
            matched_rows.add(idx)
            ts = str(row.get("ts") or "")
            if ts:
                all_timestamps.append(ts)
            if len(evidence) < 3:
                evidence.append({
                    "ts": ts,
                    "pod": row.get("pod"),
                    "message": message,
                    "matched_span": hit.group(0),
                    "source": row.get("source"),
                    "pattern_id": rule.id,
                })
        if count:
            matches.append({
                "id": rule.id,
                "title": rule.title,
                "severity": rule.severity,
                "count": count,
                "first_ts": min(all_timestamps) if all_timestamps else None,
                "last_ts": max(all_timestamps) if all_timestamps else None,
                "evidence": evidence,
            })
    other_errors: list[dict] = []
    error_re = re.compile(r"\b(?:ERROR|FATAL|Exception)\b", re.IGNORECASE)
    for idx, row in enumerate(logs):
        if idx in matched_rows or not error_re.search(str(row.get("message") or "")):
            continue
        if len(other_errors) >= 5:
            break
        other_errors.append({
            "ts": row.get("ts") or "",
            "pod": row.get("pod"),
            "message": row.get("message") or "",
            "source": row.get("source"),
        })
    return matches, other_errors


def match_records(
    rules: list[PatternRule], records: list[dict[str, Any]]
) -> list[dict]:
    """Alias used by the investigate engine (matches only, no other_errors)."""
    matches, _other = match_logs(rules, records)
    return matches
