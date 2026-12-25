"""La course vue par les détecteurs : départ, drapeau à damier, arrivée de chaque voiture, tour de
référence, et les deux outils que tous partagent (numéro de tour, plages d'instants).

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import bisect
import math
import statistics
from dataclasses import dataclass, field

from ..trace import STATE_CHECKERED, Standing, Trace, green_index, waiting_in_pits


@dataclass
class Race:
    start_s: float
    checkered_s: float | None
    finish_s: dict[int, float]  # passage sous le drapeau à damier, par voiture
    ref_lap_s: float
    laps: int | None
    standing: Standing = field(repr=False, compare=False)   # la place de chaque voiture, à tout instant

    def player_end(self, trace: Trace) -> float:
        return self.finish_s.get(trace.player, trace.t[-1])

    def grid_position(self, trace: Trace, car: int) -> int | None:
        """Place de départ, parmi les voitures présentes au feu vert : l'ordre des qualifications, puis les
        voitures sans qualification dans l'ordre au feu vert, puis celles qui partent des stands. L'ordre au
        feu vert ne suffit pas : en départ lancé sur deux files, ma voisine de file peut être quelques mètres
        devant, et la voie des stands peut être après la ligne (Red Bull Ring, courses 1, 3 et 4)."""
        k = trace.index_at(self.start_s)
        there = {c: place for c in trace.cars if (place := self.standing.position(c, k)) is not None}
        order = sorted(there, key=lambda c: (trace.pit[c][k], trace.qualifying.get(c, len(there) + 1000), there[c]))
        return order.index(car) + 1 if car in there else None

    def racing(self, car: int, time_s: float) -> bool:
        return self.start_s <= time_s <= self.finish_s.get(car, float("inf"))


def find_start(trace: Trace) -> float:
    green = green_index(trace.state)
    if green is not None:
        return trace.t[green]
    # Sans SessionState : premier instant où ma voiture roule vraiment
    v = trace.speed(trace.player)
    normal = statistics.median([x for x in v if x and x > 0] or [0.01])
    for k, x in enumerate(v):
        if x is not None and x > 0.3 * normal:
            return trace.t[max(0, k - 1)]
    return trace.t[0]


def find_race(trace: Trace) -> Race:
    start = find_start(trace)
    laps = trace.lap_times(trace.player)
    clean = [lt for (_n, _a, _b, lt) in laps if _n > 1] or [lt for (*_x, lt) in laps]
    if clean:
        ref = statistics.median(clean)
    else:
        v = [x for x in trace.speed(trace.player) if x and x > 0]
        ref = 1.0 / statistics.median(v) if v else 90.0

    checkered = None
    for k in range(1, len(trace)):
        s = trace.state[k]
        if s is not None and s >= STATE_CHECKERED and (trace.state[k - 1] or 0) < STATE_CHECKERED:
            checkered = trace.t[k]
            break
    total_laps = None
    from_state = checkered is not None
    if checkered is None:
        # Sans SessionState : le leader a franchi la ligne pour la dernière fois
        best = max(trace.cars, key=lambda c: max(x for x in trace.dist[c] if x is not None))
        total_laps = int(max(x for x in trace.dist[best] if x is not None))
        checkered = trace.crossing_time(best, float(total_laps))
    finish = {}
    if checkered is not None:
        lead = best_car(trace, checkered)
        after = checkered
        if lead is not None:
            dl = trace.driven(lead, trace.index_at(checkered))
            if dl is not None:
                # Course au nombre de tours : le damier sort quand le leader passe la
                # ligne, il finit à l'instant même. Course au temps : le damier sort à
                # la fin du temps, le premier finit au passage de ligne suivant.
                timed = trace.timed_race if from_state else False  # sans SessionState : déjà son passage final
                line = trace.crossing_time(lead, float(math.floor(dl)), after_s=checkered - 5.0)
                just_crossed = line is not None and checkered - line <= 3.0
                if timed is None:  # type de course inconnu : le leader vient-il de passer la ligne ?
                    timed = not just_crossed
                if timed:
                    # le vainqueur est le premier à passer cette ligne : pas forcément le leader au
                    # damier, qui peut être doublé ou abandonner dans le dernier tour
                    target = float(math.floor(dl)) + 1.0
                    arrivals = {c: ft for c in trace.cars
                                if (ft := trace.crossing_time(c, target, after_s=checkered - 1e-6)) is not None}
                    if arrivals:
                        lead = min(arrivals, key=arrivals.get)
                        finish[lead] = after = arrivals[lead]  # les autres finissent à leur passage suivant le sien
                else:
                    # son vrai passage : l'état de la session change un peu après
                    finish[lead] = after = line if just_crossed else checkered
            if total_laps is None:
                df = trace.driven(lead, trace.index_at(finish[lead])) if lead in finish else dl
                total_laps = round(df) if df is not None else None
        for c in trace.cars:
            if c == lead:
                continue
            k = max(0, bisect.bisect_right(trace.t, after) - 1)   # dernier échantillon avant l'arrivée du premier
            dk = next((trace.dist[c][j] for j in range(k, -1, -1) if trace.dist[c][j] is not None), None)
            if dk is None:
                continue
            target = float(int(dk) + 1) if dk != int(dk) else dk
            ft = trace.crossing_time(c, target, after_s=after - 1e-6)
            if ft is not None and ft < after - 1e-6:   # passée juste avant le premier : encore un tour
                ft = trace.crossing_time(c, target + 1.0, after_s=after)
            if ft is not None:
                finish[c] = ft
    return Race(start_s=start, checkered_s=checkered, finish_s=finish, ref_lap_s=ref, laps=total_laps,
                standing=Standing(trace.t, trace.dist, finish, waiting_in_pits(trace.t, trace.dist, trace.pit, start)))


def best_car(trace: Trace, time_s: float) -> int | None:
    k = trace.index_at(time_s)
    there = {c: d for c in trace.cars if (d := trace.driven(c, k)) is not None}
    return max(there, key=there.get) if there else None


def lap_of(trace: Trace, k: int) -> int | None:
    d = trace.dist[trace.player][k]
    return int(d) + 1 if d is not None and d >= 0 else (1 if d is not None else None)


def runs(flags: list[bool], t: list[float], min_s: float = 0.0, tolerance_s: float = 0.0) -> list[tuple[int, int]]:
    """Plages d'indices consécutifs où flags est vrai (trous < tolerance_s comblés)."""
    out: list[list[int]] = []
    for k, f in enumerate(flags):
        if not f:
            continue
        if out and t[k] - t[out[-1][1]] <= max(tolerance_s, 1e-9) + (t[k] - t[k - 1] if k else 0):
            out[-1][1] = k
        else:
            out.append([k, k])
    return [(a, b) for a, b in out if t[b] - t[a] >= min_s]
