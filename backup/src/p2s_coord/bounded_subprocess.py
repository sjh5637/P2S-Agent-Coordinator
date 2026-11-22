"""Deadlock-safe subprocess capture with strict per-stream byte limits."""

from __future__ import annotations

from dataclasses import dataclass
import subprocess
from threading import Event, Lock, Thread
from typing import Sequence


_CHUNK_BYTES = 64 * 1024


class OutputTooLarge(Exception):
    """A subprocess exceeded an explicit capture budget."""


@dataclass
class _Capture:
    chunks: list[bytes]
    total: int = 0


def run_bounded(
    args: Sequence[str], *, stdout_limit: int, stderr_limit: int = 64 * 1024
) -> subprocess.CompletedProcess[bytes]:
    """Run a command while concurrently draining and strictly bounding both pipes."""
    process = subprocess.Popen(
        list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    if process.stdout is None or process.stderr is None:
        process.kill()
        raise OSError("subprocess pipes unavailable")
    exceeded = Event()
    failures: list[BaseException] = []
    failure_lock = Lock()
    stdout_capture = _Capture([])
    stderr_capture = _Capture([])

    def drain(stream: object, capture: _Capture, limit: int) -> None:
        try:
            while True:
                chunk = stream.read(_CHUNK_BYTES)  # type: ignore[attr-defined]
                if not chunk:
                    return
                if not isinstance(chunk, bytes):
                    raise TypeError("subprocess pipe returned non-bytes")
                if capture.total + len(chunk) > limit:
                    exceeded.set()
                    try:
                        process.terminate()
                    except OSError:
                        pass
                    continue
                capture.chunks.append(chunk)
                capture.total += len(chunk)
        except BaseException as error:
            with failure_lock:
                failures.append(error)
            exceeded.set()
            try:
                process.terminate()
            except OSError:
                pass

    threads = [
        Thread(
            target=drain,
            args=(process.stdout, stdout_capture, stdout_limit),
            daemon=True,
        ),
        Thread(
            target=drain,
            args=(process.stderr, stderr_capture, stderr_limit),
            daemon=True,
        ),
    ]
    for thread in threads:
        thread.start()
    while True:
        try:
            returncode = process.wait(timeout=0.1)
            break
        except subprocess.TimeoutExpired:
            if exceeded.is_set():
                try:
                    process.terminate()
                    returncode = process.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    process.kill()
                    returncode = process.wait()
                break
    for thread in threads:
        thread.join(timeout=1.0)
    process.stdout.close()
    process.stderr.close()
    if any(thread.is_alive() for thread in threads):
        for thread in threads:
            thread.join(timeout=1.0)
    if failures:
        raise OSError("unable to capture subprocess output") from failures[0]
    stdout = b"".join(stdout_capture.chunks)
    stderr = b"".join(stderr_capture.chunks)
    if exceeded.is_set():
        raise OutputTooLarge("subprocess output is too large")
    completed = subprocess.CompletedProcess(list(args), returncode, stdout, stderr)
    if returncode != 0:
        raise subprocess.CalledProcessError(returncode, list(args), stdout, stderr)
    return completed
