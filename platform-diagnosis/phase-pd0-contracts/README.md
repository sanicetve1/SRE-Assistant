# Phase PD0 — Platform snapshot contracts

> **Status:** PASSED (2026-07-17)
> **Flag:** `DIAGNOSTIC_PLATFORM_CAUSES` (default `false`)

## Goal

Add `PlatformSnapshot` / `PlatformRollout` types, `build_platform_snapshot()`, and optional `platform` field on `InvestigationSnapshot`.

## Gate

`pytest tests/platform_diagnosis/pd0` green; flag defaults off.
