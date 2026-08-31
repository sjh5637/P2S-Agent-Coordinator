"""Bounded public index for active coordination work."""

import json
from pathlib import Path
from typing import Any

from .atomic import atomic_write_json, exclusive_lock
from .errors import ConfigError, ConflictError

ACTIVE_RECORD_LIMIT = 20
ACTIVE_SUMMARY_LIMIT = 120
_LIFECYCLES = {"active", "paused", "blocked", "handoff-pending", "archived"}
_VERIFICATIONS = {"unverified", "partial", "complete", "accepted-no-change", "superseded"}


class ActiveIndexStore:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.runtime_dir = self.root / ".agent-coordination" / "runtime"
        self.path = self.runtime_dir / "active.json"
        self.lock_path = self.runtime_dir / "locks" / "active.lock"

    def load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ConfigError(f"malformed active index: {error}") from error
        if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
            raise ConfigError("malformed active index: expected object with records list")
        records = payload["records"]
        self._validate(records)
        return records

    def append(self, record: dict[str, Any]) -> None:
        with exclusive_lock(self.lock_path):
            records = self.load()
            if len(records) >= ACTIVE_RECORD_LIMIT:
                raise ConflictError("active index is limited to 20 records")
            self._write([*records, record])

    def replace(self, records: list[dict[str, Any]], *, locked: bool = False) -> None:
        if locked:
            self._write(records)
            return
        with exclusive_lock(self.lock_path):
            self._write(records)

    def _write(self, records: list[dict[str, Any]]) -> None:
        self._validate(records)
        atomic_write_json(self.path, {"records": records})

    @staticmethod
    def _validate(records: object) -> None:
        if not isinstance(records, list):
            raise ConfigError("malformed active index: records must be a list")
        if len(records) > ACTIVE_RECORD_LIMIT:
            raise ConflictError("active index is limited to 20 records")
        seen: set[str] = set()
        for record in records:
            if not isinstance(record, dict):
                raise ConfigError("malformed active index: records must be objects")
            work_key = record.get("workKey")
            if not isinstance(work_key, str) or not work_key.strip():
                raise ConfigError("malformed active index: Work-Key is required")
            if work_key in seen:
                raise ConfigError("malformed active index: duplicate Work-Key")
            seen.add(work_key)
            summary = record.get("summary")
            if not isinstance(summary, str) or len(summary) > ACTIVE_SUMMARY_LIMIT:
                raise ConfigError("malformed active index: summary exceeds 120 characters")
            if record.get("lifecycle") not in _LIFECYCLES:
                raise ConfigError("malformed active index: invalid lifecycle")
            if record.get("verification") not in _VERIFICATIONS:
                raise ConfigError("malformed active index: invalid verification")
            if not isinstance(record.get("scope"), list) or not all(
                isinstance(path, str) and path for path in record["scope"]
            ):
                raise ConfigError("malformed active index: scope must contain paths")
            for field in ("owner", "baseHead", "createdAt", "updatedAt", "expiresAt"):
                if not isinstance(record.get(field), str):
                    raise ConfigError(f"malformed active index: {field} must be a string")
            counts = record.get("itemCounts")
            if not isinstance(counts, dict) or not all(
                isinstance(counts.get(key), int) and not isinstance(counts.get(key), bool)
                for key in ("total", "complete")
            ):
                raise ConfigError("malformed active index: itemCounts are required")
