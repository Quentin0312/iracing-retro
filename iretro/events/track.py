"""La piste change en cours de course (`iretro.track_state`) : ce que la trace en dit, et mes temps habituels dans chaque
virage, à chaque moment de la course.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import statistics
from collections.abc import Iterator

from ..trace import Trace
from ..track_state import Mark, TrackState
from ..values import rounded

SECTORS = 10   # le tour se lit par dixièmes : un accident n'en ralentit qu'un ou deux, la pluie tous


def track_state(trace: Trace, finish_s: dict[int, float], track_change: float) -> TrackState:
    """L'état de la piste tout au long de la course, d'après les autres voitures."""
    return TrackState((m for car in trace.cars if car != trace.player for m in _sectors(trace, car, finish_s)), track_change)


def _sectors(trace: Trace, car: int, finish_s: dict[int, float]) -> Iterator[Mark]:
    """Le temps d'une voiture dans chaque dixième de tour, du deuxième tour à son arrivée (au dernier dixième bouclé, si la
    course s'arrête avant)."""
    last = max((x for x in trace.dist[car] if x is not None), default=0.0)
    end = finish_s.get(car, trace.t[-1]) + 1.0
    at = [trace.time_at_dist(car, 1 + i / SECTORS) for i in range(int((last - 1) * SECTORS) + 1)]
    for i, (a, b) in enumerate(zip(at, at[1:])):
        if a is not None and b is not None and a < b <= end:
            yield (a + b) / 2, car, i % SECTORS, b - a


def usual_corner_times(analyse: dict, track: TrackState | None) -> dict[tuple[str, int], float]:
    """Mon temps habituel dans chaque virage, à chacun de mes passages propres : {(virage, tour): secondes}. Mon temps médian
    de la course ; quand la piste change, celui de mes autres passages sur une piste dans le même état. Sans deux autres, un
    passage ne perd rien : ramener ceux d'une autre piste inventerait deux fois plus de virages ratés. Les médianes
    d'analyse.json ne serviraient pas : elles ne gardent que l'état de la piste où j'ai le plus roulé."""
    clean: dict[str, list[dict]] = {}
    for p in analyse.get("passages") or []:
        if p.get("propre") and None not in (p.get("temps_s"), p.get("debut_s")):
            clean.setdefault(p["virage"], []).append(p)
    out = {}
    for corner, passes in clean.items():
        if track is None or not track.changed:
            out |= dict.fromkeys(((corner, p["tour"]) for p in passes), rounded(statistics.median(p["temps_s"] for p in passes)))
            continue
        for p in passes:
            here = p["debut_s"]
            same = [q["temps_s"] * track.scale(here, q["debut_s"]) for q in passes if q is not p and track.alike(here, q["debut_s"])]
            out[corner, p["tour"]] = rounded(statistics.median(same)) if len(same) >= 2 else p["temps_s"]
    return out
