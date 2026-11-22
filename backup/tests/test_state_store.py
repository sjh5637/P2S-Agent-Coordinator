import json
from pathlib import Path

import pytest

from p2s_coord.errors import ConfigError, ConflictError
from p2s_coord.state_store import ActiveIndexStore


def record(number: int) -> dict[str, object]:
    return {
        "workKey": f"work-{number}", "lifecycleState": "active",
        "verificationResult": "unverified", "owner": "agent",
        "scope": [f"src/{number}.py"], "baseHead": "abc",
        "claimedAt": "2026-09-01T00:00:00Z",
        "updatedAt": "2026-09-01T00:00:00Z",
        "expiresAt": "2026-09-01T01:00:00Z", "summary": "work",
        "itemCounts": {"total": 0, "terminal": 0},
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


def test_active_index_rejects_invalid_utf8_with_stable_error(tmp_path: Path) -> None:
    store = ActiveIndexStore(tmp_path)
    store.path.parent.mkdir(parents=True)
    store.path.write_bytes(b"\xff")

    with pytest.raises(ConfigError, match="malformed active index"):
        store.load()


def test_active_index_rejects_unknown_top_level_keys(tmp_path: Path) -> None:
    store = ActiveIndexStore(tmp_path)
    store.path.parent.mkdir(parents=True)
    store.path.write_text(json.dumps({"records": [], "extra": True}), encoding="utf-8")

    with pytest.raises(ConfigError, match="top-level"):
        store.load()


@pytest.mark.parametrize("mutation", ["extra", "missing", "private"])
def test_active_index_requires_exact_canonical_record_keys(
    tmp_path: Path, mutation: str
) -> None:
    invalid = record(1)
    if mutation == "extra":
        invalid["extra"] = True
    elif mutation == "private":
        invalid["ownerToken"] = "secret"
    else:
        del invalid["updatedAt"]

    with pytest.raises(ConfigError, match="record keys"):
        ActiveIndexStore(tmp_path).replace([invalid])


@pytest.mark.parametrize(
    "counts", [{"total": 0}, {"total": 0, "terminal": 0, "extra": 0}]
)
def test_active_index_requires_exact_item_count_keys(
    tmp_path: Path, counts: dict[str, int]
) -> None:
    invalid = record(1)
    invalid["itemCounts"] = counts

    with pytest.raises(ConfigError, match="itemCounts keys"):
        ActiveIndexStore(tmp_path).replace([invalid])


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


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("workKey", ""),
        ("owner", "  "),
        ("baseHead", ""),
        ("summary", ""),
        ("scope", []),
        ("scope", [123]),
        ("scope", ["../escape"]),
        ("scope", ["src\\not-normalized.py"]),
        ("scope", ["src/a.py", "src/a.py"]),
        ("claimedAt", "2026-09-01"),
        ("claimedAt", "2026-09-01T00:00:00"),
        ("expiresAt", "not-a-date"),
        ("updatedAt", "2026-09-01T00:00:00"),
    ],
)
def test_active_index_rejects_invalid_required_record_fields(
    tmp_path: Path, field: str, value: object
) -> None:
    invalid = record(1)
    invalid[field] = value

    with pytest.raises(ConfigError, match="active index"):
        ActiveIndexStore(tmp_path).replace([invalid])


@pytest.mark.parametrize(
    "counts",
    [
        {"total": True, "terminal": 0},
        {"total": 1, "terminal": -1},
        {"total": 1, "terminal": 2},
    ],
)
def test_active_index_rejects_invalid_item_counts(
    tmp_path: Path, counts: dict[str, object]
) -> None:
    invalid = record(1)
    invalid["itemCounts"] = counts

    with pytest.raises(ConfigError, match="itemCounts"):
        ActiveIndexStore(tmp_path).replace([invalid])


@pytest.mark.parametrize(
    ("lifecycle", "verification"),
    [("archived", "unverified"), ("active", "accepted-no-change"), ("paused", "superseded")],
)
def test_active_index_rejects_incompatible_lifecycle_verification(
    tmp_path: Path, lifecycle: str, verification: str
) -> None:
    invalid = record(1)
    invalid["lifecycleState"] = lifecycle
    invalid["verificationResult"] = verification

    with pytest.raises(ConfigError, match="compatible"):
        ActiveIndexStore(tmp_path).replace([invalid])
