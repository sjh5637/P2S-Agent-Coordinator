"""Reviewable, conflict-checked file mutation plans."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from pathlib import PurePosixPath, PureWindowsPath
from types import MappingProxyType
from typing import Any, Mapping

from .atomic import atomic_write_bytes, atomic_write_text
from .errors import PlanChangedError


def _digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def _safe_path(repo: Path, raw_path: str) -> tuple[str, str]:
    raw = str(raw_path)
    windows = PureWindowsPath(raw)
    posix = PurePosixPath(raw.replace("\\", "/"))
    if not raw or windows.drive or windows.root or posix.is_absolute():
        raise ValueError("mutation paths must be repository-relative")
    normalized_parts: list[str] = []
    for part in posix.parts:
        if part in ("", "."):
            continue
        if part == "..":
            if not normalized_parts:
                raise ValueError("mutation paths must be repository-relative")
            normalized_parts.pop()
            continue
        normalized_parts.append(part)
    parts = tuple(normalized_parts)
    if not parts:
        raise ValueError("mutation paths must be repository-relative")
    root = repo.resolve()
    target = (root.joinpath(*parts)).resolve(strict=False)
    try:
        target.relative_to(root)
    except ValueError as error:
        raise ValueError("mutation paths must be repository-relative") from error
    relative = "/".join(parts)
    return relative, relative.casefold()


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    raise TypeError("plan metadata must be JSON-compatible")


def _json_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_json_value(item) for item in value]
    return value


@dataclass(frozen=True)
class FileMutation:
    """A proposed replacement with the bytes observed while planning."""

    relative_path: str
    comparison_key: str
    before_bytes: bytes
    existed: bool
    after_text: str

    @classmethod
    def capture(cls, repo: Path, relative_path: str, after_text: str) -> "FileMutation":
        relative_path, comparison_key = _safe_path(repo, relative_path)
        path = repo / relative_path
        existed = path.exists()
        return cls(relative_path, comparison_key, path.read_bytes() if existed else b"", existed, after_text)


@dataclass(frozen=True)
class PlannedMutation:
    relative_path: str
    comparison_key: str
    before_bytes: bytes
    existed: bool
    after_text: str
    before_hash: str
    after_hash: str

    @classmethod
    def from_file_mutation(cls, mutation: FileMutation) -> "PlannedMutation":
        after_bytes = mutation.after_text.encode("utf-8")
        return cls(
            mutation.relative_path.replace("\\", "/"),
            mutation.comparison_key,
            mutation.before_bytes,
            mutation.existed,
            mutation.after_text,
            _digest(mutation.before_bytes),
            _digest(after_bytes),
        )


@dataclass(frozen=True)
class MutationPlan:
    repo: Path
    mutations: tuple[PlannedMutation, ...]
    metadata: Mapping[str, Any]
    plan_id: str

    @property
    def planId(self) -> str:
        return self.plan_id

    @classmethod
    def create(
        cls, repo: Path, mutations: tuple[FileMutation, ...], metadata: Mapping[str, Any]
    ) -> "MutationPlan":
        normalized = []
        for item in mutations:
            relative_path, comparison_key = _safe_path(repo, item.relative_path)
            normalized.append(
                FileMutation(
                    relative_path, comparison_key, item.before_bytes, item.existed, item.after_text
                )
            )
        planned = tuple(PlannedMutation.from_file_mutation(item) for item in normalized)
        if len({item.comparison_key for item in planned}) != len(planned):
            raise ValueError("duplicate mutation paths")
        frozen_metadata = _freeze(metadata)
        canonical = {
            "metadata": _json_value(frozen_metadata),
            "mutations": [
                {
                    "path": item.relative_path,
                    "before": item.before_hash,
                    "after": item.after_hash,
                }
                for item in sorted(planned, key=lambda item: item.relative_path)
            ],
        }
        plan_id = _digest(
            json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        )
        return cls(repo.resolve(), planned, frozen_metadata, plan_id)


def apply_plan(plan: MutationPlan) -> None:
    """Apply only when every target is unchanged from plan creation."""
    for mutation in plan.mutations:
        target = plan.repo / mutation.relative_path
        current = target.read_bytes() if target.exists() else b""
        if target.exists() != mutation.existed or _digest(current) != mutation.before_hash:
            raise PlanChangedError(f"{mutation.relative_path} changed after planning")
    written: list[PlannedMutation] = []
    try:
        for mutation in plan.mutations:
            atomic_write_text(plan.repo / mutation.relative_path, mutation.after_text)
            written.append(mutation)
    except Exception:
        try:
            for mutation in reversed(written):
                target = plan.repo / mutation.relative_path
                if mutation.existed:
                    atomic_write_bytes(target, mutation.before_bytes)
                else:
                    target.unlink(missing_ok=True)
        except Exception as rollback_error:
            raise RuntimeError("rollback failed after plan write failure") from rollback_error
        raise
