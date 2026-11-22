from pathlib import Path, PureWindowsPath

from .errors import ConfigError


def normalize_repo_path(root: Path, raw: str, case_insensitive: bool) -> str:
    """Return a normalized repository-relative path, rejecting escapes."""
    windows_path = PureWindowsPath(raw)
    raw_path = Path(raw.replace("\\", "/"))
    if raw_path.is_absolute() or windows_path.drive or windows_path.root:
        raise ConfigError(f"path outside repository: {raw}")

    resolved_root = root.resolve(strict=False)
    resolved_path = (resolved_root / raw_path).resolve(strict=False)
    try:
        relative_path = resolved_path.relative_to(resolved_root)
    except ValueError as error:
        raise ConfigError(f"path outside repository: {raw}") from error

    normalized = relative_path.as_posix()
    return normalized.casefold() if case_insensitive else normalized


def paths_overlap(left: str, right: str) -> bool:
    """Return whether paths are equal or one is a directory ancestor of the other."""
    left_parts = tuple(
        part for part in left.strip("/").split("/") if part not in ("", ".")
    )
    right_parts = tuple(
        part for part in right.strip("/").split("/") if part not in ("", ".")
    )
    shared_length = min(len(left_parts), len(right_parts))
    return left_parts[:shared_length] == right_parts[:shared_length]
