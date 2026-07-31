# Phase PD3 — Two-pass scoring

> **Status:** PASSED (2026-07-17)

## Goal

Prefer platform causes when pods are healthy but traffic/endpoints/route fail.

## Gate

`pytest tests/platform_diagnosis/pd3` green; flag off preserves Tier-1-only behavior.
