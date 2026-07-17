"""Cause catalog registry.

D01: stub API. D02: loads Tier-1 entries from causes_v1 (matchers live there).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.diagnostic.types import CauseId, HopId, Severity


@dataclass(frozen=True)
class CauseEntry:
    id: CauseId
    hop: HopId
    severity: Severity = "medium"
    version: int = 1
    description: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)


class CauseCatalog:
    def __init__(self, entries: tuple[CauseEntry, ...] | None = None) -> None:
        self._by_id: dict[str, CauseEntry] = {}
        if entries is None:
            from app.diagnostic.catalog.causes_v1 import TIER1_ENTRIES

            entries = TIER1_ENTRIES
        for entry in entries:
            self.register(entry)

    def register(self, entry: CauseEntry) -> None:
        self._by_id[entry.id] = entry

    def get(self, cause_id: str) -> CauseEntry | None:
        return self._by_id.get(cause_id)

    def list_ids(self) -> list[str]:
        return sorted(self._by_id)

    def for_hop(self, hop: HopId) -> list[CauseEntry]:
        return [e for e in self._by_id.values() if e.hop == hop]

    def __len__(self) -> int:
        return len(self._by_id)


_default: CauseCatalog | None = None


def get_default_catalog() -> CauseCatalog:
    global _default
    if _default is None:
        _default = CauseCatalog()
    return _default


def reset_default_catalog() -> None:
    """Test helper — clear singleton."""
    global _default
    _default = None
