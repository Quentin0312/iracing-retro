"""Un tour vu de près, et les bords du circuit où il se dessine : docs/format-tour.md.

Écrits par `iretro.driven_lap` :
  courses/<course>/driven_lap.json   DRIVEN_LAP    mon meilleur tour : trajectoire, pédales, rapports, techniques
  circuits/<id>/edges.json           TRACK_EDGES   les bords de la piste
"""
from __future__ import annotations

from pathlib import Path

from .core import Format

DRIVEN_LAP = Format(name="iretro.driven-lap", version="1.0", filename="driven_lap.json", page="format-tour.md", compact=True)
TRACK_EDGES = Format(name="iretro.track-edges", version="1.0", filename="edges.json", page="format-tour.md#les-bords-de-la-piste", compact=True)


def circuit_folder(root: str | Path, circuit_id) -> Path:
    """Ce qui est gardé d'un circuit, commun à toutes ses courses."""
    return Path(root) / "circuits" / str(circuit_id)
