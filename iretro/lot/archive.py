"""Copie du replay dans les archives (l'original n'est jamais touché)."""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from .. import batch_state
from ..formats import REPLAY_ARCHIVE


def archiver(source: Path, archives: Path, course: Path) -> dict:
    """Copie le replay dans les archives (jamais de déplacement ni d'écrasement)
    et écrit replay.json dans le dossier de la course."""
    archives.mkdir(parents=True, exist_ok=True)
    course.mkdir(parents=True, exist_ok=True)
    sha = batch_state.fingerprint(source)
    cible = archives / source.name
    if cible.exists() and batch_state.fingerprint(cible) != sha:
        # même nom, contenu différent : on garde les deux
        cible = archives / batch_state.dated_name(source.name, source.stat().st_mtime)
    if not cible.exists():
        tmp = cible.with_suffix(".rpy.part")
        shutil.copy2(source, tmp)
        if batch_state.fingerprint(tmp) != sha:
            tmp.unlink()
            raise OSError(f"copie de {source.name} corrompue")
        tmp.replace(cible)
    info = {"replay": source.name,
            "replay_archive": cible.relative_to(archives.parent).as_posix(),
            "origine": str(source), "taille": source.stat().st_size, "sha256": sha,
            "archive_le": datetime.now().isoformat(timespec="seconds")}
    ancien = REPLAY_ARCHIVE.read(course)
    if not ancien or ancien.get("sha256") != sha or ancien.get("replay_archive") != info["replay_archive"]:
        REPLAY_ARCHIVE.write(course, info)
    return info
