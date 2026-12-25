"""Moi face à un pilote plus rapide de ma course : docs/format-reference.md.

Écrit par `iretro.reference` :
  courses/<course>/reference_gap.json   REFERENCE_GAP

Versions : 1.1 = l'écart mètre par mètre au meilleur tour (`lap_gap`) et, par virage, la part perdue à
l'entrée et à la sortie, le début de freinage et les vitesses des deux pilotes ; `null` dans un fichier 1.0
relu, que la prochaine analyse réécrit ; 1.2 = nos vitesses habituelles tout au long de chaque virage (`speed`).
"""
from __future__ import annotations

from .core import Format

ADDED_IN_1_1 = ("start_pct", "apex_pct", "end_pct", "entry_loss_s", "exit_loss_s", "best_lap_entry_loss_s",
                "best_lap_exit_loss_s", *(f"{who}_{what}" for who in ("my", "ref") for what in
                                          ("brake_m", "brakings", "min_speed_kmh", "exit_speed_kmh")))


def _upgrade(doc: dict) -> dict:
    doc.setdefault("lap_gap", None)
    for corner in doc.get("corners") or []:
        for key in ADDED_IN_1_1:
            corner.setdefault(key, None)
        corner.setdefault("speed", None)        # 1.2
    return doc


REFERENCE_GAP = Format(name="iretro.reference-gap", version="1.2", filename="reference_gap.json",
                       page="format-reference.md", upgrade=_upgrade)
