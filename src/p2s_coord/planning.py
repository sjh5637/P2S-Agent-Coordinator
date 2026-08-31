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


def _safe_path(repo: Path, raw_path: str) -> tuple[str, str, str]:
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
    resolved_relative = target.relative_to(root).as_posix()
    return relative, resolved_relative, resolved_relative.casefold()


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
        relative_path, _, comparison_key = _safe_path(repo, relative_path)
        path = repo / relative_path
        existed = path.exists()
        return cls(relative_path, comparison_key, path.read_bytes() if existed else b"", existed, after_text)


@dataclass(frozen=True)
class PlannedMutation:
    relative_path: str
    canonical_path: str
    comparison_key: str
    before_bytes: bytes
    existed: bool
    after_text: str
    before_hash: str
    after_hash: str

    @classmethod
    def from_file_mutation(
        cls, mutation: FileMutation, canonical_path: str
    ) -> "PlannedMutation":
        after_bytes = mutation.after_text.encode("utf-8")
        return cls(
            mutation.relative_path.replace("\\", "/"),
            canonical_path,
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
            relative_path, canonical_path, comparison_key = _safe_path(repo, item.relative_path)
            normalized.append(
                (
                    FileMutation(
                        relative_path,
                        comparison_key,
                        item.before_bytes,
                        item.existed,
                        item.after_text,
                    ),
                    canonical_path,
                )
            )
        planned = tuple(
            PlannedMutation.from_file_mutation(item, canonical_path)
            for item, canonical_path in normalized
        )
        if len({item.comparison_key for item in planned}) != len(planned):
            raise ValueError("duplicate mutation paths")
        frozen_metadata = _freeze(metadata)
        canonical = {
            "metadata": _json_value(frozen_metadata),
            "mutations": [
                {
                    "path": item.relative_path,
                    "existed": item.existed,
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
    def checked_target(mutation: PlannedMutation) -> Path:
        try:
            _, canonical_path, comparison_key = _safe_path(plan.repo, mutation.relative_path)
        except ValueError as error:
            raise PlanChangedError(
                f"{mutation.relative_path} changed after planning"
            ) from error
        if (
            comparison_key != mutation.comparison_key
            or canonical_path != mutation.canonical_path
        ):
            raise PlanChangedError(f"{mutation.relative_path} changed after planning")
        return plan.repo / mutation.relative_path

    for mutation in plan.mutations:
        target = checked_target(mutation)
        current = target.read_bytes() if target.exists() else b""
        if target.exists() != mutation.existed or _digest(current) != mutation.before_hash:
            raise PlanChangedError(f"{mutation.relative_path} changed after planning")
    absent_parents: set[Path] = set()
    for mutation in plan.mutations:
        parent = (plan.repo / mutation.relative_path).parent
        while parent != plan.repo and not parent.exists():
            absent_parents.add(parent)
            parent = parent.parent
    written: list[PlannedMutation] = []
    try:
        for mutation in plan.mutations:
            target = checked_target(mutation)
            atomic_write_text(target, mutation.after_text)
            written.append(mutation)
    except Exception:
        try:
            for mutation in reversed(written):
                target = plan.repo / mutation.canonical_path
                if mutation.existed:
                    atomic_write_bytes(target, mutation.before_bytes)
                else:
                    target.unlink(missing_ok=True)
            for parent in sorted(absent_parents, key=lambda path: len(path.parts), reverse=True):
                try:
                    parent.rmdir()
                except OSError:
                    pass
        except Exception as rollback_error:
            raise RuntimeError("rollback failed after plan write failure") from rollback_error
        raise
