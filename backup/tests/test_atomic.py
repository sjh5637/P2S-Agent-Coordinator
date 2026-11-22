import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from p2s_coord.atomic import (
    atomic_write_json,
    atomic_write_text,
    create_json_exclusive,
    create_text_exclusive,
    exclusive_lock,
    recoverable_lock,
    unlink_if_unchanged,
)
from p2s_coord.errors import ConflictError


@pytest.mark.skipif(os.name != "nt", reason="Windows-specific durability contract")
def test_windows_atomic_write_reports_parent_metadata_flush_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import ctypes
    import p2s_coord.atomic as atomic

    target = tmp_path / "state.txt"

    def fail_flush(handle: int) -> int:
        ctypes.set_last_error(5)
        return 0

    monkeypatch.setattr(atomic._kernel32, "FlushFileBuffers", fail_flush)

    with pytest.raises(
        OSError, match="unable to durably publish directory metadata"
    ) as error:
        atomic_write_text(target, "replacement")

    assert error.value.errno == 5
    assert target.read_text(encoding="utf-8") == "replacement"
    assert not list(tmp_path.glob("*.tmp"))


def test_atomic_write_json_replaces_existing_file_without_temp_files(tmp_path: Path) -> None:
    target = tmp_path / "state" / "plan.json"
    target.parent.mkdir()
    target.write_text('{"old": true}\n', encoding="utf-8")

    atomic_write_json(target, {"new": True})

    assert json.loads(target.read_text(encoding="utf-8")) == {"new": True}
    assert target.read_text(encoding="utf-8").endswith("\n")
    assert not list(target.parent.glob("*.tmp"))


