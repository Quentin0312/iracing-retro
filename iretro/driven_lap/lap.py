"""Le tour d'un pilote, ramené à l'avancement sur le circuit."""
from __future__ import annotations

import numpy as np

from ..telemetrie.pilotage import Tour
from ..values import rounded
from .pedals import gears, phases

STEP_M = 2.0
EARTH_M, FLATTENING = 6378137.0, 0.00669437999014
CHANNELS = {"speed_kmh": 1, "throttle": 3, "brake": 3, "steering_deg": 1}      # voie : décimales


def plane(lat, lon, origin: tuple[float, float]) -> tuple[np.ndarray, np.ndarray]:
    """Latitude et longitude en mètres vers l'est et vers le nord, depuis `origin`."""
    at = np.radians(origin[0])
    w = np.sqrt(1 - FLATTENING * np.sin(at) ** 2)
    east = np.radians(np.asarray(lon, float) - origin[1]) * EARTH_M / w * np.cos(at)
    return east, (np.radians(np.asarray(lat, float)) - at) * EARTH_M * (1 - FLATTENING) / w ** 3


def _column(values, idx) -> np.ndarray:
    """Une voie, `nan` où elle manque."""
    return np.array([np.nan if values is None or values[i] is None else values[i] for i in idx], float)


def _listed(values: np.ndarray, digits: int) -> list[float | None] | None:
    if np.isnan(values).all():
        return None
    return [None if np.isnan(v) else round(float(v), digits) for v in values]


def driven_lap(ch: dict, length_m: float, lap: dict, techniques: list[dict], origin: tuple[float, float] | None = None,
               step_m: float = STEP_M) -> dict:
    """Le tour `lap` (`n`, `debut_s`, `fin_s`) tiré de voies nommées comme celles de telemetrie.json.gz. Les places viennent de
    `x_m` et `y_m` si elles y sont, sinon de `lat` et `lon` autour de `origin`. `techniques` : celles de toute la course."""
    tour = Tour(ch, length_m, lap["debut_s"], lap["fin_s"])
    known = [k for k, x in enumerate(tour.x) if x is not None]
    idx = [tour.idx[k] for k in known]
    t, x = np.array([tour.t[k] for k in known]), np.maximum.accumulate([tour.x[k] for k in known])
    ahead = np.concatenate([[True], np.diff(x) > 0])        # à l'arrêt ou en marche arrière, l'avancement n'a plus d'instant à lui
    grid = np.arange(0.0, length_m, step_m)

    def along(values: np.ndarray) -> np.ndarray:
        return np.interp(grid, x[ahead], values[ahead])

    if ch.get("x_m"):
        east, north = _column(ch["x_m"], idx), _column(ch["y_m"], idx)
    else:
        east, north = plane(_column(ch["lat"], idx), _column(ch["lon"], idx), origin)

    def at(second: float) -> float:
        """L'avancement à un instant, dans les bornes du tour."""
        return rounded(min(max(float(np.interp(second, t, x, left=0.0, right=length_m)), 0.0), length_m), 1)

    mine = [m for m in techniques if m["lap"] == lap["n"]]
    around = [m for m in techniques if m["end_s"] > t[0] and m["start_s"] < t[-1]]
    times = t.tolist()

    def spans(found, name) -> list[dict]:
        out = [{name: value, "from_m": at(times[i]) if i else 0.0, "to_m": at(times[j + 1]) if j + 1 < len(times) else rounded(length_m, 1)}
               for value, i, j in found]
        return [s for s in out if s["to_m"] > s["from_m"]]

    return {
        "lap": lap["n"], "start_s": rounded(lap["debut_s"]), "time_s": rounded(lap["fin_s"] - lap["debut_s"]),
        "t_s": _listed(along(t - lap["debut_s"]), 3),
        "x_m": _listed(along(east), 2), "y_m": _listed(along(north), 2),
        **{name: _listed(along(_column(ch.get(name), idx)), digits) for name, digits in CHANNELS.items()},
        "phases": spans(phases(times, None if ch.get("throttle") is None else [ch["throttle"][i] for i in idx], around), "kind"),
        "gears": spans(gears(times, [ch["gear"][i] for i in idx]) if ch.get("gear") else [], "gear"),
        "techniques": [{"kind": m["kind"], "corner": m["corner"], "from_m": at(m["start_s"]), "to_m": at(m["end_s"]),
                        "duration_s": rounded(m["end_s"] - m["start_s"], 2), "measures": m["measures"]} for m in mine],
    }
