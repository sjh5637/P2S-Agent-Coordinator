import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from p2s_coord.atomic import (
    atomic_write_json,
    atomic_write_text,
    create_json_exclusive,
    exclusive_lock,
)
from p2s_coord.errors import ConflictError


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
