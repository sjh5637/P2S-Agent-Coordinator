import json
import os
import secrets
import stat
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

from .errors import ConflictError

_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def _temp_name(path: Path) -> str:
    return f".{path.name}.{secrets.token_hex(8)}.tmp"


def _open_parent_fd(parent: Path) -> int:
    flags = (
        os.O_RDONLY
        | getattr(os, "O_DIRECTORY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    descriptor = os.open(parent, flags)
    opened = os.fstat(descriptor)
    if not stat.S_ISDIR(opened.st_mode) or bool(
        getattr(opened, "st_file_attributes", 0) & _REPARSE_POINT
    ):
        os.close(descriptor)
        raise OSError("atomic parent must be a non-linked directory")
    return descriptor


def _create_temp_at(parent_fd: int, path: Path) -> tuple[int, str]:
    if os.open not in os.supports_dir_fd:
        raise OSError("platform lacks handle-bound file creation")
    for _ in range(128):
        name = _temp_name(path)
        try:
            descriptor = os.open(
                name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
                dir_fd=parent_fd,
            )
            return descriptor, name
        except FileExistsError:
            continue
    raise FileExistsError("unable to allocate atomic temporary file")


def _unlink_at(parent_fd: int, name: str) -> None:
    try:
        os.unlink(name, dir_fd=parent_fd)
    except FileNotFoundError:
        pass


def _publish_posix(
    path: Path,
    data: bytes,
    *,
    exclusive: bool,
    validate: Callable[[], None] | None,
    pre_publish_validate: Callable[[], None] | None,
) -> None:
    parent_fd = _open_parent_fd(path.parent)
    temporary_name = ""
    try:
        descriptor, temporary_name = _create_temp_at(parent_fd, path)
        with os.fdopen(descriptor, "wb") as temporary:
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
        if validate is not None:
            validate()
        if pre_publish_validate is not None:
            pre_publish_validate()
        if exclusive:
            os.link(
                temporary_name,
                path.name,
                src_dir_fd=parent_fd,
                dst_dir_fd=parent_fd,
                follow_symlinks=False,
            )
        else:
            os.replace(
                temporary_name,
                path.name,
                src_dir_fd=parent_fd,
                dst_dir_fd=parent_fd,
            )
            temporary_name = ""
        os.fsync(parent_fd)
        if validate is not None:
            validate()
    finally:
        if temporary_name:
            _unlink_at(parent_fd, temporary_name)
        os.close(parent_fd)


if os.name == "nt":
    import ctypes
    import msvcrt
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _INVALID_HANDLE = ctypes.c_void_p(-1).value
    _SHARE_ALL = 0x1 | 0x2 | 0x4
    _OPEN_EXISTING = 3
    _OPEN_ALWAYS = 4
    _CREATE_NEW = 1
    _GENERIC_READ = 0x80000000
    _GENERIC_WRITE = 0x40000000
    _DELETE = 0x00010000
    _FILE_READ_ATTRIBUTES = 0x80
    _NORMAL = 0x80
    _BACKUP_SEMANTICS = 0x02000000
    _OPEN_REPARSE_POINT = 0x00200000
    _FILE_RENAME_INFO = 3
    _FILE_DISPOSITION_INFO = 4
    _FILE_LINK_INFO = 11

    class _BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("attributes", wintypes.DWORD),
            ("creation_low", wintypes.DWORD),
            ("creation_high", wintypes.DWORD),
            ("access_low", wintypes.DWORD),
            ("access_high", wintypes.DWORD),
            ("write_low", wintypes.DWORD),
            ("write_high", wintypes.DWORD),
            ("volume_serial", wintypes.DWORD),
            ("size_high", wintypes.DWORD),
            ("size_low", wintypes.DWORD),
            ("links", wintypes.DWORD),
            ("file_index_high", wintypes.DWORD),
            ("file_index_low", wintypes.DWORD),
        ]

    class _FILE_NAME_INFO(ctypes.Structure):
        _fields_ = [
            ("replace", wintypes.BOOLEAN),
            ("root", wintypes.HANDLE),
            ("length", wintypes.DWORD),
            ("name", wintypes.WCHAR * 1),
        ]

    class _FILE_DISPOSITION(ctypes.Structure):
        _fields_ = [("delete", wintypes.BOOLEAN)]

    _kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    _kernel32.CreateFileW.restype = wintypes.HANDLE
    _kernel32.GetFileInformationByHandle.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_BY_HANDLE_FILE_INFORMATION),
    ]
    _kernel32.GetFileInformationByHandle.restype = wintypes.BOOL
    _kernel32.SetFileInformationByHandle.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.LPVOID,
        wintypes.DWORD,
    ]
    _kernel32.SetFileInformationByHandle.restype = wintypes.BOOL
    _kernel32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
    _kernel32.FlushFileBuffers.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    class _IO_STATUS_BLOCK(ctypes.Structure):
        _fields_ = [("status", ctypes.c_ssize_t), ("information", ctypes.c_size_t)]

    _ntdll = ctypes.WinDLL("ntdll")
    _ntdll.NtSetInformationFile.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_IO_STATUS_BLOCK),
        wintypes.LPVOID,
        wintypes.ULONG,
        ctypes.c_int,
    ]
    _ntdll.NtSetInformationFile.restype = ctypes.c_long
    _ntdll.RtlNtStatusToDosError.argtypes = [ctypes.c_long]
    _ntdll.RtlNtStatusToDosError.restype = wintypes.ULONG

    def _win_error(message: str) -> OSError:
        return OSError(ctypes.get_last_error(), message)

    def _win_info(handle: int) -> _BY_HANDLE_FILE_INFORMATION:
        info = _BY_HANDLE_FILE_INFORMATION()
        if not _kernel32.GetFileInformationByHandle(handle, ctypes.byref(info)):
            raise _win_error("unable to inspect bound file handle")
        return info

    def _win_identity(handle: int) -> tuple[int, int, int]:
        info = _win_info(handle)
        return info.volume_serial, info.file_index_high, info.file_index_low

    def _win_open_parent(parent: Path) -> int:
        handle = _kernel32.CreateFileW(
            str(parent),
            _GENERIC_WRITE | _FILE_READ_ATTRIBUTES,
            _SHARE_ALL,
            None,
            _OPEN_EXISTING,
            _BACKUP_SEMANTICS | _OPEN_REPARSE_POINT,
            None,
        )
        if handle == _INVALID_HANDLE:
            raise _win_error("unable to bind atomic parent directory")
        info = _win_info(handle)
        if not info.attributes & 0x10 or info.attributes & _REPARSE_POINT:
            _kernel32.CloseHandle(handle)
            raise OSError("atomic parent must be a non-linked directory")
        return handle

    def _win_create(path: Path) -> int:
        handle = _kernel32.CreateFileW(
            str(path),
            _GENERIC_READ | _GENERIC_WRITE | _DELETE,
            _SHARE_ALL,
            None,
            _CREATE_NEW,
            _NORMAL | _OPEN_REPARSE_POINT,
            None,
        )
        if handle == _INVALID_HANDLE:
            code = ctypes.get_last_error()
            if code in {80, 183}:
                raise FileExistsError(code, "target already exists", str(path))
            raise OSError(code, "unable to create bound file", str(path))
        if _win_info(handle).attributes & _REPARSE_POINT:
            _kernel32.CloseHandle(handle)
            raise OSError("created file unexpectedly became a reparse point")
        return handle

    def _win_open_lock(path: Path) -> int:
        handle = _kernel32.CreateFileW(
            str(path),
            _GENERIC_READ | _GENERIC_WRITE,
            0x1 | 0x2,
            None,
            _OPEN_ALWAYS,
            _NORMAL | _OPEN_REPARSE_POINT,
            None,
        )
        if handle == _INVALID_HANDLE:
            raise _win_error("unable to open recoverable lock")
        if _win_info(handle).attributes & _REPARSE_POINT:
            _kernel32.CloseHandle(handle)
            raise OSError("recoverable lock must not be a reparse point")
        return handle

    def _win_open_delete(path: Path) -> int:
        handle = _kernel32.CreateFileW(
            str(path),
            _GENERIC_READ | _FILE_READ_ATTRIBUTES | _DELETE,
            _SHARE_ALL,
            None,
            _OPEN_EXISTING,
            _NORMAL | _OPEN_REPARSE_POINT,
            None,
        )
        if handle == _INVALID_HANDLE:
            raise _win_error("unable to open file for bound deletion")
        info = _win_info(handle)
        if info.attributes & (_REPARSE_POINT | 0x10):
            _kernel32.CloseHandle(handle)
            raise OSError("bound deletion target must be a regular non-linked file")
        return handle

    def _win_set_name(
        handle: int,
        info_class: int,
        parent_handle: int,
        name: str,
        replace: bool,
    ) -> None:
        encoded = name.encode("utf-16-le")
        offset = _FILE_NAME_INFO.name.offset
        buffer = ctypes.create_string_buffer(offset + len(encoded))
        info = ctypes.cast(buffer, ctypes.POINTER(_FILE_NAME_INFO)).contents
        info.replace = replace
        info.root = parent_handle
        info.length = len(encoded)
        ctypes.memmove(ctypes.addressof(buffer) + offset, encoded, len(encoded))
        io_status = _IO_STATUS_BLOCK()
        native_class = 11 if info_class == _FILE_LINK_INFO else 10
        status = _ntdll.NtSetInformationFile(
            handle,
            ctypes.byref(io_status),
            buffer,
            len(buffer),
            native_class,
        )
        if status < 0:
            code = _ntdll.RtlNtStatusToDosError(status)
            if not replace and code in {80, 183}:
                raise FileExistsError(code, "target already exists", name)
            raise OSError(code, "handle-bound publication failed", name)

    def _win_delete_handle(handle: int) -> None:
        disposition = _FILE_DISPOSITION(True)
        if not _kernel32.SetFileInformationByHandle(
            handle,
            _FILE_DISPOSITION_INFO,
            ctypes.byref(disposition),
            ctypes.sizeof(disposition),
        ):
            raise _win_error("handle-bound cleanup failed")

    def _publish_windows(
        path: Path,
        data: bytes,
        *,
        exclusive: bool,
        validate: Callable[[], None] | None,
        pre_publish_validate: Callable[[], None] | None,
    ) -> None:
        parent_handle = _win_open_parent(path.parent)
        file_handle = _INVALID_HANDLE
        descriptor = -1
        temporary_live = False
        try:
            expected_parent = _win_identity(parent_handle)
            for _ in range(128):
                temporary_name = _temp_name(path)
                try:
                    file_handle = _win_create(path.parent / temporary_name)
                    temporary_live = True
                    break
                except FileExistsError:
                    continue
            else:
                raise FileExistsError("unable to allocate atomic temporary file")
            current_parent = _win_open_parent(path.parent)
            try:
                if _win_identity(current_parent) != expected_parent:
                    raise OSError("atomic parent identity changed during temporary creation")
            finally:
                _kernel32.CloseHandle(current_parent)
            descriptor = msvcrt.open_osfhandle(file_handle, os.O_BINARY | os.O_WRONLY)
            file_handle = _INVALID_HANDLE
            with os.fdopen(descriptor, "wb", closefd=False) as temporary:
                temporary.write(data)
                temporary.flush()
                os.fsync(descriptor)
            native_handle = msvcrt.get_osfhandle(descriptor)
            if validate is not None:
                validate()
            if pre_publish_validate is not None:
                pre_publish_validate()
            _win_set_name(
                native_handle,
                _FILE_LINK_INFO if exclusive else _FILE_RENAME_INFO,
                parent_handle,
                path.name,
                not exclusive,
            )
            if exclusive:
                _win_delete_handle(native_handle)
            temporary_live = False
            if not _kernel32.FlushFileBuffers(parent_handle):
                raise _win_error("unable to durably publish directory metadata")
            if validate is not None:
                validate()
        finally:
            if descriptor >= 0:
                if temporary_live:
                    _win_delete_handle(msvcrt.get_osfhandle(descriptor))
                os.close(descriptor)
            elif file_handle != _INVALID_HANDLE:
                try:
                    _win_delete_handle(file_handle)
                finally:
                    _kernel32.CloseHandle(file_handle)
            _kernel32.CloseHandle(parent_handle)

