"""Ce que l'overlay affiche pendant un clip : place, tour, écarts avec mes voisins."""
from __future__ import annotations

from ..events import Race
from ..events.gaps import standing_gap_s
from ..trace import Trace


def overlay(trace: Trace, race: Race, start: float, end: float, step_s: float = 1.0) -> list[dict]:
    """Position, tour et écarts (au chrono) avec les voitures devant et derrière,
    environ une fois par seconde et à chaque changement de position."""
    me, t = trace.player, trace.t
    out: list[dict] = []
    last_t = None
    grid = trace.index_at(race.start_s)
    for sample in range(trace.index_at(start), trace.index_at(end) + 1):
        if not (start - 0.5 <= t[sample] <= end + 0.5):
            continue
        if trace.dist[me][sample] is None:
            continue
        # Avant le départ, des voitures ne sont pas encore posées sur la grille (place fausse de
        # quelques secondes) : la place et les écarts sont ceux du départ.
        k = max(sample, grid)
        pos = race.standing.position(me, k)
        lap = race.standing.lap(me, k)
        if race.laps and lap and lap > race.laps:
            lap = race.laps  # après le damier : on reste sur le dernier tour
        if last_t is not None and t[sample] - last_t < step_s and out and out[-1]["position"] == pos:
            continue
        ahead, behind = race.standing.neighbours(me, k)
        ga = standing_gap_s(race.standing, trace.reach(ahead), ahead, me, k, race.ref_lap_s) if ahead is not None else None
        gb = standing_gap_s(race.standing, trace.reach(me), me, behind, k, race.ref_lap_s) if behind is not None else None
        sample_out = {
            "t": round(t[sample], 2), "position": pos, "lap": lap,
            "gap_ahead_s": round(ga, 2) if ga is not None else None,
            "ahead": trace.name(ahead) if ahead is not None else None,
            "gap_behind_s": round(gb, 2) if gb is not None else None,
            "behind": trace.name(behind) if behind is not None else None,
        }
        # Seulement quand ce n'est pas ma place ± 1 : une voiture qui a quitté la course garde la sienne.
        for key, car, expected in (("ahead_position", ahead, -1), ("behind_position", behind, 1)):
            place = race.standing.position(car, k) if car is not None else None
            if place is not None and pos is not None and place != pos + expected:
                sample_out[key] = place
        out.append(sample_out)
        last_t = t[sample]
    return out
