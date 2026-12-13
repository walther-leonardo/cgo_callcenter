"""Cooperative process/thread lock for one V2 instance, Windows and Linux.

All V2 database access uses this lock. It protects a backup set across files;
SQLite alone cannot provide cross-file snapshot consistency in WAL mode.
"""
import os
from pathlib import Path
import threading
import time
from contextlib import contextmanager

_registry_guard = threading.Lock()
_locks = {}
_held = threading.local()


@contextmanager
def instance_lock(root: Path, timeout: float = 10):
    key = str(root.resolve()).casefold() if os.name == "nt" else str(root.resolve())
    with _registry_guard:
        lock = _locks.setdefault(key, threading.RLock())
    if not lock.acquire(timeout=timeout):
        raise TimeoutError("V2 instance is busy")
    handle = None
    owns_os_lock = False
    held = getattr(_held, "keys", None)
    if held is None:
        _held.keys = held = set()
    try:
        if key not in held:
            root.mkdir(parents=True, exist_ok=True)
            handle = (root / ".instance.lock").open("a+b")
            if handle.seek(0, 2) == 0:
                handle.write(b"0")
                handle.flush()
            deadline = time.monotonic() + timeout
            while True:
                try:
                    handle.seek(0)
                    if os.name == "nt":
                        import msvcrt
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("V2 instance is busy") from None
                    time.sleep(0.05)
            held.add(key)
            owns_os_lock = True
        yield
    finally:
        if owns_os_lock:
            held.remove(key)
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        if handle is not None:
            handle.close()
        lock.release()