def _publish_bound(
    path: Path,
    data: bytes,
    *,
    exclusive: bool,
    validate: Callable[[], None] | None,
    pre_publish_validate: Callable[[], None] | None = None,
) -> None:
    if os.name == "nt":
        _publish_windows(
            path,
            data,
            exclusive=exclusive,
            validate=validate,
            pre_publish_validate=pre_publish_validate,
        )
    else:
        _publish_posix(
            path,
            data,
            exclusive=exclusive,
            validate=validate,
            pre_publish_validate=pre_publish_validate,
        )


def _bound_path(path: Path, validate: Callable[[], None] | None) -> Path:
    if validate is not None:
        return path
    return path.parent.resolve(strict=True) / path.name


def atomic_write_text(
    path: Path,
    text: str,
    *,
    validate: Callable[[], None] | None = None,
    pre_publish_validate: Callable[[], None] | None = None,
) -> None:
    """Durably write text by replacing the target with a same-directory temporary file."""
    if validate is not None:
        validate()
    path.parent.mkdir(parents=True, exist_ok=True)
    if validate is not None:
        validate()
    _publish_bound(
        _bound_path(path, validate),
        text.encode("utf-8"),
        exclusive=False,
        validate=validate,
        pre_publish_validate=pre_publish_validate,
    )


