"""Süreçler arası dosya kilidi; Linux/macOS'ta ``fcntl.flock``, Windows'ta ``msvcrt.locking`` (K-018/3).

Kilit, aynı süreçteki iki istek arasında da geçerlidir: her edinme ayrı bir dosya tanıtıcısı açar.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

__all__ = ["acquire", "release"]


def acquire(path: Path) -> int:
    """Kilidi alana kadar bekler; dosya tanıtıcısını döndürür."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    if sys.platform == "win32":
        import msvcrt

        # LK_LOCK 10 kez ~1 s dener; bitene kadar tekrar et (uzun bir kayıt sürüyor olabilir)
        while True:
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
                return fd
            except OSError:
                time.sleep(0.05)
    import fcntl

    fcntl.flock(fd, fcntl.LOCK_EX)
    return fd


def release(fd: int) -> None:
    try:
        if sys.platform == "win32":
            import msvcrt

            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)
