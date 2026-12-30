"""Les vidéos de iRacingRetro/ et les photos de circuits que l'appli a le droit de servir, chez soi (`server`) comme à
distance (`remote_pc.agent`) : une seule règle, pour qu'aucun autre fichier du PC ne puisse sortir."""
from __future__ import annotations

from pathlib import Path, PureWindowsPath

MEDIA_TYPES = {".mp4": "video/mp4", ".webm": "video/webm", ".mkv": "video/x-matroska", ".mov": "video/quicktime"}
IMAGE_TYPES = {".webp": "image/webp", ".jpg": "image/jpeg", ".png": "image/png"}     # seulement sous circuits/


def _stays_inside(rel: str) -> bool:
    """Ce chemin, tel qu'il est écrit, reste sous son dossier. Lu comme Windows le lirait, la lecture la plus large :
    disque, partage réseau (« //machine/partage »), « .. », deux-points."""
    written = PureWindowsPath(rel)
    return not written.anchor and ".." not in written.parts and ":" not in rel


def inside(base: Path, rel: str) -> Path | None:
    """Le fichier `rel` de `base`, None s'il n'existe pas ou s'il en sort (« .. », lien, chemin absolu). Un chemin qui
    sort est refusé sans être cherché : chercher un partage réseau suffirait à faire appeler cette machine par Windows."""
    if not _stays_inside(rel):
        return None
    try:
        target = (base / rel).resolve()
        target.relative_to(base.resolve())
    except (ValueError, OSError):
        return None
    return target if target.is_file() else None


def media_file(root: Path, rel: str) -> tuple[Path, str] | None:
    """La vidéo `rel`, ou la photo d'un circuit, et son type ; None si ce n'en est pas une de `root`."""
    target = inside(root, rel)
    types = {**MEDIA_TYPES, **IMAGE_TYPES} if PureWindowsPath(rel).parts[:1] == ("circuits",) else MEDIA_TYPES
    kind = types.get(target.suffix.lower()) if target else None
    return (target, kind) if target and kind else None
