from pathlib import Path

import pytest

from p2s_coord.errors import PlanChangedError
from p2s_coord.planning import (
    FileMutation,
    MutationPlan,
    RepositoryObservation,
    apply_plan,
)


def test_mutation_plan_id_is_deterministic_across_mutation_order(tmp_path: Path) -> None:
    first = FileMutation.capture(tmp_path, "a.txt", "after a\n")
    second = FileMutation.capture(tmp_path, "b.txt", "after b\n")

    left = MutationPlan.create(tmp_path, (first, second), {"mode": "new"})
    right = MutationPlan.create(tmp_path, (second, first), {"mode": "new"})

    assert left.plan_id == right.plan_id


def test_apply_plan_rejects_changed_target_before_any_write(tmp_path: Path) -> None:
    first_path = tmp_path / "first.txt"
    second_path = tmp_path / "second.txt"
    first_path.write_text("first before\n", encoding="utf-8")
    second_path.write_text("second before\n", encoding="utf-8")
    plan = MutationPlan.create(
        tmp_path,
        (
            FileMutation.capture(tmp_path, "first.txt", "first after\n"),
            FileMutation.capture(tmp_path, "second.txt", "second after\n"),
        ),
        {"mode": "repair"},
    )
    second_path.write_text("changed concurrently\n", encoding="utf-8")

    with pytest.raises(PlanChangedError, match="changed after planning"):
        apply_plan(plan)

    assert first_path.read_text(encoding="utf-8") == "first before\n"
    assert second_path.read_text(encoding="utf-8") == "changed concurrently\n"


@pytest.mark.parametrize("path", ["../outside.txt", "/outside.txt", "C:/outside.txt"])
def test_plan_rejects_paths_outside_the_repository(tmp_path: Path, path: str) -> None:
    with pytest.raises(ValueError, match="repository-relative"):
        FileMutation.capture(tmp_path, path, "nope")


def test_mutation_plan_revalidates_manually_constructed_mutations(tmp_path: Path) -> None:
    unsafe = FileMutation("../outside.txt", "../outside.txt", b"", False, "nope")

    with pytest.raises(ValueError, match="repository-relative"):
        MutationPlan.create(tmp_path, (unsafe,), {})


def test_plan_normalizes_aliases_and_rejects_duplicate_paths(tmp_path: Path) -> None:
    first = FileMutation.capture(tmp_path, "folder/./file.txt", "one")
    second = FileMutation.capture(tmp_path, "folder\\FILE.txt", "two")

    with pytest.raises(ValueError, match="duplicate"):
        MutationPlan.create(tmp_path, (first, second), {})


def test_plan_canonicalizes_a_safe_internal_parent_alias(tmp_path: Path) -> None:
    mutation = FileMutation.capture(tmp_path, "folder/../file.txt", "after")

    assert mutation.relative_path == "file.txt"


def test_apply_plan_distinguishes_missing_file_from_existing_empty_file(tmp_path: Path) -> None:
    target = tmp_path / "target.txt"
    plan = MutationPlan.create(tmp_path, (FileMutation.capture(tmp_path, "target.txt", "after"),), {})
    target.write_text("", encoding="utf-8")

    with pytest.raises(PlanChangedError, match="changed after planning"):
        apply_plan(plan)


def test_apply_plan_rechecks_opaque_repository_observation_before_writes(
    tmp_path: Path,
) -> None:
    state = {"value": b"before"}
    observation = RepositoryObservation.capture(
        tmp_path, "test-state", lambda _repo: state["value"]
    )
    plan = MutationPlan.create(
        tmp_path,
        (FileMutation.capture(tmp_path, "target.txt", "after"),),
        {},
        repository_observations=(observation,),
    )
    state["value"] = b"after"

    with pytest.raises(PlanChangedError, match="repository state"):
        apply_plan(plan)

    assert not (tmp_path / "target.txt").exists()


def test_plan_metadata_is_deeply_isolated_before_hashing(tmp_path: Path) -> None:
    metadata = {"nested": {"items": ["original"]}}
    plan = MutationPlan.create(tmp_path, (), metadata)
    metadata["nested"]["items"].append("changed")

    assert plan.metadata["nested"]["items"] == ("original",)
    assert plan.plan_id == MutationPlan.create(tmp_path, (), {"nested": {"items": ["original"]}}).plan_id


def test_apply_plan_rolls_back_all_prior_writes_when_a_later_write_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    first.write_bytes(b"first before\r\n")
    plan = MutationPlan.create(
        tmp_path,
        (FileMutation.capture(tmp_path, "first.txt", "first after\n"), FileMutation.capture(tmp_path, "second.txt", "second after\n")),
        {},
    )
    from p2s_coord import planning

    original = planning.atomic_write_text
    calls = 0

    def fail_second(path: Path, text: str) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("second write failed")
        original(path, text)

    monkeypatch.setattr(planning, "atomic_write_text", fail_second)
    with pytest.raises(OSError, match="second write failed"):
        apply_plan(plan)

    assert first.read_bytes() == b"first before\r\n"
    assert not second.exists()
