"""Ce que l'overlay affiche pendant un clip : place, tour, écarts avec mes voisins."""
from __future__ import annotations

from ..events import Race
from ..events.gaps import standing_gap_s
from ..trace import Trace, steady


def overlay(trace: Trace, race: Race, start: float, end: float, step_s: float = 1.0) -> list[dict]:
    """Position, tour et écarts (au chrono) avec les voitures devant et derrière,
    environ une fois par seconde et à chaque changement de position. Une place perdue puis reprise en moins de 3 s ne se
    montre pas (`trace.steady`) : mes voisins et leurs écarts attendent avec elle, comme dans le lecteur de l'appli."""
    me, t, standing = trace.player, trace.t, race.standing
    out: list[dict] = []
    last_t = None
    # Jusqu'au feu vert, la place est celle de la grille : des voitures n'y sont pas encore posées (place fausse de quelques
    # secondes), et en départ lancé ma voisine de file peut être un peu devant sans m'avoir pris de place.
    green = trace.index_at(race.start_s)
    grid = {race.grid_position(trace, car): car for car in trace.cars}
    slot = race.grid_position(trace, me)
    places = [slot if slot is not None and k <= green else standing.position(me, max(k, green)) for k in range(len(trace))]
    shown = steady(t, places)
    for sample in range(trace.index_at(start), trace.index_at(end) + 1):
        if not (start - 0.5 <= t[sample] <= end + 0.5):
            continue
        if trace.dist[me][sample] is None:
            continue
        k = max(shown[sample], green)
        pos = places[k]
        lap = standing.lap(me, max(sample, green))
        if race.laps and lap and lap > race.laps:
            lap = race.laps  # après le damier : on reste sur le dernier tour
        if last_t is not None and t[sample] - last_t < step_s and out and out[-1]["position"] == pos:
            continue
        ahead, behind = on_road = standing.neighbours(me, k)
        on_grid = slot is not None and k == green
        if on_grid:
            ahead, behind = grid.get(slot - 1), grid.get(slot + 1)
        # un écart n'a de sens qu'avec la voiture qui me précède ou me suit vraiment sur la piste
        ga = standing_gap_s(standing, trace.reach(ahead), ahead, me, k, race.ref_lap_s) \
            if ahead is not None and ahead == on_road[0] else None
        gb = standing_gap_s(standing, trace.reach(me), me, behind, k, race.ref_lap_s) \
            if behind is not None and behind == on_road[1] else None
        sample_out = {
            "t": round(t[sample], 2), "position": pos, "lap": lap,
            "gap_ahead_s": round(ga, 2) if ga is not None else None,
            "ahead": trace.name(ahead) if ahead is not None else None,
            "gap_behind_s": round(gb, 2) if gb is not None else None,
            "behind": trace.name(behind) if behind is not None else None,
        }
        # Seulement quand ce n'est pas ma place ± 1 : une voiture qui a quitté la course garde la sienne.
        for key, car, expected in (("ahead_position", ahead, -1), ("behind_position", behind, 1)):
            place = standing.position(car, k) if car is not None and not on_grid else None
            if place is not None and pos is not None and place != pos + expected:
                sample_out[key] = place
        out.append(sample_out)
        last_t = t[sample]
    return out
