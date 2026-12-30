"""Analyse de performance : docs/format-analyse.md.

Écrite et relue par `iretro.perf`, lue par le bilan de la semaine et la
télémétrie :
  courses/<course>/analyse.json        ANALYSE    virages, tours, comparaison
  circuits/<id>/decoupage.json         DECOUPAGE  virages de référence du circuit

Versions d'analyse.json : 1.1 = enchainements ; 1.2 = bloc « iracing » ; 1.3 = une perte de
contrôle restée sur la piste n'est plus un passage propre (rien à compléter dans un fichier 1.2) ;
1.4 = un seul tour théorique, celui de course.json (meilleurs secteurs réunis). La somme des meilleurs
virages est retirée : dans un enchaînement, le meilleur passage d'un virage peut se payer dans le suivant.
1.5 = quand la piste change en pleine course (pluie, piste qui sèche), seules se comparent les périodes où elle est dans le même
état (`periodes_comparees` ; null dans un fichier plus ancien : toute la course y était comparée).
1.6 = un de mes passages où iRacing m'a compté un incident, d'après ma télémétrie, n'est plus propre (rien à compléter dans un fichier 1.5).
"""
from __future__ import annotations

from .core import Format


def _upgrade_analyse(doc: dict) -> dict:
    doc.setdefault("iracing", None)        # 1.0 et 1.1 : version d'iRacing non notée
    doc.setdefault("periodes_comparees", None)
    _sector_theoretical_lap(doc)
    return doc


def _sector_theoretical_lap(doc: dict) -> None:
    """Avant la 1.4, `tour_theorique_s` additionnait les meilleurs virages, et celui de course.json
    s'appelait `tour_theorique_secteurs_s` : il reprend sa place."""
    summary = doc.get("resume") or {}
    if "tour_theorique_secteurs_s" not in summary:
        return
    best, lap = summary.get("meilleur_tour_s"), summary.pop("tour_theorique_secteurs_s")
    summary["tour_theorique_s"] = lap
    summary["gain_theorique_s"] = round(max(0.0, best - lap), 3) if best and lap else None
    for car in doc.get("voitures") or []:
        car.pop("tour_theorique_s", None)


ANALYSE = Format(name="iretro.analyse", version="1.6", filename="analyse.json", page="format-analyse.md",
                 compact=True, upgrade=_upgrade_analyse)
DECOUPAGE = Format(name="iretro.decoupage", version="1.0", filename="decoupage.json",
                   page="format-analyse.md#découpage-en-virages")
