import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from p2s_coord.claims import ClaimRequest, ClaimService
from p2s_coord.errors import ConfigError, ConflictError


NOW = "2026-09-01T00:00:00Z"
EXPIRES = "2026-09-01T02:00:00Z"


def request(key: str = "WK-1", paths: tuple[str, ...] = ("src/feature",), summary: str = "feature") -> ClaimRequest:
    return ClaimRequest(key, "agent-a", paths, summary, "abc123", NOW, EXPIRES)


def private_claim(**changes: object) -> dict[str, object]:
    claim: dict[str, object] = {
        "workKey": "WK-bad",
        "owner": "agent-a",
        "ownerToken": "owner-secret",
        "paths": ["src/feature"],
        "summary": "feature",
        "baseHead": "abc123",
        "claimedAt": NOW,
        "updatedAt": NOW,
        "expiresAt": EXPIRES,
    }
    claim.update(changes)
    return claim


def write_private_claim(service: ClaimService, claim: dict[str, object]) -> None:
    path = service._claim_path("WK-bad")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(claim), encoding="utf-8")


def test_claim_normalizes_slashes_and_case_and_blocks_descendants(tmp_path: Path) -> None:
    service = ClaimService(tmp_path, case_insensitive=True)
    created = service.claim(request(paths=(r"Src\Feature",)))
    assert created["paths"] == ["src/feature"]
    with pytest.raises(ConflictError, match="overlap"):
        service.claim(request("WK-2", ("src/feature/deep/file.py",)))


def test_claim_records_valid_iso_claimed_at(tmp_path: Path) -> None:
    created = ClaimService(tmp_path).claim(request())

    assert created["claimedAt"] == NOW
    assert "createdAt" not in created


def test_generated_owner_token_is_safe_as_a_separate_cli_option_value(tmp_path: Path) -> None:
    created = ClaimService(tmp_path).claim(request())

    assert re.fullmatch(r"[0-9a-f]{48}", created["ownerToken"])


def test_default_case_behavior_can_infer_case_insensitive_platform(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("p2s_coord.claims._default_case_insensitive", lambda: True)
    service = ClaimService(tmp_path)
    service.claim(request(paths=("Src/Feature",)))

    with pytest.raises(ConflictError, match="overlap"):
        service.claim(request("WK-2", ("src/feature/file.py",)))


def test_explicit_case_sensitive_override_wins_over_platform_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("p2s_coord.claims._default_case_insensitive", lambda: True)
    service = ClaimService(tmp_path, case_insensitive=False)
    service.claim(request(paths=("Src/Feature",)))
    service.claim(request("WK-2", ("src/feature/file.py",)))

    assert service.has_claim("WK-2")


def test_claim_allows_nonoverlapping_siblings(tmp_path: Path) -> None:
    service = ClaimService(tmp_path)
    service.claim(request(paths=("src/first",)))
    service.claim(request("WK-2", ("src/second",)))
    assert service.has_claim("WK-2")


@pytest.mark.parametrize("paths", [(), ("",), ("src/a", "src/a"), ("../escape",)])
def test_claim_rejects_empty_duplicate_or_unsafe_paths(tmp_path: Path, paths: tuple[str, ...]) -> None:
    with pytest.raises(ConfigError):
        ClaimService(tmp_path).claim(request(paths=paths))


def test_claim_rejects_exact_work_key_and_twenty_first_claim(tmp_path: Path) -> None:
    service = ClaimService(tmp_path)
    service.claim(request(paths=("src/zero",)))
    with pytest.raises(ConflictError, match="Work-Key"):
        service.claim(request(paths=("src/other",)))
    for number in range(1, 20):
        service.claim(request(f"WK-{number + 1}", (f"src/{number}",)))
    with pytest.raises(ConflictError, match="20"):
        service.claim(request("WK-21", ("src/21",)))


def test_has_claim_is_exact_and_public_metadata_redacts_token(tmp_path: Path) -> None:
    service = ClaimService(tmp_path)
    private = service.claim(request())
    assert service.has_claim("WK-1")
    assert not service.has_claim("wk-1")
    assert "ownerToken" not in service.public_metadata("WK-1")
    assert service.validate_owner_token("WK-1", private["ownerToken"])
    assert not service.validate_owner_token("WK-1", "wrong")


def test_wrong_token_cannot_renew_or_release(tmp_path: Path) -> None:
    service = ClaimService(tmp_path)
    service.claim(request())
    with pytest.raises(ConflictError, match="token"):
        service.renew("WK-1", "wrong", "2026-09-01T03:00:00Z", NOW)
    with pytest.raises(ConflictError, match="token"):
        service.release("WK-1", "wrong")
    assert service.has_claim("WK-1")


@pytest.mark.parametrize("wrong_token", ["잘못된-token", "\udcff"])
def test_unicode_wrong_token_is_a_controlled_conflict(
    tmp_path: Path, wrong_token: str
) -> None:
    service = ClaimService(tmp_path)
    service.claim(request())

    assert not service.validate_owner_token("WK-1", wrong_token)
    with pytest.raises(ConflictError, match="token"):
        service.release("WK-1", wrong_token)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("claimedAt", "2026-09-01"),
        ("claimedAt", "2026-09-01T00:00:00"),
        ("expiresAt", "2026-09-01T02:00:00"),
        ("updatedAt", "2026-09-01T00:00:00"),
    ],
)
def test_persisted_claim_requires_aware_date_times(
    tmp_path: Path, field: str, value: str
) -> None:
    service = ClaimService(tmp_path)
    write_private_claim(service, private_claim(**{field: value}))

    with pytest.raises(ConfigError, match="ISO datetime"):
        service.has_claim("WK-bad")


