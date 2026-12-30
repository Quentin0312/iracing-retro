"""Un tour vu de près, et les bords du circuit où il se dessine : docs/format-tour.md.

Écrits par `iretro.driven_lap` :
  courses/<course>/driven_lap.json   DRIVEN_LAP    mon meilleur tour : trajectoire, pédales, rapports, techniques
  circuits/<id>/edges.json           TRACK_EDGES   les bords de la piste
Écrit par la brique qui lit le replay, avec ce qu'il donne de n'importe quelle voiture :
  courses/<course>/seen_laps.json    SEEN_LAPS     d'autres tours au même format : un pilote plus rapide, et le mien, pour vérifier
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from .core import Format

DRIVEN_LAP = Format(name="iretro.driven-lap", version="1.0", filename="driven_lap.json", page="format-tour.md", compact=True)
SEEN_LAPS = replace(DRIVEN_LAP, filename="seen_laps.json")
TRACK_EDGES = Format(name="iretro.track-edges", version="1.0", filename="edges.json", page="format-tour.md#les-bords-de-la-piste", compact=True)


def circuit_folder(root: str | Path, circuit_id) -> Path:
    """Ce qui est gardé d'un circuit, commun à toutes ses courses."""
    return Path(root) / "circuits" / str(circuit_id)
