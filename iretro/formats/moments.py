"""Moments forts d'une course (`moments.json`) : docs/format-moments.md.

Écrit par la détection (`iretro.highlights`, appelée par `retro`), lu par la
capture, le plan de montage et l'extraction (`course_data`).

Versions : 1.0 = « version »: 1 sans champ « format » ; 1.1 = champ « format »
et bloc « iracing ». Un fichier 1.0 se lit comme un 1.1. 1.2 = plan de caméras de toute la course
(`race_camera_plan`), filmé par la prise unique ; null dans un fichier plus ancien.
"""
from __future__ import annotations

from .. import compat
from .core import Format


def _upgrade(doc: dict) -> dict:
    if not isinstance(doc.get("iracing"), dict):
        doc["iracing"] = compat.merge_info()
    doc.setdefault("race_camera_plan", None)   # 1.1 → 1.2 : course filmée clip par clip
    return doc


MOMENTS = Format(name="iretro.moments", version="1.2", filename="moments.json", page="format-moments.md",
                 legacy_unnamed=True, upgrade=_upgrade)
