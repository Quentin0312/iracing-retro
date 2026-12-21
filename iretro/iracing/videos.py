"""Fichiers vidéo que la capture native d'iRacing dépose dans son dossier (`common.IRACING_VIDEOS`) :
les lister, repérer les nouveaux, attendre qu'iRacing ait fini d'en écrire un, jeter ceux d'une
capture interrompue. Seul endroit de ces règles, partagé par la capture des clips, la course entière
et le calibrage du son. Portable (fichiers seulement) : rien n'y pilote iRacing.

Usage type : `avant = snapshot(dossier)`, lancer puis arrêter la capture, `wait_new_file(dossier, avant)`.
"""
from __future__ import annotations

import time
from pathlib import Path

VIDEO_EXT = (".mp4", ".avi", ".mkv")


def snapshot(folder: Path) -> dict[Path, float]:
    """Les vidéos du dossier et leur date de modification ; vide si le dossier n'existe pas."""
    if not folder.exists():
        return {}
    return {p: p.stat().st_mtime for p in folder.iterdir() if p.suffix.lower() in VIDEO_EXT}


def new_files(folder: Path, before: dict[Path, float]) -> list[Path]:
    """Les vidéos apparues ou modifiées depuis `before` (un `snapshot`), de la plus ancienne à la
    plus récente."""
    return sorted((p for p, m in snapshot(folder).items() if p not in before or m > before[p]),
                  key=lambda p: p.stat().st_mtime)


def wait_new_file(folder: Path, before: dict[Path, float], timeout: float = 60.0) -> Path | None:
    """Attend la nouvelle vidéo et que sa taille ne bouge plus (iRacing a fini de l'écrire).
    La plus récente s'il y en a plusieurs ; None si rien n'est apparu avant le délai."""
    deadline = time.time() + timeout
    cand, last_size, stable_since = None, -1, None
    while time.time() < deadline:
        new = [p for p, m in snapshot(folder).items() if p not in before or m > before[p]]
        if new:
            cand = max(new, key=lambda p: p.stat().st_mtime)
            size = cand.stat().st_size
            if size == last_size and size > 0:
                if stable_since and time.time() - stable_since > 2:
                    return cand
                stable_since = stable_since or time.time()
            else:
                last_size, stable_since = size, None
        time.sleep(0.5)
    return cand


def discard_interrupted_capture(folder: Path, before: dict[Path, float], partials: list[Path],
                                say=print) -> None:
    """Capture arrêtée à la demande (bouton Arrêter de la page Analyses) : la vidéo partielle
    qu'iRacing laisse dans son dossier et le son partiel (`partials`) sont supprimés, rien ne traîne ;
    la reprise refilme ce moment. Ce qui était fini avant (clips déjà rangés) est gardé."""
    wait_new_file(folder, before, timeout=20)          # iRacing finit d'écrire le fichier
    for f in [*new_files(folder, before), *partials]:
        for _ in range(10):
            try:
                f.unlink(missing_ok=True)
                break
            except OSError:                           # encore ouvert par iRacing
                time.sleep(1)
        else:
            say(f"  {f.name} : morceau non supprimé (fichier occupé).")
    say("  Capture interrompue à la demande : vidéo et son partiels supprimés.")
