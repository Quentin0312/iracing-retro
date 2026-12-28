"""Les gestes habituels d'un autre pilote, virage par virage, à côté des miens.

Le pilotage lu (`pedals.read`) passe par le même moteur que ma télémétrie : mêmes techniques (`telemetrie.techniques`),
mêmes repères (`telemetrie.usual`), en mètres avant le point le plus lent du virage. Seuls sortent ceux que l'examen a
validés (docs/connaissances-appliquees.md, « Lire un autre pilote dans le replay ») : la pleine charge, le lever de pied et
la reprise hésitante ne se lisent pas assez bien pour être montrés, et aucun écart n'est chiffré en temps.
"""
from __future__ import annotations

import bisect
import statistics
from dataclasses import replace

import numpy as np

from ..telemetrie import pilotage, techniques
from ..telemetrie.signals import Signals
from ..telemetrie.usual import MIN_PASSES, MIN_SHARE, usual
from ..values import rounded
from .pedals import G, Drive
from .recording import RATE, Recording, Seen

READABLE = ("brake_m", "turn_in_m", "release_m", "throttle_m")
EXIT_FRAMES = 3 * RATE // 2             # la sortie : une seconde et demie après le point le plus lent


def _values(x: np.ndarray, digits: int) -> list[float]:
    return np.round(x, digits).tolist()


def _channels(seen: Seen, speed, accel, lat_accel, brake, throttle) -> dict:
    """Les voies d'un telemetrie.json.gz dont le moteur a besoin."""
    return {"t": _values(seen.t, 4), "lap_pct": _values(seen.x / seen.length_m % 1.0, 7), "lap": seen.lap.astype(int).tolist(),
            "speed_kmh": _values(speed * 3.6, 3), "brake": _values(brake, 4), "throttle": _values(throttle, 4),
            "lat_accel_g": _values(lat_accel / G, 4), "long_accel_g": _values(accel / G, 4),
            "track_surface": seen.surface.astype(int).tolist(), "on_pit_road": seen.pit.astype(int).tolist()}


def drive_channels(seen: Seen, drive: Drive) -> dict:
    """Le pilotage lu, dans la forme de ma télémétrie. Une image qui n'a pas pu être lue y est hors de la piste : aucun passage
    qui la contient ne compte."""
    seen = replace(seen, surface=np.where(drive.read, seen.surface, pilotage.OFF_TRACK))
    return _channels(seen, drive.speed, drive.accel, drive.lat_accel, drive.brake, drive.throttle)


def my_channels(recording: Recording) -> dict:
    """Le mien, mesuré, à la même cadence."""
    r = recording
    return _channels(r.seen, r.speed, r.long_accel, r.lat_accel, r.brake, r.throttle)


def _typical(values: list[float], passes: int, digits: int) -> float | None:
    """La médiane d'un geste, s'il est là dans la plupart des passages (la règle de `usual`)."""
    return rounded(statistics.median(values), digits) if len(values) >= max(MIN_PASSES, MIN_SHARE * passes) else None


def usual_marks(ch: dict, corners: list[dict], length_m: float) -> dict[str, dict | None]:
    """Par virage : où, d'habitude, ce pilote freine, commence son trail braking, lâche le frein et reprend l'accélérateur, et
    sa pression en commençant à tourner. `None` sans assez de passages propres. Mêmes voies pour lui et pour moi."""
    laps = pilotage.tours_depuis_telemetrie(ch)
    passes = pilotage.passages(ch, length_m, laps, corners)
    found = techniques.detect(Signals(ch), length_m, laps, corners)
    out = {}
    for corner, marks in usual(found, passes, corners, ch, length_m).items():
        clean = {p["lap"] for p in passes if p["corner"] == corner and p.get("clean")}
        pressures = [m["measures"]["brake_at_turn_in_pct"] for m in found
                     if m["kind"] == "trail_braking" and m["corner"] == corner and m["lap"] in clean]
        out[corner] = marks and {"passes": marks["passes"], **{k: marks[k] for k in READABLE},
                                 "brake_at_turn_in_pct": _typical(pressures, marks["passes"], 0)}
    return out


def usual_line(ch: dict, place: np.ndarray, corners: list[dict], length_m: float) -> dict[str, dict | None]:
    """Par virage : sa place habituelle, en mètres à gauche de ma ligne médiane, au point le plus lent et en sortie. En ligne
    droite et au freinage, rien ne la trahit : elle n'est pas donnée."""
    passes = pilotage.passages(ch, length_m, pilotage.tours_depuis_telemetrie(ch), corners)
    t, speed = ch["t"], np.asarray(ch["speed_kmh"])
    out = {}
    for c in corners:
        clean = [p for p in passes if p["corner"] == c["id"] and p.get("clean")]
        seen = []
        for p in clean:
            a, b = bisect.bisect_left(t, p["start_s"]), bisect.bisect_left(t, p["end_s"])
            slowest = a + int(np.argmin(speed[a:b]))
            at = place[[slowest, min(slowest + EXIT_FRAMES, b - 1)]]
            if np.isfinite(at).all():
                seen.append(at)
        there = [_typical([float(x[k]) for x in seen], len(clean), 2) for k in (0, 1)]
        out[c["id"]] = None if None in there else {"passes": len(clean), "slowest_place_m": there[0], "exit_place_m": there[1]}
    return out
