"""Deux lectures du même tour : à quel point elles disent la même chose.

La référence est mon tour lu avec tout ce qui existe pour ma voiture ; l'autre lecture, le même tour tiré seulement de ce qu'un
replay donne de n'importe laquelle. On compare ce que la carte montre : la trajectoire, où commence chaque phase, où s'engage
chaque rapport. Ce que vaut la lecture sur ma voiture est ce qu'elle vaut sur celle d'un autre pilote, dont personne n'a la
vérité.

  python -m iretro.driven_lap.agreement iRacingRetro/courses/<course>
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from ..formats import DRIVEN_LAP, SEEN_LAPS

REACH_M = 40.0      # un changement lu à plus de ça de sa vraie place n'est pas le même
AROUND_M = 60.0     # où chercher ma ligne près d'un point lu : jamais sur une autre partie du circuit, qui peut passer à côté


def _column(lap: dict, name: str) -> np.ndarray:
    return np.array([np.nan if x is None else x for x in lap[name]], float)


def spread(errors) -> dict | None:
    """Ce que valent des écarts : la moitié, 95 % et la totalité sont sous ces nombres. None sans aucun."""
    known = np.abs(np.array(errors, float))
    known = known[np.isfinite(known)]
    if not len(known):
        return None
    return {"count": len(known), "median": round(float(np.median(known)), 2), "p95": round(float(np.quantile(known, 0.95)), 2),
            "max": round(float(known.max()), 2)}


def beside(reference: dict, reading: dict, step_m: float) -> np.ndarray:
    """La distance de chaque point lu à ma vraie ligne, en mètres."""
    line, read = (np.column_stack([_column(lap, "x_m"), _column(lap, "y_m")]) for lap in (reference, reading))
    best = np.full(len(read), np.inf)
    ahead = np.roll(line, -1, axis=0) - line
    long = np.maximum((ahead ** 2).sum(1), 1e-9)
    reach = round(AROUND_M / step_m)
    for k in range(-reach, reach + 1):
        start, along, size = np.roll(line, -k, axis=0), np.roll(ahead, -k, axis=0), np.roll(long, -k)
        share = np.clip(((read - start) * along).sum(1) / size, 0, 1)
        best = np.fmin(best, np.hypot(*(start + along * share[:, None] - read).T))
    return np.where(np.isfinite(read).all(1), best, np.nan)


def changes(reference: list[dict], reading: list[dict], name: str, length_m: float) -> dict:
    """Où commence chaque phase (`name` : `kind`) ou chaque rapport (`gear`) : l'écart avec le plus proche du même genre dans
    l'autre lecture (positif : lu trop loin), ceux qu'elle a manqués, ceux qu'elle a en trop."""
    left = [(s[name], s["from_m"]) for s in reading if s["from_m"] > 0]
    out = {"found": [], "missed": [], "extra": left}
    for what, at in [(s[name], s["from_m"]) for s in reference if s["from_m"] > 0]:
        away = [((m - at + length_m / 2) % length_m - length_m / 2, (w, m)) for w, m in left if w == what]
        off, nearest = min(away, key=lambda x: abs(x[0]), default=(np.inf, None))
        if abs(off) <= REACH_M:
            out["found"].append({"what": what, "at_m": at, "off_m": round(float(off), 1)})
            left.remove(nearest)
        else:
            out["missed"].append((what, at))
    return out


def same_phase(reference: list[dict], reading: list[dict], length_m: float) -> float:
    """La part du tour où les deux lignes ont la même couleur."""
    grid = np.arange(0.0, length_m)
    kinds = [np.array([phases[i]["kind"] for i in np.searchsorted([p["from_m"] for p in phases], grid, side="right") - 1], object)
             for phases in (reference, reading)]
    return float((kinds[0] == kinds[1]).mean())


def agreement(reference: dict, reading: dict, step_m: float, length_m: float) -> dict:
    """L'accord de deux lectures d'un même tour, au format de `driven_lap`. None pour ce qu'une des deux ne sait pas."""
    def known(name):
        return reference.get(name) is not None and reading.get(name) is not None

    phases = changes(reference["phases"], reading["phases"], "kind", length_m)
    gears = changes(reference["gears"], reading["gears"], "gear", length_m)
    return {
        "line_m": spread(beside(reference, reading, step_m)) if known("x_m") else None,
        "speed_kmh": spread(_column(reading, "speed_kmh") - _column(reference, "speed_kmh")) if known("speed_kmh") else None,
        "same_phase": round(same_phase(reference["phases"], reading["phases"], length_m), 3),
        "phases": {**phases, "off_m": spread([x["off_m"] for x in phases["found"]])},
        "gears": {**gears, "off_m": spread([x["off_m"] for x in gears["found"]])},
    }


def of_race(folder: Path) -> dict | None:
    """L'accord des deux lectures de mon meilleur tour dans une course ; None s'il n'a été lu que d'une façon."""
    mine, seen = DRIVEN_LAP.read(folder), SEEN_LAPS.read(folder)
    for reference in (mine or {}).get("laps", []):
        for reading in (seen or {}).get("laps", []):
            if reading["me"] and reading["lap"] == reference["lap"]:
                return agreement(reference, reading, mine["step_m"], mine["track"]["length_m"])
    return None


def told(found: dict) -> str:
    """L'accord en quelques lignes, pour le journal."""
    def size(errors, unit):
        return "inconnu" if errors is None else f"{errors['median']} {unit} une fois sur deux, {errors['p95']} dans 95 % des cas, {errors['max']} au pire"

    lines = [f"Trajectoire : {size(found['line_m'], 'm')}", f"Vitesse : {size(found['speed_kmh'], 'km/h')}",
             f"Même phase sur {100 * found['same_phase']:.1f} % du tour"]
    for key, name in (("phases", "Phases"), ("gears", "Rapports")):
        part = found[key]
        lines.append(f"{name} : {len(part['found'])} retrouvés ({size(part['off_m'], 'm')}), {len(part['missed'])} manqués {part['missed']}, "
                     f"{len(part['extra'])} en trop {part['extra']}")
    return "\n".join(lines)


if __name__ == "__main__":
    result = of_race(Path(sys.argv[1]))
    print(told(result) if result else "Mon meilleur tour n'a été lu que d'une façon : rien à comparer.")
