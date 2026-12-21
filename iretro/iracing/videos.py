"""Fichiers vidéo que la capture native d'iRacing dépose dans son dossier (`common.IRACING_VIDEOS`) :
les lister, repérer les nouveaux, attendre qu'iRacing ait fini d'en écrire un, jeter ceux d'une
capture interrompue. Seul endroit de ces règles, partagé par la capture des clips, la course entière
et le calibrage du son. Portable (fichiers seulement) : rien n'y pilote iRacing.

Usage type : `avant = snapshot(dossier)`, lancer puis arrêter la capture, `wait_new_file(dossier, avant)`.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

VIDEO_EXT = (".mp4", ".avi", ".mkv")


def snapshot(folder: Path) -> dict[Path, float]:
    """Les vidéos du dossier et leur date de modification ; vide si le dossier n'existe pas."""
    if not folder.exists():
        return {}
    return {p: p.stat().st_mtime for p in folder.iterdir() if p.suffix.lower() in VIDEO_EXT}


def created(p: Path) -> float:
    """Heure de création du fichier (Windows) ; ailleurs, sa dernière modification."""
    st = p.stat()
    return getattr(st, "st_birthtime", st.st_ctime if sys.platform == "win32" else st.st_mtime)


def snapshot_at(folder: Path, since: float, until: float | None = None) -> dict[Path, float]:
    """Le `snapshot` qu'on aurait pris à l'instant `since` (time.time) : toutes les vidéos sauf
    celles créées entre `since` et `until` (sans fin si None). Sert à retrouver après coup celles
    d'une capture tuée en route (lot arrêté net), qui n'a pas pu prendre son `snapshot` ni ranger
    sa vidéo ; une vidéo créée après `until` (filmée plus tard par Quentin) n'en fait pas partie."""
    out = {}
    for p, m in snapshot(folder).items():
        try:
            c = created(p)
        except OSError:
            continue
        if not (since <= c and (until is None or c <= until)):
            out[p] = m
    return out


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
                                say=print, reason: str = "Capture interrompue à la demande") -> None:
    """Capture arrêtée à la demande (bouton Arrêter de la page Analyses), ou tuée en route (étape
    figée, lot arrêté net : `before` vient alors de `snapshot_at`) : la vidéo partielle qu'iRacing
    laisse dans son dossier et le son partiel (`partials`) sont supprimés, rien ne traîne ; la
    reprise refilme ce moment. Ce qui était fini avant (clips déjà rangés) est gardé."""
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
    say(f"  {reason} : vidéo et son partiels supprimés.")
