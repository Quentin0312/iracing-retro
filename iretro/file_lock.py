"""Verrou entre programmes : un seul à la fois, même si l'autre meurt sans prévenir.

C'est le système qui tient le verrou, sur un fichier du dossier temporaire (celui des données peut être déplacé
pendant qu'il est tenu) : il se lève tout seul quand le programme s'arrête, quelle qu'en soit la raison.
"""
from __future__ import annotations

import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

RETRY_S = 0.1


def _try(f: IO[bytes]) -> bool:
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


@contextmanager
def file_lock(name: str, wait_s: float = 0) -> Iterator[bool]:
    """Vrai si le verrou `name` est à nous, le temps du bloc ; faux si un autre l'a toujours après `wait_s`."""
    with (Path(tempfile.gettempdir()) / name).open("a+b") as f:
        end = time.monotonic() + wait_s
        while not (mine := _try(f)) and time.monotonic() < end:
            time.sleep(RETRY_S)
        try:
            yield mine
        finally:
            if mine and sys.platform == "win32":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
