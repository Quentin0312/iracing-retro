"""Les vidéos de iRacingRetro/ que l'appli a le droit de servir, chez soi (`server`) comme à distance
(`remote_pc.agent`) : une seule règle, pour qu'aucun autre fichier du PC ne puisse sortir."""
from __future__ import annotations

from pathlib import Path

MEDIA_TYPES = {".mp4": "video/mp4", ".webm": "video/webm", ".mkv": "video/x-matroska", ".mov": "video/quicktime"}


def inside(base: Path, rel: str) -> Path | None:
    """Le fichier `rel` de `base`, None s'il n'existe pas ou s'il en sort (« .. », lien, chemin absolu)."""
    try:
        target = (base / rel).resolve()
        target.relative_to(base.resolve())
    except (ValueError, OSError):
        return None
    return target if target.is_file() else None


def media_file(root: Path, rel: str) -> tuple[Path, str] | None:
    """La vidéo `rel` et son type, None si ce n'en est pas une de `root`."""
    target = inside(root, rel)
    kind = MEDIA_TYPES.get(target.suffix.lower()) if target else None
    return (target, kind) if target and kind else None