def test_real_concurrent_overlapping_claims_allow_exactly_one_winner(tmp_path: Path) -> None:
    barrier = threading.Barrier(2)

    def compete(work_key: str, path: str) -> str:
        service = ClaimService(tmp_path)
        barrier.wait()
        try:
            service.claim(request(work_key, (path,)))
        except ConflictError:
            return "conflict"
        return "created"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda args: compete(*args),
                [("WK-A", "src/shared"), ("WK-B", "src/shared/file.py")],
            )
        )

    assert sorted(results) == ["conflict", "created"]
    assert len(ClaimService(tmp_path).active_index.load()) == 1


def test_renew_updates_claim_and_active_index(tmp_path: Path) -> None:
    service = ClaimService(tmp_path)
    claim = service.claim(request())
    renewed = service.renew("WK-1", claim["ownerToken"], "2026-09-01T03:00:00Z", "2026-09-01T00:30:00Z")
    assert renewed["expiresAt"] == "2026-09-01T03:00:00Z"
    active = service.active_index.load()[0]
    assert active["expiresAt"] == "2026-09-01T03:00:00Z"
    assert active["updatedAt"] == "2026-09-01T00:30:00Z"


def test_release_removes_claim_and_active_record(tmp_path: Path) -> None:
    service = ClaimService(tmp_path)
    claim = service.claim(request())
    service.release("WK-1", claim["ownerToken"])
    assert not service.has_claim("WK-1")
    assert service.active_index.load() == []


def test_stale_claim_remains_and_blocks_overlap_until_released(tmp_path: Path) -> None:
    service = ClaimService(tmp_path)
    service.claim(replace(request(), expires_at="2020-01-01T00:00:00Z"))
    with pytest.raises(ConflictError, match="overlap"):
        service.claim(request("WK-2", ("src/feature/file.py",)))


def test_release_to_handoff_keeps_discoverable_record(tmp_path: Path) -> None:
    service = ClaimService(tmp_path)
    claim = service.claim(request())
    service.release_to_handoff("WK-1", claim["ownerToken"], NOW)
    assert not service.has_claim("WK-1")
    assert service.active_index.load()[0]["lifecycleState"] == "handoff-pending"


def test_retain_for_handoff_only_allows_blocked_or_paused(tmp_path: Path) -> None:
    service = ClaimService(tmp_path)
    claim = service.claim(request())
    with pytest.raises(ConfigError, match="blocked or paused"):
        service.retain_for_handoff("WK-1", claim["ownerToken"], "active", NOW)
    retained_at = "2026-09-01T00:30:00Z"
    service.retain_for_handoff("WK-1", claim["ownerToken"], "blocked", retained_at)
    assert service.has_claim("WK-1")
    assert service.active_index.load()[0]["lifecycleState"] == "blocked"
    assert service._load_claim("WK-1")["updatedAt"] == retained_at


def test_takeover_updates_claim_and_index_and_records_audit_metadata(tmp_path: Path) -> None:
    service = ClaimService(tmp_path)
    old = service.claim(request())
    new = service.takeover("WK-1", "agent-b", "owner unavailable", NOW, "2026-09-01T04:00:00Z")
    assert new["owner"] == "agent-b"
    assert new["ownerToken"] != old["ownerToken"]
    assert new["previousOwner"] == "agent-a"
    assert new["reason"] == "owner unavailable"
    active = service.active_index.load()[0]
    assert active["owner"] == "agent-b"
    assert active["expiresAt"] == "2026-09-01T04:00:00Z"
    with pytest.raises(ConfigError, match="reason"):
        service.takeover("WK-1", "agent-c", "  ", NOW, EXPIRES)


