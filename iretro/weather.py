"""Météo d'une course telle que l'appli la montre, à partir des conditions de course.json, et ce qu'elle interdit de comparer.

Tout est mesuré dans le replay pendant ma course : ce que la session annonce date de son chargement (jusqu'à 33,8 °C pour une
piste courue à 20, « 0 % » de pluie sous une averse). L'air, le vent et la pluie se rabattent sur l'annonce quand le replay ne
les donne pas ; la piste, jamais. Le ciel est celui qu'il a fait le plus longtemps.
"""
from __future__ import annotations

import math

from . import compat

MS_TO_KMH = 3.6
WET_RACE_PCT = 10     # piste mouillée un dixième de ma course : ce n'est plus une course au sec


def is_wet(course: dict) -> bool:
    """Ma course (course.json) s'est courue sur une piste mouillée, en partie au moins : ni ses temps, ni ce que la voiture y
    tenait ne valent pour une autre (docs/connaissances/meteo-et-piste.md). Non quand le replay ne dit rien de la piste."""
    return ((course.get("conditions") or {}).get("wet_track_pct") or 0) >= WET_RACE_PCT


def _wind_from_deg(raw) -> float | None:
    """« 5.30 rad » : d'où vient le vent, en degrés depuis le nord, dans le sens horaire."""
    text = str(raw or "").strip()
    value = compat.to_float(text) if text.endswith("rad") else None
    return None if value is None else round(math.degrees(value) % 360, 1)


def of_course(course: dict) -> dict | None:
    """La météo d'une course (course.json), ou None si rien n'en est connu."""
    cond = course.get("conditions") or {}

    def measured(name: str, announced: float | None) -> float | None:
        return announced if cond.get(name) is None else cond[name]

    wind = measured("measured_wind_ms", cond.get("vent_ms"))
    out = {
        "air_c": measured("air_moyen_c", cond.get("air_c")),
        "track_c": cond.get("piste_moyenne_c"),
        "wind_kmh": None if wind is None else round(wind * MS_TO_KMH, 1),
        "wind_from_deg": measured("measured_wind_from_deg", _wind_from_deg(cond.get("vent_direction"))),
        "rain_pct": measured("measured_rain_pct", cond.get("pluie_pct")),
        "sky": cond.get("sky"),
    }
    return out if any(v is not None for v in out.values()) else None
