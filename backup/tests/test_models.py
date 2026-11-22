from dataclasses import FrozenInstanceError

import pytest

from p2s_coord.errors import ConflictError, P2SError, PlanChangedError
from p2s_coord.models import (
    LegacyState,
    LifecycleState,
    MemoryDisposition,
    VerificationResult,
    WorkItem,
)


def test_coordination_error_exit_codes() -> None:
    assert P2SError.exit_code == 2
    assert ConflictError.exit_code == 1
    assert PlanChangedError.exit_code == 1


def test_state_enums_expose_contract_values() -> None:
    assert [state.value for state in LifecycleState] == [
        "active",
        "paused",
        "blocked",
        "handoff-pending",
        "archived",
    ]
    assert [result.value for result in VerificationResult] == [
        "unverified",
        "partial",
        "complete",
        "accepted-no-change",
        "superseded",
    ]
    assert [disposition.value for disposition in MemoryDisposition] == [
        "updated",
        "not-required",
        "failed",
    ]
    assert [state.value for state in LegacyState] == [
        "legacy-active",
        "transition",
        "p2s-active",
    ]


def test_work_item_is_frozen_and_has_contract_defaults() -> None:
    item = WorkItem(item_id="item-1", summary="Coordinate agents")
    another_item = WorkItem(item_id="item-2", summary="Document outcomes")

    assert item.required is True
    assert item.verification is VerificationResult.UNVERIFIED
    assert item.evidence == ()
    assert item.risks == ()
    assert another_item.evidence == ()
    assert another_item.risks == ()
    with pytest.raises(AttributeError):
        item.evidence.append("proof")
    with pytest.raises(AttributeError):
        item.risks.append("risk")
    with pytest.raises(FrozenInstanceError):
        item.summary = "Changed"
