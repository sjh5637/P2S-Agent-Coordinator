"""Reviewable, conflict-checked file mutation plans."""

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
from pathlib import PurePosixPath, PureWindowsPath
from types import MappingProxyType
from typing import Any, Callable, Mapping

from .atomic import atomic_write_bytes, atomic_write_text, unlink_if_unchanged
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
class FileObservation:
    """A read-only file identity/content guard attached to a mutation plan."""

    relative_path: str
    canonical_path: str
    comparison_key: str
    existed: bool
    before_hash: str

    @classmethod
    def capture(cls, repo: Path, relative_path: str) -> "FileObservation":
        relative_path, canonical_path, comparison_key = _safe_path(repo, relative_path)
        path = repo / relative_path
        existed = path.exists()
        before = path.read_bytes() if existed else b""
        return cls(
            relative_path,
            canonical_path,
            comparison_key,
            existed,
            _digest(before),
        )

    @classmethod
    def from_bytes(
        cls,
        repo: Path,
        relative_path: str,
        before_bytes: bytes,
        *,
        existed: bool,
    ) -> "FileObservation":
        relative_path, canonical_path, comparison_key = _safe_path(repo, relative_path)
        return cls(
            relative_path,
            canonical_path,
            comparison_key,
            existed,
            _digest(before_bytes),
        )


@dataclass(frozen=True)
class RepositoryObservation:
    """An opaque, re-readable repository fact guarded by its content hash."""

    name: str
    before_hash: str
    reader: Callable[[Path], bytes]

    @classmethod
    def capture(
        cls, repo: Path, name: str, reader: Callable[[Path], bytes]
    ) -> "RepositoryObservation":
        if (
            not isinstance(name, str)
            or not name
            or len(name) > 128
            or any(ord(character) < 32 for character in name)
        ):
            raise ValueError("repository observation name is invalid")
        value = reader(Path(repo))
        if not isinstance(value, bytes):
            raise TypeError("repository observation reader must return bytes")
        return cls(name, _digest(value), reader)

    @classmethod
    def from_bytes(
        cls,
        name: str,
        before_bytes: bytes,
        reader: Callable[[Path], bytes],
    ) -> "RepositoryObservation":
        if (
            not isinstance(name, str)
            or not name
            or len(name) > 128
            or any(ord(character) < 32 for character in name)
        ):
            raise ValueError("repository observation name is invalid")
        if not isinstance(before_bytes, bytes):
            raise TypeError("repository observation bytes must be bytes")
        return cls(name, _digest(before_bytes), reader)