def test_summary_is_truncated_in_active_index_only(tmp_path: Path) -> None:
    service = ClaimService(tmp_path)
    long_summary = "x" * 140
    claim = service.claim(request(summary=long_summary))
    assert claim["summary"] == long_summary
    assert service.active_index.load()[0]["summary"] == "x" * 120


def test_claim_rolls_back_private_file_when_index_write_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = ClaimService(tmp_path)

    def fail_replace(records: list[dict[str, object]], *, locked: bool = False) -> None:
        raise OSError("index failed")

    monkeypatch.setattr(service.active_index, "replace", fail_replace)
    with pytest.raises(OSError, match="index failed"):
        service.claim(request())
    assert not service.has_claim("WK-1")
    assert not list(service.claims_dir.glob("*.json"))


def test_release_restores_claim_when_index_write_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = ClaimService(tmp_path)
    claim = service.claim(request())
    original = json.loads(next(service.claims_dir.glob("*.json")).read_text(encoding="utf-8"))
    original_index = service.active_index.load()

    def fail_replace(records: list[dict[str, object]], *, locked: bool = False) -> None:
        raise OSError("index failed")

    monkeypatch.setattr(service.active_index, "replace", fail_replace)
    with pytest.raises(OSError, match="index failed"):
        service.release("WK-1", claim["ownerToken"])
    assert service.has_claim("WK-1")
    assert service._load_claim("WK-1") == original
    assert service.active_index.load() == original_index


@pytest.mark.parametrize("operation", ["renew", "takeover"])
def test_claim_mutation_restores_private_claim_when_index_write_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    service = ClaimService(tmp_path)
    claim = service.claim(request())
    original_claim = service._load_claim("WK-1")
    original_index = service.active_index.load()

    def fail_replace(records: list[dict[str, object]], *, locked: bool = False) -> None:
        raise OSError("index failed")

    monkeypatch.setattr(service.active_index, "replace", fail_replace)
    with pytest.raises(OSError, match="index failed"):
        if operation == "renew":
            service.renew("WK-1", claim["ownerToken"], "2026-09-01T03:00:00Z", NOW)
        else:
            service.takeover("WK-1", "agent-b", "recovery", NOW, EXPIRES)

    assert service._load_claim("WK-1") == original_claim
    assert service.active_index.load() == original_index


def test_retain_failure_leaves_claim_and_index_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = ClaimService(tmp_path)
    claim = service.claim(request())
    original_claim = service._load_claim("WK-1")
    original_index = service.active_index.load()

    def fail_replace(records: list[dict[str, object]], *, locked: bool = False) -> None:
        raise OSError("index failed")

    monkeypatch.setattr(service.active_index, "replace", fail_replace)
    with pytest.raises(OSError, match="index failed"):
        service.retain_for_handoff("WK-1", claim["ownerToken"], "paused", NOW)

    assert service._load_claim("WK-1") == original_claim
    assert service.active_index.load() == original_index


def test_release_to_handoff_restores_index_when_claim_removal_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = ClaimService(tmp_path)
    claim = service.claim(request())
    original_claim = service._load_claim("WK-1")
    original_index = service.active_index.load()
    claim_path = service._claim_path("WK-1")
    original_unlink = Path.unlink

    def fail_claim_unlink(path: Path, *args: object, **kwargs: object) -> None:
        if path == claim_path:
            raise OSError("claim unlink failed")
        original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_claim_unlink)
    with pytest.raises(OSError, match="claim unlink failed"):
        service.release_to_handoff("WK-1", claim["ownerToken"], NOW)

    assert service._load_claim("WK-1") == original_claim
    assert service.active_index.load() == original_index


def test_claim_surfaces_primary_and_rollback_failure_with_remaining_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = ClaimService(tmp_path)
    claim_path = service._claim_path("WK-1")
    original_unlink = Path.unlink

    def fail_replace(records: list[dict[str, object]], *, locked: bool = False) -> None:
        raise OSError("primary index failure")

    def fail_claim_rollback(path: Path, *args: object, **kwargs: object) -> None:
        if path == claim_path:
            raise OSError("rollback unlink failure")
        original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(service.active_index, "replace", fail_replace)
    monkeypatch.setattr(Path, "unlink", fail_claim_rollback)

    with pytest.raises(ConflictError, match="primary index failure.*rollback unlink failure"):
        service.claim(request())

    assert claim_path.exists()
    assert service.active_index.load() == []


