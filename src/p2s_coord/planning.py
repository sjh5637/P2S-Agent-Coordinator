"""Reviewable, conflict-checked file mutation plans."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping

from .atomic import atomic_write_text
from .errors import PlanChangedError


def _digest(data: bytes) -> str:
    return sha256(data).hexdigest()


@dataclass(frozen=True)
class FileMutation:
    """A proposed replacement with the bytes observed while planning."""

    relative_path: str
    before_bytes: bytes
    after_text: str

    @classmethod
    def capture(cls, repo: Path, relative_path: str, after_text: str) -> "FileMutation":
        path = repo / relative_path
        return cls(relative_path, path.read_bytes() if path.exists() else b"", after_text)


@dataclass(frozen=True)
class PlannedMutation:
    relative_path: str
    before_bytes: bytes
    after_text: str
    before_hash: str
    after_hash: str

    @classmethod
    def from_file_mutation(cls, mutation: FileMutation) -> "PlannedMutation":
        after_bytes = mutation.after_text.encode("utf-8")
        return cls(
            mutation.relative_path.replace("\\", "/"),
            mutation.before_bytes,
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
        planned = tuple(PlannedMutation.from_file_mutation(item) for item in mutations)
        if len({item.relative_path for item in planned}) != len(planned):
            raise ValueError("duplicate mutation paths")
        canonical = {
            "metadata": metadata,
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
        return cls(repo, planned, dict(metadata), plan_id)


def apply_plan(plan: MutationPlan) -> None:
    """Apply only when every target is unchanged from plan creation."""
    for mutation in plan.mutations:
        target = plan.repo / mutation.relative_path
        current = target.read_bytes() if target.exists() else b""
        if _digest(current) != mutation.before_hash:
            raise PlanChangedError(f"{mutation.relative_path} changed after planning")
    for mutation in plan.mutations:
        atomic_write_text(plan.repo / mutation.relative_path, mutation.after_text)
