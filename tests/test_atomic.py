import json
from pathlib import Path

import pytest

from p2s_coord.atomic import atomic_write_json, atomic_write_text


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
