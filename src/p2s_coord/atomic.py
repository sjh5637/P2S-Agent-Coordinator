import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

from .errors import ConflictError


def atomic_write_text(
    path: Path, text: str, *, validate: Callable[[], None] | None = None
) -> None:
    """Durably write text by replacing the target with a same-directory temporary file."""
    if validate is not None:
        validate()
    path.parent.mkdir(parents=True, exist_ok=True)
    if validate is not None:
        validate()
    file_descriptor, temporary_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(
            file_descriptor, "w", encoding="utf-8", newline="\n"
        ) as temporary_file:
            temporary_file.write(text)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        if validate is not None:
            validate()
        os.replace(temporary_path, path)
        if validate is not None:
            validate()
    finally:
        temporary_path.unlink(missing_ok=True)


def create_text_exclusive(
    path: Path, text: str, *, validate: Callable[[], None] | None = None
) -> None:
    """Durably publish complete text only when the target does not exist."""
    if validate is not None:
        validate()
    path.parent.mkdir(parents=True, exist_ok=True)
    if validate is not None:
        validate()
    descriptor, temporary_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as target:
            target.write(text)
            target.flush()
            os.fsync(target.fileno())
        if validate is not None:
            validate()
        os.link(temporary_path, path)
        if validate is not None:
            validate()
        _fsync_directory(path.parent)
    finally:
        temporary_path.unlink(missing_ok=True)


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Durably replace a target with exact bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(file_descriptor, "wb") as temporary_file:
            temporary_file.write(data)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Atomically write consistently formatted UTF-8 JSON."""
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def create_json_exclusive(path: Path, data: dict[str, Any]) -> None:
    """Durably publish complete JSON without ever exposing a partial target."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as target:
            target.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            target.flush()
            os.fsync(target.fileno())
        os.link(temporary_path, path)
        _fsync_directory(path.parent)
    finally:
        temporary_path.unlink(missing_ok=True)


def _fsync_directory(path: Path) -> None:
    """Best-effort directory sync for platforms that support directory handles."""
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        try:
            os.fsync(descriptor)
        except OSError:
            pass
    finally:
        os.close(descriptor)


@contextmanager
def exclusive_lock(
    path: Path, *, validate: Callable[[], None] | None = None
) -> Iterator[None]:
    """Hold a process-level lock represented by an exclusively created file."""
    if validate is not None:
        validate()
    path.parent.mkdir(parents=True, exist_ok=True)
    if validate is not None:
        validate()
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as error:
        raise ConflictError("state lock is busy") from error
    try:
        os.close(descriptor)
        if validate is not None:
            validate()
        yield
    finally:
        path.unlink(missing_ok=True)
