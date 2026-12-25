"""Météo d'une course telle que l'appli la montre, à partir des conditions de course.json.

La piste est la moyenne pendant la course : la valeur annoncée au chargement de la session ne la
reflète pas (vue jusqu'à 33,8 °C pour une course courue à 20 °C). L'air est la moyenne, à défaut
la valeur annoncée. Le ciel est celui qu'il a fait le plus longtemps. Le vent et la pluie sont ceux qu'iRacing annonce pour la session.
"""
from __future__ import annotations

import math

from . import compat

MS_TO_KMH = 3.6


def _wind_from_deg(raw) -> float | None:
    """« 5.30 rad » : d'où vient le vent, en degrés depuis le nord, dans le sens horaire."""
    text = str(raw or "").strip()
    value = compat.to_float(text) if text.endswith("rad") else None
    return None if value is None else round(math.degrees(value) % 360, 1)


def of_course(course: dict) -> dict | None:
    """La météo d'une course (course.json), ou None si rien n'en est connu."""
    cond = course.get("conditions") or {}
    air = cond.get("air_moyen_c")
    wind = cond.get("vent_ms")
    out = {
        "air_c": air if air is not None else cond.get("air_c"),
        "track_c": cond.get("piste_moyenne_c"),
        "wind_kmh": None if wind is None else round(wind * MS_TO_KMH, 1),
        "wind_from_deg": _wind_from_deg(cond.get("vent_direction")),
        "rain_pct": cond.get("pluie_pct"),
        "sky": cond.get("sky"),
    }
    return out if any(v is not None for v in out.values()) else None
