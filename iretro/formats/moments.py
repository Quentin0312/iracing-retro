"""Moments forts d'une course (`moments.json`) : docs/format-moments.md.

Écrit par la détection (`iretro.highlights`, appelée par `retro`), lu par la
capture, le plan de montage et l'extraction (`course_data`).

Versions : 1.0 = « version »: 1 sans champ « format » ; 1.1 = champ « format »
et bloc « iracing ». Un fichier 1.0 se lit comme un 1.1. 1.2 = plan de caméras de toute la course
(`race_camera_plan`), filmé par la prise unique ; null dans un fichier plus ancien. 1.3 = chaque
moment renvoie à son événement d'events.json (`event_id`) : les moments sont choisis parmi les
événements de la brique `iretro.events` ; null dans un fichier plus ancien.
"""
from __future__ import annotations

from .. import compat
from .core import Format


def _upgrade(doc: dict) -> dict:
    if not isinstance(doc.get("iracing"), dict):
        doc["iracing"] = compat.merge_info()
    doc.setdefault("race_camera_plan", None)   # 1.1 → 1.2 : course filmée clip par clip
    for m in compat.as_list(doc.get("moments")):   # 1.2 → 1.3 : moments détectés à part, sans événement
        if isinstance(m, dict):
            m.setdefault("event_id", None)
    return doc


MOMENTS = Format(name="iretro.moments", version="1.4", filename="moments.json", page="format-moments.md",
                 legacy_unnamed=True, upgrade=_upgrade)
