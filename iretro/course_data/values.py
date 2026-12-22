"""Arrondis et chemins tels qu'ils s'écrivent dans course.json."""
from __future__ import annotations

from pathlib import Path

from ..common import DATA_DIR


def rounded(x, nd=3):
    return None if x is None else round(float(x), nd)


def root_of(folder: Path) -> Path:
    """Racine iRacingRetro/ : DATA_DIR si le dossier y est, sinon deux niveaux au-dessus."""
    folder = folder.resolve()
    try:
        folder.relative_to(Path(DATA_DIR).resolve())
        return Path(DATA_DIR).resolve()
    except ValueError:
        return folder.parent.parent


def relative(path: Path | str | None, root: Path) -> str | None:
    """Chemin relatif à la racine, avec des « / » ; absolu s'il est ailleurs."""
    if not path:
        return None
    p = Path(path)
    if not p.is_absolute():
        return p.as_posix()
    try:
        return p.resolve().relative_to(root).as_posix()
    except ValueError:
        return p.as_posix()
