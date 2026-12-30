"""Un tour vu de près, et le circuit où il se dessine : docs/format-tour.md.

Écrits par `iretro.driven_lap` :
  courses/<course>/driven_lap.json   DRIVEN_LAP    mon meilleur tour : trajectoire, pédales, rapports, techniques
  circuits/<id>/edges.json           TRACK_EDGES   les bords de la piste
Écrit par `iretro.seen_laps` :
  courses/<course>/seen_laps.json    SEEN_LAPS     d'autres tours au même format, avec ce que le replay donne de n'importe quelle
                                                   voiture : un pilote plus rapide, et le mien, pour vérifier
Écrit par `iretro.driven_lap.photo` :
  circuits/<id>/photo.json           TRACK_PHOTO   le circuit photographié d'au-dessus : où se pose l'image, rangée à côté
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from .core import Format


def _upgrade(doc: dict) -> dict:
    """Avant la 1.1, aucun tour ne disait sa vidéo."""
    return {**doc, "laps": [{"video": None, **lap} for lap in doc.get("laps") or []]}


# 1.1 (30/12/2026) : `laps[].video`, le film de ce tour
DRIVEN_LAP = Format(name="iretro.driven-lap", version="1.1", filename="driven_lap.json", page="format-tour.md", compact=True, upgrade=_upgrade)
SEEN_LAPS = replace(DRIVEN_LAP, filename="seen_laps.json")
TRACK_EDGES = Format(name="iretro.track-edges", version="1.0", filename="edges.json", page="format-tour.md#les-bords-de-la-piste", compact=True)

TRACK_PHOTO = Format(name="iretro.track-photo", version="1.0", filename="photo.json", page="format-tour.md#la-photo-du-circuit")
PHOTO_DIR = "photo"         # ses images, à côté : un dossier par photo, au nom jamais réutilisé


def circuit_folder(root: str | Path, circuit_id) -> Path:
    """Ce qui est gardé d'un circuit, commun à toutes ses courses."""
    return Path(root) / "circuits" / str(circuit_id)
