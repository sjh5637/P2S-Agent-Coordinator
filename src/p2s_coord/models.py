from dataclasses import dataclass, field
from enum import StrEnum


class LifecycleState(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    BLOCKED = "blocked"
    HANDOFF_PENDING = "handoff-pending"
    ARCHIVED = "archived"


class VerificationResult(StrEnum):
    UNVERIFIED = "unverified"
    PARTIAL = "partial"
    COMPLETE = "complete"
    ACCEPTED_NO_CHANGE = "accepted-no-change"
    SUPERSEDED = "superseded"


class MemoryDisposition(StrEnum):
    UPDATED = "updated"
    NOT_REQUIRED = "not-required"
    FAILED = "failed"


class LegacyState(StrEnum):
    LEGACY_ACTIVE = "legacy-active"
    TRANSITION = "transition"
    P2S_ACTIVE = "p2s-active"


@dataclass(frozen=True)
class WorkItem:
    item_id: str
    summary: str
    required: bool = True
    verification: VerificationResult = VerificationResult.UNVERIFIED
    evidence: tuple[str, ...] = field(default_factory=tuple)
    risks: tuple[str, ...] = field(default_factory=tuple)
