from pathlib import Path

import pytest

from p2s_coord.errors import ConfigError
from p2s_coord.paths import normalize_repo_path, paths_overlap


def test_normalize_repo_path_normalizes_windows_separators_cross_platform(
    tmp_path: Path,
) -> None:
    assert (
        normalize_repo_path(tmp_path, r"Lib\Pages\A.dart", case_insensitive=True)
        == "lib/pages/a.dart"
    )


def test_normalize_repo_path_rejects_path_outside_repository(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="outside repository"):
        normalize_repo_path(tmp_path, "../secret.txt", case_insensitive=False)


@pytest.mark.parametrize("raw", [r"\outside", "D:outside", "D:\\outside"])
def test_normalize_repo_path_rejects_windows_rooted_or_drive_paths(
    tmp_path: Path, raw: str
) -> None:
    with pytest.raises(ConfigError, match="outside repository"):
        normalize_repo_path(tmp_path, raw, case_insensitive=False)


def test_paths_overlap_accepts_exact_paths_and_directory_ancestors() -> None:
    assert paths_overlap("lib/pages", "lib/pages")
    assert paths_overlap("lib/pages", "lib/pages/a.dart")
    assert paths_overlap("lib/pages/a.dart", "lib/pages")


def test_paths_overlap_rejects_partial_component_matches() -> None:
    assert not paths_overlap("lib/page", "lib/pages/a.dart")


def test_paths_overlap_treats_normalized_root_as_an_ancestor() -> None:
    assert paths_overlap(".", "src/file.py")
    assert paths_overlap("", "src/file.py")


def test_paths_overlap_rejects_distinct_nonroot_siblings() -> None:
    assert not paths_overlap("src/first.py", "src/second.py")