@dataclass(frozen=True)
class MutationPlan:
    repo: Path
    mutations: tuple[PlannedMutation, ...]
    observations: tuple[FileObservation, ...]
    repository_observations: tuple[RepositoryObservation, ...]
    metadata: Mapping[str, Any]
    plan_id: str

    @property
    def planId(self) -> str:
        return self.plan_id

    @classmethod
    def create(
        cls,
        repo: Path,
        mutations: tuple[FileMutation, ...],
        metadata: Mapping[str, Any],
        observations: tuple[FileObservation, ...] = (),
        repository_observations: tuple[RepositoryObservation, ...] = (),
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
        normalized_observations_list: list[FileObservation] = []
        for item in observations:
            relative_path, canonical_path, comparison_key = _safe_path(
                repo, item.relative_path
            )
            if (
                canonical_path != item.canonical_path
                or comparison_key != item.comparison_key
            ):
                raise ValueError("observation path changed before plan creation")
            normalized_observations_list.append(
                FileObservation(
                    relative_path,
                    canonical_path,
                    comparison_key,
                    item.existed,
                    item.before_hash,
                )
            )
        normalized_observations = tuple(normalized_observations_list)
        if len({item.comparison_key for item in normalized_observations}) != len(
            normalized_observations
        ):
            raise ValueError("duplicate observation paths")
        if len({item.name for item in repository_observations}) != len(
            repository_observations
        ):
            raise ValueError("duplicate repository observations")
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
            "observations": [
                {
                    "path": item.relative_path,
                    "existed": item.existed,
                    "before": item.before_hash,
                }
                for item in sorted(
                    normalized_observations, key=lambda item: item.relative_path
                )
            ],
            "repositoryObservations": [
                {"name": item.name, "before": item.before_hash}
                for item in sorted(repository_observations, key=lambda item: item.name)
            ],
        }
        plan_id = _digest(
            json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        )
        return cls(
            repo.resolve(),
            planned,
            normalized_observations,
            tuple(repository_observations),
            frozen_metadata,
            plan_id,
        )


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
        return plan.repo / mutation.canonical_path

    def validate_before_target(mutation: PlannedMutation) -> None:
        target = checked_target(mutation)
        current = target.read_bytes() if target.exists() else b""
        if target.exists() != mutation.existed or _digest(current) != mutation.before_hash:
            raise PlanChangedError(f"{mutation.relative_path} changed after planning")

    def checked_rollback_target(mutation: PlannedMutation) -> Path:
        try:
            _, canonical_path, comparison_key = _safe_path(
                plan.repo, mutation.canonical_path
            )
        except ValueError as error:
            raise PlanChangedError(
                f"{mutation.relative_path} changed before rollback"
            ) from error
        if (
            comparison_key != mutation.comparison_key
            or canonical_path != mutation.canonical_path
        ):
            raise PlanChangedError(
                f"{mutation.relative_path} changed before rollback"
            )
        return plan.repo / mutation.canonical_path

    def validate_written_target(mutation: PlannedMutation) -> Path:
        target = checked_rollback_target(mutation)
        current = target.read_bytes() if target.exists() else b""
        if not target.exists() or _digest(current) != mutation.after_hash:
            raise PlanChangedError(
                f"{mutation.relative_path} changed before rollback"
            )
        return target

    for observation in plan.repository_observations:
        current = observation.reader(plan.repo)
        if not isinstance(current, bytes) or _digest(current) != observation.before_hash:
            raise PlanChangedError(
                f"repository state {observation.name} changed after planning"
            )
    for observation in plan.observations:
        try:
            _, canonical_path, comparison_key = _safe_path(
                plan.repo, observation.relative_path
            )
        except ValueError as error:
            raise PlanChangedError(
                f"{observation.relative_path} changed after planning"
            ) from error
        path = plan.repo / observation.relative_path
        current = path.read_bytes() if path.exists() else b""
        if (
            canonical_path != observation.canonical_path
            or comparison_key != observation.comparison_key
            or path.exists() != observation.existed
            or _digest(current) != observation.before_hash
        ):
            raise PlanChangedError(
                f"{observation.relative_path} changed after planning"
            )
    for mutation in plan.mutations:
        validate_before_target(mutation)
    absent_parents: set[Path] = set()
    for mutation in plan.mutations:
        parent = (plan.repo / mutation.relative_path).parent
        while parent != plan.repo and not parent.exists():
            absent_parents.add(parent)
            parent = parent.parent
    written: list[tuple[PlannedMutation, os.stat_result]] = []
    try:
        for mutation in plan.mutations:
            target = checked_target(mutation)
            validate = lambda mutation=mutation: checked_target(mutation)
            prepublication_rejected = False

            def pre_publish_validate(mutation=mutation) -> None:
                nonlocal prepublication_rejected
                try:
                    validate_before_target(mutation)
                except Exception:
                    prepublication_rejected = True
                    raise

            try:
                atomic_write_text(
                    target,
                    mutation.after_text,
                    validate=validate,
                    pre_publish_validate=pre_publish_validate,
                )
            except Exception:
                if prepublication_rejected:
                    # A rejected precondition cannot have published this write,
                    # even when a concurrent edit matches the planned output.
                    raise
                try:
                    rollback_target = checked_rollback_target(mutation)
                    current = (
                        rollback_target.read_bytes()
                        if rollback_target.exists()
                        else b""
                    )
                    if (
                        rollback_target.exists()
                        and _digest(current) == mutation.after_hash
                    ):
                        written.append(
                            (mutation, rollback_target.stat(follow_symlinks=False))
                        )
                except (OSError, PlanChangedError):
                    # The original publication error remains the most precise
                    # report when the canonical target can no longer be bound.
                    pass
                raise
            written.append((mutation, target.stat(follow_symlinks=False)))
    except Exception:
        try:
            for mutation, written_stat in reversed(written):
                target = checked_rollback_target(mutation)
                validate = lambda mutation=mutation: checked_rollback_target(mutation)
                pre_publish_validate = (
                    lambda mutation=mutation: validate_written_target(mutation)
                )
                if mutation.existed:
                    atomic_write_bytes(
                        target,
                        mutation.before_bytes,
                        validate=validate,
                        pre_publish_validate=pre_publish_validate,
                    )
                else:
                    unlink_if_unchanged(
                        target, written_stat, validate=validate
                    )
            for parent in sorted(absent_parents, key=lambda path: len(path.parts), reverse=True):
                try:
                    parent.rmdir()
                except OSError:
                    pass
        except Exception as rollback_error:
            raise RuntimeError("rollback failed after plan write failure") from rollback_error
        raise
