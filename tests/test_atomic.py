import json
from pathlib import Path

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
