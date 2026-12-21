"""Événements de ma course (`events.json`) : docs/format-events.md.

Écrit par la brique `iretro.events` (appelée par l'extraction, `course_data`), lu par les pages de
l'appli et le montage (étapes suivantes de la centralisation).

Versions : 1.0 = première version (20/12/2026). 1.1 = ma réaction à l'incident d'une autre voiture
(`my_reaction`, `cost_s`, type `nearby_incident`), l'événement cause (`caused_by`) et d'où vient le
jugement (`sources`) ; inconnus (null) dans un fichier 1.0. 1.2 = le verdict d'iRacing tour par tour
qualifie mes fautes (source `iracing`, détails `iracing_events` et `replay_kind`) ; rien à compléter.
1.3 = attaque et défense probables par virage, côte à côte (types `attack`, `defense`, `side_by_side`),
champs `corner`, `confidence` et `children` (moments d'une bataille, qui n'a plus de rôle global) ;
null, "measured" et [] dans un fichier plus ancien. 1.4 = mes tours (`laps`) : pression, part du tour
gênée, tour à l'air libre ; null dans un fichier plus ancien. 1.5 = `counted` : un dépassement fait ou
subi compte-t-il comme tel (pas pendant mon incident, pas sur une voiture déjà en perdition) ; null
dans un fichier plus ancien.
"""
from __future__ import annotations

from .. import compat
from .core import Format


def _upgrade(doc: dict) -> dict:
    # 1.0 → 1.1 : données utilisées, réaction et cause inconnues (le fichier 1.0 n'avait que le replay)
    doc.setdefault("sources", ["replay"])
    doc.setdefault("laps", None)   # 1.3 → 1.4 : mes tours, inconnus avant
    for e in compat.as_list(doc.get("events")):
        if isinstance(e, dict):
            for key in ("my_reaction", "cost_s", "caused_by"):
                e.setdefault(key, None)
            e.setdefault("sources", ["replay"])
            # 1.2 → 1.3 : virage, confiance et moments d'une bataille, inconnus avant
            e.setdefault("corner", None)
            e.setdefault("confidence", "measured")
            e.setdefault("children", [])
            e.setdefault("counted", None)   # 1.4 → 1.5 : inconnu avant
    return doc


EVENTS = Format(name="iretro.events", version="1.5", filename="events.json", page="format-events.md",
                upgrade=_upgrade)
