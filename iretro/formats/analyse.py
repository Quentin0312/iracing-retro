"""Analyse de performance : docs/format-analyse.md.

Écrite et relue par `iretro.perf`, lue par le bilan de la semaine et la
télémétrie :
  courses/<course>/analyse.json        ANALYSE    virages, tours, comparaison
  circuits/<id>/decoupage.json         DECOUPAGE  virages de référence du circuit

Versions d'analyse.json : 1.1 = enchainements ; 1.2 = bloc « iracing » ; 1.3 = une perte de
contrôle restée sur la piste n'est plus un passage propre (rien à compléter dans un fichier 1.2).
"""
from __future__ import annotations

from .core import Format


def _upgrade_analyse(doc: dict) -> dict:
    doc.setdefault("iracing", None)        # 1.0 et 1.1 : version d'iRacing non notée
    return doc


ANALYSE = Format(name="iretro.analyse", version="1.3", filename="analyse.json", page="format-analyse.md",
                 compact=True, upgrade=_upgrade_analyse)
DECOUPAGE = Format(name="iretro.decoupage", version="1.0", filename="decoupage.json",
                   page="format-analyse.md#découpage-en-virages")