def create_text_exclusive(
    path: Path, text: str, *, validate: Callable[[], None] | None = None
) -> None:
    """Durably publish complete text only when the target does not exist."""
    if validate is not None:
        validate()
    path.parent.mkdir(parents=True, exist_ok=True)
    if validate is not None:
        validate()
    _publish_bound(
        _bound_path(path, validate),
        text.encode("utf-8"),
        exclusive=True,
        validate=validate,
    )


def atomic_write_bytes(
    path: Path,
    data: bytes,
    *,
    validate: Callable[[], None] | None = None,
    pre_publish_validate: Callable[[], None] | None = None,
) -> None:
    """Durably replace a target with exact bytes."""
    if validate is not None:
        validate()
    path.parent.mkdir(parents=True, exist_ok=True)
    if validate is not None:
        validate()
    _publish_bound(
        _bound_path(path, validate),
        data,
        exclusive=False,
        validate=validate,
        pre_publish_validate=pre_publish_validate,
    )


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Atomically write consistently formatted UTF-8 JSON."""
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def create_json_exclusive(path: Path, data: dict[str, Any]) -> None:
    """Durably publish complete JSON without ever exposing a partial target."""
    create_text_exclusive(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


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
    path = _bound_path(path, validate)
    if os.name == "nt":
        parent_handle = _win_open_parent(path.parent)
        handle = _INVALID_HANDLE
        try:
            expected_parent = _win_identity(parent_handle)
            try:
                handle = _win_create(path)
            except FileExistsError as error:
                raise ConflictError("state lock is busy") from error
            current_parent = _win_open_parent(path.parent)
            try:
                if _win_identity(current_parent) != expected_parent:
                    raise OSError("lock parent identity changed during creation")
            finally:
                _kernel32.CloseHandle(current_parent)
            if validate is not None:
                validate()
            yield
        finally:
            if handle != _INVALID_HANDLE:
                try:
                    _win_delete_handle(handle)
                finally:
                    _kernel32.CloseHandle(handle)
            _kernel32.CloseHandle(parent_handle)
        return
    parent_fd = _open_parent_fd(path.parent)
    descriptor = -1
    try:
        try:
            descriptor = os.open(
                path.name,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
                dir_fd=parent_fd,
            )
        except FileExistsError as error:
            raise ConflictError("state lock is busy") from error
        if validate is not None:
            validate()
        yield
    finally:
        if descriptor >= 0:
            os.close(descriptor)
            _unlink_at(parent_fd, path.name)
        os.close(parent_fd)


@contextmanager
def recoverable_lock(
    path: Path, *, validate: Callable[[], None] | None = None
) -> Iterator[None]:
    """Hold an OS-backed lock whose harmless file may survive process death."""
    if validate is not None:
        validate()
    path.parent.mkdir(parents=True, exist_ok=True)
    if validate is not None:
        validate()
    path = _bound_path(path, validate)
    if os.name == "nt":
        handle = _win_open_lock(path)
        descriptor = -1
        locked = False
        try:
            descriptor = msvcrt.open_osfhandle(handle, os.O_BINARY | os.O_RDWR)
            handle = _INVALID_HANDLE
            lock_stat = os.fstat(descriptor)
            if not stat.S_ISREG(lock_stat.st_mode) or lock_stat.st_nlink != 1:
                raise OSError("recoverable lock must be a single-link regular file")
            os.lseek(descriptor, 0, os.SEEK_SET)
            try:
                msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
            except OSError as error:
                raise ConflictError("state lock is busy") from error
            locked = True
            if validate is not None:
                validate()
            yield
        finally:
            if descriptor >= 0:
                if locked:
                    os.lseek(descriptor, 0, os.SEEK_SET)
                    msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
                os.close(descriptor)
            elif handle != _INVALID_HANDLE:
                _kernel32.CloseHandle(handle)
        return
    import fcntl
    parent_fd = _open_parent_fd(path.parent)
    descriptor = -1
    try:
        descriptor = os.open(
            path.name,
            os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0),
            0o600,
            dir_fd=parent_fd,
        )
        lock_stat = os.fstat(descriptor)
        if not stat.S_ISREG(lock_stat.st_mode) or lock_stat.st_nlink != 1:
            raise OSError("recoverable lock must be a single-link regular file")
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ConflictError("state lock is busy") from error
        bound = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        if not _same_file_stat(lock_stat, bound) or bound.st_nlink != 1:
            raise OSError("recoverable lock path identity changed")
        if validate is not None:
            validate()
        yield
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        os.close(parent_fd)


def _same_file_stat(left: os.stat_result, right: os.stat_result) -> bool:
    return (
        left.st_dev,
        left.st_ino,
        stat.S_IFMT(left.st_mode),
        left.st_size,
        left.st_mtime_ns,
    ) == (
        right.st_dev,
        right.st_ino,
        stat.S_IFMT(right.st_mode),
        right.st_size,
        right.st_mtime_ns,
    )


def unlink_if_unchanged(
    path: Path,
    expected: os.stat_result,
    *,
    validate: Callable[[], None] | None = None,
) -> None:
    """Delete the expected regular file using a bound parent/file handle."""
    if validate is not None:
        validate()
    path = _bound_path(path, validate)
    if os.name == "nt":
        parent_handle = _win_open_parent(path.parent)
        file_handle = _INVALID_HANDLE
        descriptor = -1
        try:
            expected_parent = _win_identity(parent_handle)
            file_handle = _win_open_delete(path)
            descriptor = msvcrt.open_osfhandle(file_handle, os.O_BINARY | os.O_RDONLY)
            file_handle = _INVALID_HANDLE
            opened = os.fstat(descriptor)
            if not stat.S_ISREG(opened.st_mode) or not _same_file_stat(opened, expected):
                raise OSError("deletion target identity changed")
            if validate is not None:
                validate()
            current_parent = _win_open_parent(path.parent)
            try:
                if _win_identity(current_parent) != expected_parent:
                    raise OSError("deletion parent identity changed")
            finally:
                _kernel32.CloseHandle(current_parent)
            _win_delete_handle(msvcrt.get_osfhandle(descriptor))
            if not _kernel32.FlushFileBuffers(parent_handle):
                raise _win_error("unable to durably delete file")
        finally:
            if descriptor >= 0:
                os.close(descriptor)
            elif file_handle != _INVALID_HANDLE:
                _kernel32.CloseHandle(file_handle)
            _kernel32.CloseHandle(parent_handle)
        return
    parent_fd = _open_parent_fd(path.parent)
    descriptor = -1
    try:
        descriptor = os.open(
            path.name,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0),
            dir_fd=parent_fd,
        )
        opened = os.fstat(descriptor)
        current = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        if (
            not stat.S_ISREG(opened.st_mode)
            or not _same_file_stat(opened, expected)
            or not _same_file_stat(current, expected)
        ):
            raise OSError("deletion target identity changed")
        if validate is not None:
            validate()
        quarantine = f".{path.name}.{secrets.token_hex(16)}.delete"
        os.rename(
            path.name,
            quarantine,
            src_dir_fd=parent_fd,
            dst_dir_fd=parent_fd,
        )
        quarantined = os.stat(
            quarantine, dir_fd=parent_fd, follow_symlinks=False
        )
        if not _same_file_stat(quarantined, opened):
            try:
                os.link(
                    quarantine,
                    path.name,
                    src_dir_fd=parent_fd,
                    dst_dir_fd=parent_fd,
                    follow_symlinks=False,
                )
                os.unlink(quarantine, dir_fd=parent_fd)
            except FileExistsError:
                pass
            raise OSError("deletion target identity changed during quarantine")
        os.unlink(quarantine, dir_fd=parent_fd)
        os.fsync(parent_fd)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        os.close(parent_fd)
