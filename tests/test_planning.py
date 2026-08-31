from pathlib import Path

import pytest

from p2s_coord.errors import PlanChangedError
from p2s_coord.planning import FileMutation, MutationPlan, apply_plan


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
