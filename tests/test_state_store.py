import json
from pathlib import Path

import pytest

from p2s_coord.errors import ConfigError, ConflictError
from p2s_coord.state_store import ActiveIndexStore


def record(number: int) -> dict[str, object]:
    return {
        "workKey": f"work-{number}", "lifecycle": "active",
        "verification": "unverified", "owner": "agent",
        "scope": [f"src/{number}.py"], "baseHead": "abc",
        "createdAt": "2026-09-01T00:00:00Z",
        "updatedAt": "2026-09-01T00:00:00Z",
        "expiresAt": "2026-09-01T01:00:00Z", "summary": "work",
        "itemCounts": {"total": 0, "complete": 0},
    }


def test_active_index_missing_loads_empty_and_uses_runtime_layout(tmp_path: Path) -> None:
    store = ActiveIndexStore(tmp_path)
    assert store.load() == []
    assert store.path == tmp_path / ".agent-coordination" / "runtime" / "active.json"
    assert store.lock_path == tmp_path / ".agent-coordination" / "runtime" / "locks" / "active.lock"


@pytest.mark.parametrize("payload", [[], {"records": {}}, {"records": ["bad"]}])
def test_active_index_rejects_malformed_state(tmp_path: Path, payload: object) -> None:
    store = ActiveIndexStore(tmp_path)
    store.path.parent.mkdir(parents=True)
    store.path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ConfigError, match="active index"):
        store.load()


def test_active_index_rejects_twenty_first_record(tmp_path: Path) -> None:
    store = ActiveIndexStore(tmp_path)
    store.replace([record(number) for number in range(20)])
    with pytest.raises(ConflictError, match="20"):
        store.append(record(20))
    assert len(store.load()) == 20


def test_active_index_enforces_summary_and_unique_work_keys(tmp_path: Path) -> None:
    store = ActiveIndexStore(tmp_path)
    too_long = record(1)
    too_long["summary"] = "x" * 121
    with pytest.raises(ConfigError, match="summary"):
        store.replace([too_long])
    with pytest.raises(ConfigError, match="duplicate"):
        store.replace([record(1), record(1)])