def test_atomic_write_text_creates_missing_parent_directories(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "state.txt"

    atomic_write_text(target, "contents")

    assert target.read_text(encoding="utf-8") == "contents"


def test_atomic_write_text_preserves_lf_newlines(tmp_path: Path) -> None:
    target = tmp_path / "state.txt"

    atomic_write_text(target, "a\nb\n")

    assert target.read_bytes() == b"a\nb\n"


def test_atomic_write_text_cleans_temp_file_when_replace_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "state.txt"
    target.write_text("original", encoding="utf-8")

    def fail_replace(source: Path, destination: Path) -> None:
        raise OSError("replace failed")

    if os.name == "nt":
        def fail_bound_replace(*args: object, **kwargs: object) -> None:
            raise OSError("replace failed")
        monkeypatch.setattr("p2s_coord.atomic._win_set_name", fail_bound_replace)
    else:
        monkeypatch.setattr("p2s_coord.atomic.os.replace", fail_replace)

    with pytest.raises(OSError, match="replace failed"):
        atomic_write_text(target, "replacement")

    assert target.read_text(encoding="utf-8") == "original"
    assert not list(tmp_path.glob("*.tmp"))


def test_create_json_exclusive_uses_utf8_lf_and_refuses_overwrite(tmp_path: Path) -> None:
    target = tmp_path / "claim.json"
    create_json_exclusive(target, {"summary": "unicode", "lines": "a\nb"})

    assert target.read_bytes().endswith(b"\n")
    assert b"\r\n" not in target.read_bytes()
    with pytest.raises(FileExistsError):
        create_json_exclusive(target, {"replacement": True})


def test_create_json_exclusive_removes_partial_file_on_sync_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "claim.json"

    def fail_sync(descriptor: int) -> None:
        raise OSError("sync failed")

    monkeypatch.setattr("p2s_coord.atomic.os.fsync", fail_sync)
    with pytest.raises(OSError, match="sync failed"):
        create_json_exclusive(target, {"claim": True})

    assert not target.exists()


def test_create_json_exclusive_does_not_publish_until_complete_temp_is_ready(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "claim.json"

    def interrupt_publish(source: Path, destination: Path) -> None:
        assert destination == target
        assert not destination.exists()
        assert json.loads(Path(source).read_text(encoding="utf-8")) == {"claim": True}
        raise KeyboardInterrupt("stopped before publish")

    if os.name == "nt":
        def interrupt_bound_publish(*args: object, **kwargs: object) -> None:
            assert not target.exists()
            raise KeyboardInterrupt("stopped before publish")
        monkeypatch.setattr("p2s_coord.atomic._win_set_name", interrupt_bound_publish)
    else:
        monkeypatch.setattr("p2s_coord.atomic.os.link", interrupt_publish)
    with pytest.raises(KeyboardInterrupt, match="stopped before publish"):
        create_json_exclusive(target, {"claim": True})

    assert not target.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_create_json_exclusive_concurrently_publishes_exactly_once(tmp_path: Path) -> None:
    target = tmp_path / "claim.json"

    def create(number: int) -> str:
        try:
            create_json_exclusive(target, {"number": number})
        except FileExistsError:
            return "exists"
        return "created"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(create, (1, 2)))

    assert sorted(results) == ["created", "exists"]
    assert json.loads(target.read_text(encoding="utf-8"))["number"] in {1, 2}
    assert not list(tmp_path.glob("*.tmp"))


def test_atomic_write_text_checks_before_content_only_before_publication(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target.txt"
    target.write_bytes(b"before")
    observations: list[bytes] = []

    def validate_before() -> None:
        observations.append(target.read_bytes())
        assert observations == [b"before"]

    atomic_write_text(target, "after", pre_publish_validate=validate_before)

    assert observations == [b"before"]
    assert target.read_bytes() == b"after"


def test_atomic_write_text_preserves_target_when_prepublication_check_fails(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target.txt"
    target.write_bytes(b"concurrent edit")

    def reject_changed_content() -> None:
        raise RuntimeError("content changed")

    with pytest.raises(RuntimeError, match="content changed"):
        atomic_write_text(target, "after", pre_publish_validate=reject_changed_content)

    assert target.read_bytes() == b"concurrent edit"
    assert not list(tmp_path.glob(".*.tmp"))


def test_exclusive_lock_reports_busy_and_cleans_up(tmp_path: Path) -> None:
    lock = tmp_path / "locks" / "active.lock"
    with exclusive_lock(lock):
        assert lock.exists()
        with pytest.raises(ConflictError, match="state lock is busy"):
            with exclusive_lock(lock):
                pass
    assert not lock.exists()


def test_exclusive_lock_cleans_up_after_body_error(tmp_path: Path) -> None:
    lock = tmp_path / "active.lock"
    with pytest.raises(RuntimeError, match="boom"):
        with exclusive_lock(lock):
            raise RuntimeError("boom")
    assert not lock.exists()


def test_recoverable_lock_reuses_stale_file_and_reports_live_contention(
    tmp_path: Path,
) -> None:
    lock = tmp_path / "recoverable.lock"
    lock.write_text("stale", encoding="utf-8")
    with recoverable_lock(lock):
        with pytest.raises(ConflictError, match="state lock is busy"):
            with recoverable_lock(lock):
                pass
    assert lock.exists()
    with recoverable_lock(lock):
        pass


def test_recoverable_lock_rejects_hardlink_without_modifying_source(
    tmp_path: Path,
) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"")
    lock = tmp_path / "linked.lock"
    try:
        os.link(outside, lock)
    except OSError:
        pytest.skip("hardlink creation unavailable")
    with pytest.raises(OSError, match="single-link"):
        with recoverable_lock(lock):
            pass
    assert outside.read_bytes() == b""


def test_unlink_if_unchanged_deletes_only_expected_identity(tmp_path: Path) -> None:
    target = tmp_path / "target.txt"
    target.write_text("first", encoding="utf-8")
    expected = target.stat()
    replacement = tmp_path / "replacement.txt"
    replacement.write_text("second", encoding="utf-8")
    os.replace(replacement, target)
    with pytest.raises(OSError, match="identity changed"):
        unlink_if_unchanged(target, expected)
    assert target.read_text(encoding="utf-8") == "second"
    current = target.stat()
    unlink_if_unchanged(target, current)
    assert not target.exists()


@pytest.mark.skipif(os.name == "nt", reason="POSIX quarantine race contract")
def test_posix_unlink_quarantine_restores_racing_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "target.txt"
    target.write_text("expected", encoding="utf-8")
    expected = target.stat()
    replacement = tmp_path / "replacement.txt"
    replacement.write_text("replacement", encoding="utf-8")
    original = os.rename
    raced = False
    def race(source, destination, *args, **kwargs):
        nonlocal raced
        if source == target.name and str(destination).endswith(".delete") and not raced:
            raced = True
            os.replace(replacement, target)
        return original(source, destination, *args, **kwargs)
    monkeypatch.setattr(os, "rename", race)
    with pytest.raises(OSError, match="during quarantine"):
        unlink_if_unchanged(target, expected)
    assert target.read_text(encoding="utf-8") == "replacement"


def _replace_directory_with_link(directory: Path, parked: Path, external: Path) -> None:
    directory.rename(parked)
    try:
        directory.symlink_to(external, target_is_directory=True)
    except OSError:
        parked.rename(directory)
        pytest.skip("directory symlinks unavailable")


def test_atomic_write_is_bound_to_validated_parent_after_last_validation(tmp_path: Path) -> None:
    parent = tmp_path / "state"
    parent.mkdir()
    target = parent / "record.txt"
    target.write_text("original", encoding="utf-8")
    parked = tmp_path / "state-parked"
    external = tmp_path / "external"
    external.mkdir()
    external_target = external / target.name
    external_target.write_text("external-sentinel", encoding="utf-8")
    validations = 0

    def swap_after_last_validation() -> None:
        nonlocal validations
        validations += 1
        if validations == 3:
            temporary = next(parent.glob(".*.tmp"))
            _replace_directory_with_link(parent, parked, external)
            shutil.copyfile(parked / temporary.name, external / temporary.name)

    if os.name == "nt":
        with pytest.raises(PermissionError):
            atomic_write_text(target, "replacement", validate=swap_after_last_validation)
        assert target.read_text(encoding="utf-8") == "original"
    else:
        atomic_write_text(target, "replacement", validate=swap_after_last_validation)

    assert external_target.read_text(encoding="utf-8") == "external-sentinel"
    if os.name != "nt":
        assert target.read_text(encoding="utf-8") == "external-sentinel"
    assert not list((parked if parked.exists() else parent).glob("*.tmp"))


def test_exclusive_create_is_bound_to_validated_parent_after_last_validation(tmp_path: Path) -> None:
    parent = tmp_path / "state"
    parent.mkdir()
    target = parent / "record.txt"
    parked = tmp_path / "state-parked"
    external = tmp_path / "external"
    external.mkdir()
    validations = 0

    def swap_after_last_validation() -> None:
        nonlocal validations
        validations += 1
        if validations == 3:
            temporary = next(parent.glob(".*.tmp"))
            _replace_directory_with_link(parent, parked, external)
            shutil.copyfile(parked / temporary.name, external / temporary.name)

    if os.name == "nt":
        with pytest.raises(PermissionError):
            create_text_exclusive(target, "safe", validate=swap_after_last_validation)
    else:
        create_text_exclusive(target, "safe", validate=swap_after_last_validation)

    assert not (external / target.name).exists()
    assert not list((parked if parked.exists() else parent).glob("*.tmp"))


def test_exclusive_lock_cleanup_removes_created_lock_after_parent_swap(tmp_path: Path) -> None:
    parent = tmp_path / "locks"
    parent.mkdir()
    lock = parent / "active.lock"
    parked = tmp_path / "locks-parked"
    external = tmp_path / "external-locks"
    external.mkdir()
    sentinel = external / lock.name
    sentinel.write_text("external-sentinel", encoding="utf-8")

    with exclusive_lock(lock):
        if os.name == "nt":
            with pytest.raises(PermissionError):
                _replace_directory_with_link(parent, parked, external)
        else:
            _replace_directory_with_link(parent, parked, external)

    assert sentinel.read_text(encoding="utf-8") == "external-sentinel"
    assert not ((parked if parked.exists() else parent) / lock.name).exists()
