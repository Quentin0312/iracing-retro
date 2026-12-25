"""Un seul envoi vers la page web à la fois, et l'arrêter quand ses fichiers doivent être libres.

L'envoi tourne dans son propre programme, avec le Python et le ffmpeg de l'appli, et lit les vidéos : avant de
déplacer ou d'effacer les données, ou d'installer une mise à jour, il doit s'arrêter (`stop_running`).
"""
from __future__ import annotations

import tempfile
import time
from pathlib import Path

from ..file_lock import file_lock

LOCK_FILE = "iretro-distance.lock"
STOP_FILE = "iretro-distance.stop"
STOP_WAIT_S = 20                 # un envoi prévenu s'arrête en une seconde ou deux, dix au plus (sync.main)
STOP_VALID_S = 60                # une demande plus vieille vient d'un programme mort avant de la retirer


def only_one():
    """Le tour d'envoyer : faux si un envoi est déjà en cours."""
    return file_lock(LOCK_FILE)


def _stop_file() -> Path:
    return Path(tempfile.gettempdir()) / STOP_FILE


def stop_asked() -> bool:
    try:
        return time.time() - _stop_file().stat().st_mtime < STOP_VALID_S
    except OSError:
        return False


def stop_running() -> bool:
    """Arrête l'envoi en cours, s'il y en a un, et attend qu'il soit sorti. Faux s'il tourne toujours. Ce qui est
    déjà en ligne y reste, la suite partira au prochain envoi."""
    with only_one() as idle:
        if idle:
            return True
    _stop_file().write_bytes(b"")
    try:
        with file_lock(LOCK_FILE, STOP_WAIT_S) as stopped:
            return stopped
    finally:
        _stop_file().unlink(missing_ok=True)