def test_release_to_handoff_surfaces_double_failure_and_remaining_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = ClaimService(tmp_path)
    claim = service.claim(request())
    claim_path = service._claim_path("WK-1")
    original_replace = service.active_index.replace
    original_unlink = Path.unlink
    calls = 0

    def fail_restore(records: list[dict[str, object]], *, locked: bool = False) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("rollback index failure")
        original_replace(records, locked=locked)

    def fail_claim_delete(path: Path, *args: object, **kwargs: object) -> None:
        if path == claim_path:
            raise OSError("primary claim deletion failure")
        original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(service.active_index, "replace", fail_restore)
    monkeypatch.setattr(Path, "unlink", fail_claim_delete)

    with pytest.raises(
        ConflictError,
        match="primary claim deletion failure.*rollback index failure",
    ):
        service.release_to_handoff("WK-1", claim["ownerToken"], NOW)

    assert claim_path.exists()
    assert service.active_index.load()[0]["lifecycleState"] == "handoff-pending"


def test_claim_update_surfaces_double_failure_and_remaining_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = ClaimService(tmp_path)
    claim = service.claim(request())
    original_write = __import__("p2s_coord.claims", fromlist=["atomic_write_json"]).atomic_write_json
    writes = 0

    def fail_replace(records: list[dict[str, object]], *, locked: bool = False) -> None:
        raise OSError("primary index failure")

    def fail_restore(path: Path, payload: dict[str, object]) -> None:
        nonlocal writes
        writes += 1
        if writes == 2:
            raise OSError("rollback claim failure")
        original_write(path, payload)

    monkeypatch.setattr(service.active_index, "replace", fail_replace)
    monkeypatch.setattr("p2s_coord.claims.atomic_write_json", fail_restore)

    with pytest.raises(ConflictError, match="primary index failure.*rollback claim failure"):
        service.renew(
            "WK-1", claim["ownerToken"], "2026-09-01T04:00:00Z", "2026-09-01T00:30:00Z"
        )

    assert service._load_claim("WK-1")["expiresAt"] == "2026-09-01T04:00:00Z"
    assert service.active_index.load()[0]["expiresAt"] == EXPIRES


def test_release_surfaces_double_failure_and_remaining_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = ClaimService(tmp_path)
    claim = service.claim(request())

    def fail_replace(records: list[dict[str, object]], *, locked: bool = False) -> None:
        raise OSError("primary index failure")

    def fail_restore(path: Path, payload: dict[str, object]) -> None:
        raise OSError("rollback claim creation failure")

    monkeypatch.setattr(service.active_index, "replace", fail_replace)
    monkeypatch.setattr("p2s_coord.claims.create_json_exclusive", fail_restore)

    with pytest.raises(
        ConflictError,
        match="primary index failure.*rollback claim creation failure",
    ):
        service.release("WK-1", claim["ownerToken"])

    assert not service.has_claim("WK-1")
    assert service.active_index.load()[0]["workKey"] == "WK-1"


@pytest.mark.parametrize(
    "claim",
    [
        private_claim(workKey=None),
        private_claim(owner=""),
        private_claim(ownerToken=""),
        private_claim(paths=[123]),
        private_claim(paths=["../escape"]),
        private_claim(baseHead=123),
        private_claim(claimedAt="not-a-date"),
        private_claim(expiresAt="not-a-date"),
        private_claim(previousOwner=123),
        private_claim(reason=None),
    ],
)
def test_has_claim_rejects_malformed_private_claim_fields(
    tmp_path: Path, claim: dict[str, object]
) -> None:
    service = ClaimService(tmp_path)
    write_private_claim(service, claim)

    with pytest.raises(ConfigError, match="malformed claim file"):
        service.has_claim("WK-bad")


def test_claim_overlap_scan_rejects_malformed_private_claim_without_raw_error(
    tmp_path: Path,
) -> None:
    service = ClaimService(tmp_path)
    write_private_claim(service, private_claim(paths=[None]))

    with pytest.raises(ConfigError, match="malformed claim file"):
        service.claim(request())


def test_claim_read_rejects_invalid_utf8_with_stable_error(tmp_path: Path) -> None:
    service = ClaimService(tmp_path)
    path = service._claim_path("WK-bad")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"\xff")

    with pytest.raises(ConfigError, match="malformed claim file"):
        service.has_claim("WK-bad")


@pytest.mark.parametrize("method", ["public_metadata", "validate_owner_token", "release"])
def test_claim_reading_methods_share_malformed_claim_validation(
    tmp_path: Path, method: str
) -> None:
    service = ClaimService(tmp_path)
    write_private_claim(service, private_claim(expiresAt=[]))

    with pytest.raises(ConfigError, match="malformed claim file"):
        if method == "public_metadata":
            service.public_metadata("WK-bad")
        elif method == "validate_owner_token":
            service.validate_owner_token("WK-bad", "owner-secret")
        else:
            service.release("WK-bad", "owner-secret")
