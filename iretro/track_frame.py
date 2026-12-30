"""Le repère d'un circuit : x vers l'est et y vers le nord, en mètres depuis le point qu'iRacing donne comme celui du
circuit (`TrackLatitude`, `TrackLongitude`). Le même dans un .ibt et dans un replay : deux tours tirés l'un et l'autre
se superposent."""
from __future__ import annotations

import re

import numpy as np

EARTH_M, FLATTENING = 6378137.0, 0.00669437999014


def origin(session: dict) -> tuple[float, float] | None:
    """(latitude, longitude) du circuit, d'après les infos de session d'iRacing (« 53.180009 m »)."""
    weekend = session.get("WeekendInfo") or {}
    found = [re.match(r"\s*(-?\d+(?:\.\d+)?)", str(weekend.get(key))) for key in ("TrackLatitude", "TrackLongitude")]
    return (float(found[0][1]), float(found[1][1])) if all(found) else None


def plane(lat: np.ndarray, lon: np.ndarray, origin: tuple[float, float]) -> np.ndarray:
    """Latitude et longitude en mètres vers l'est et le nord, autour de `origin`."""
    at = np.radians(origin[0])
    w = np.sqrt(1 - FLATTENING * np.sin(at) ** 2)
    east = np.radians(lon - origin[1]) * EARTH_M / w * np.cos(at)
    return np.stack([east, (np.radians(lat) - at) * EARTH_M * (1 - FLATTENING) / w ** 3], axis=1)
