"""Bounded public index for active coordination work."""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from .atomic import atomic_write_json, recoverable_lock as exclusive_lock
from .errors import ConfigError, ConflictError
from .paths import normalize_repo_path

ACTIVE_RECORD_LIMIT = 20
ACTIVE_SUMMARY_LIMIT = 120
_LIFECYCLES = {"active", "paused", "blocked", "handoff-pending", "archived"}
_VERIFICATIONS = {"unverified", "partial", "complete", "accepted-no-change", "superseded"}
_ARCHIVED_VERIFICATIONS = {"complete", "accepted-no-change", "superseded"}
_NON_ARCHIVED_VERIFICATIONS = {"unverified", "partial", "complete"}
_TOP_LEVEL_KEYS = {"records"}
_RECORD_KEYS = {
    "workKey",
    "lifecycleState",
    "verificationResult",
    "owner",
    "scope",
    "baseHead",
    "claimedAt",
    "expiresAt",
    "updatedAt",
    "summary",
    "itemCounts",
}
_ITEM_COUNT_KEYS = {"total", "terminal"}


def _default_case_insensitive() -> bool:
    return os.name == "nt"


class ActiveIndexStore:
    def __init__(self, root: Path, case_insensitive: bool | None = None) -> None:
        self.root = Path(root)
        self.case_insensitive = (
            _default_case_insensitive()
            if case_insensitive is None
            else case_insensitive
        )
        self.runtime_dir = self.root / ".agent-coordination" / "runtime"
        self.path = self.runtime_dir / "active.json"
        self.lock_path = self.runtime_dir / "locks" / "active.lock"

    def load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as error:
            raise ConfigError(f"malformed active index: {error}") from error
        if not isinstance(payload, dict):
            raise ConfigError("malformed active index: expected an object")
        if set(payload) != _TOP_LEVEL_KEYS:
            raise ConfigError(
                "malformed active index: top-level keys must be exactly records"
            )
        if not isinstance(payload["records"], list):
            raise ConfigError("malformed active index: expected object with records list")
        records = payload["records"]
        self._validate(records, persisted=True)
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
        self._validate(records, persisted=False)
        atomic_write_json(self.path, {"records": records})

    def _validate(self, records: object, *, persisted: bool) -> None:
        if not isinstance(records, list):
            raise ConfigError("malformed active index: records must be a list")
        if len(records) > ACTIVE_RECORD_LIMIT:
            if persisted:
                raise ConfigError("malformed active index: more than 20 records")
            raise ConflictError("active index is limited to 20 records")
        seen: set[str] = set()
        for record in records:
            if not isinstance(record, dict):
                raise ConfigError("malformed active index: records must be objects")
            if set(record) != _RECORD_KEYS:
                raise ConfigError(
                    "malformed active index: record keys do not match canonical schema"
                )
            work_key = record.get("workKey")
            if not isinstance(work_key, str) or not work_key.strip():
                raise ConfigError("malformed active index: Work-Key is required")
            if work_key in seen:
                raise ConfigError("malformed active index: duplicate Work-Key")
            seen.add(work_key)
            summary = record.get("summary")
            if (
                not isinstance(summary, str)
                or not summary.strip()
                or len(summary) > ACTIVE_SUMMARY_LIMIT
            ):
                raise ConfigError(
                    "malformed active index: summary must be 1-120 characters"
                )
            for field in ("owner", "baseHead"):
                value = record.get(field)
                if not isinstance(value, str) or not value.strip():
                    raise ConfigError(
                        f"malformed active index: {field} must be a nonempty string"
                    )
            lifecycle = record["lifecycleState"]
            verification = record["verificationResult"]
            if lifecycle not in _LIFECYCLES:
                raise ConfigError("malformed active index: invalid lifecycle")
            if verification not in _VERIFICATIONS:
                raise ConfigError("malformed active index: invalid verification")
            allowed = (
                _ARCHIVED_VERIFICATIONS
                if lifecycle == "archived"
                else _NON_ARCHIVED_VERIFICATIONS
            )
            if verification not in allowed:
                raise ConfigError(
                    "malformed active index: lifecycle and verification are not compatible"
                )
            self._validate_scope(record.get("scope"))
            for field in ("claimedAt", "updatedAt", "expiresAt"):
                self._validate_timestamp(record.get(field), field)
            counts = record.get("itemCounts")
            if not isinstance(counts, dict):
                raise ConfigError("malformed active index: itemCounts must be a mapping")
            if set(counts) != _ITEM_COUNT_KEYS:
                raise ConfigError(
                    "malformed active index: itemCounts keys must be total and terminal"
                )
            for key in ("total", "terminal"):
                value = counts.get(key)
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise ConfigError(
                        "malformed active index: itemCounts must be nonnegative integers"
                    )
            if not all(
                isinstance(value, int)
                and not isinstance(value, bool)
                and value >= 0
                for value in counts.values()
            ):
                raise ConfigError(
                    "malformed active index: itemCounts must be nonnegative integers"
                )
            if (
                counts["terminal"] > counts["total"]
            ):
                raise ConfigError(
                    "malformed active index: terminal itemCounts exceed total"
                )

    def _validate_scope(self, scope: object) -> None:
        if not isinstance(scope, list) or not scope:
            raise ConfigError("malformed active index: scope must be nonempty")
        normalized_paths: list[str] = []
        for path in scope:
            if not isinstance(path, str) or not path.strip():
                raise ConfigError(
                    "malformed active index: scope must contain nonempty strings"
                )
            try:
                normalized = normalize_repo_path(
                    self.root, path, self.case_insensitive
                )
            except ConfigError as error:
                raise ConfigError(
                    f"malformed active index: unsafe scope path {path!r}"
                ) from error
            if normalized != path:
                raise ConfigError(
                    f"malformed active index: scope path is not normalized: {path!r}"
                )
            normalized_paths.append(normalized)
        if len(set(normalized_paths)) != len(normalized_paths):
            raise ConfigError("malformed active index: duplicate scope paths")

    @staticmethod
    def _validate_timestamp(value: object, field: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(
                f"malformed active index: {field} must be an aware ISO datetime"
            )
        if "T" not in value and " " not in value:
            raise ConfigError(
                f"malformed active index: {field} must be an aware ISO datetime"
            )
        candidate = value[:-1] + "+00:00" if value.endswith("Z") else value
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError as error:
            raise ConfigError(
                f"malformed active index: {field} must be an aware ISO datetime"
            ) from error
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ConfigError(
                f"malformed active index: {field} must be an aware ISO datetime"
            )
