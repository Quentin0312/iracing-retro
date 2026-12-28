"""La course vue par les détecteurs : départ, drapeau à damier, arrivée et classement de chaque voiture, tour
de référence, et les deux outils que tous partagent (numéro de tour, plages d'instants).

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import bisect
import math
import statistics
from dataclasses import dataclass, field

from .. import compat
from ..trace import (IN_PIT_STALL, STANDING_GAP_S, STATE_CHECKERED, STATE_COOLDOWN, Standing, Trace, green_index,
                     waiting_in_pits)
from ..track_state import TrackState

START_SEEN_LAP = 0.1    # au départ, le peloton est sur la ligne (0,98 à 1,01 tour avec celui de formation, Red Bull Ring)


@dataclass
class Race:
    start_s: float
    checkered_s: float | None   # None : le replay s'arrête avant la fin de la course (je suis parti)
    finish_s: dict[int, float]  # passage sous le drapeau à damier, par voiture
    ref_lap_s: float
    laps: int | None            # tours du vainqueur ; None sans drapeau à damier
    standing: Standing = field(repr=False, compare=False)   # la place de chaque voiture, à tout instant
    start_seen: bool = True     # faux : iRacing n'a gardé que la suite de la course (longue), `start_s` n'est pas le départ
    # l'état de la piste à tout instant : lesquels de mes passages se comparent (`detect_events`) ; None : tous
    track: TrackState | None = field(default=None, repr=False, compare=False)

    def player_end(self, trace: Trace) -> float:
        return self.finish_s.get(trace.player, trace.t[-1])

    def grid_position(self, trace: Trace, car: int) -> int | None:
        """Place de départ, parmi les voitures présentes au feu vert : l'ordre des qualifications, puis les
        voitures sans qualification dans l'ordre au feu vert, puis celles qui partent des stands. L'ordre au
        feu vert ne suffit pas : en départ lancé sur deux files, ma voisine de file peut être quelques mètres
        devant, et la voie des stands peut être après la ligne (Red Bull Ring, courses 1, 3 et 4). None quand le départ
        n'est pas dans le replay : l'ordre de la suite n'est pas la grille."""
        if not self.start_seen:
            return None
        k = trace.index_at(self.start_s)
        there = {c: place for c in trace.cars if (place := self.standing.position(c, k)) is not None}
        order = sorted(there, key=lambda c: (trace.pit[c][k], trace.qualifying.get(c, len(there) + 1000), there[c]))
        return order.index(car) + 1 if car in there else None

    def finish_positions(self, trace: Trace) -> dict[int, int]:
        """Place de chaque voiture à l'arrivée, sans les pénalités, selon la règle d'iRacing : le plus de tours
        bouclés, puis la première à avoir bouclé le dernier (abandons et disqualifiés compris, mêmes places que ses
        résultats pour les 166 voitures de 15 courses où ils sont définitifs, 28/12). Le replay s'arrête quand je pars :
        sans arrivée, mon tour en cours ne sera jamais bouclé, celui des voitures qui roulent encore le sera."""
        keys = {c: self._final_key(trace, c) for c in trace.cars}
        return {c: 1 + sum(1 for key in keys.values() if key > mine) for c, mine in keys.items()}

    def final_results(self, trace: Trace) -> dict[int, dict]:
        """Les résultats d'iRacing que le replay a gardés, des seules voitures dont la place y est définitive. Ils
        datent parfois d'avant l'arrivée : ils ne valent que jusqu'à la première voiture à qui il y manque un tour
        (Oulton Park, course 8 : ils me donnent 7e ; 12e une fois les autres arrivés)."""
        places = self.finish_positions(trace)

        def lap_missing(c: int) -> bool:
            seen = max(0, math.floor(self.standing.distance(c, len(trace) - 1)))
            known = compat.to_int((trace.results.get(c) or {}).get("LapsComplete"))
            return (seen if known is None else known) < seen + self._still_racing(trace, c)

        settled = min((places[c] for c in trace.cars if lap_missing(c)), default=math.inf)
        return {c: res for c, res in trace.results.items() if places.get(c, math.inf) < settled}

    def _still_racing(self, trace: Trace, car: int) -> bool:
        """La voiture peut encore finir quand le replay s'arrête : elle roulait il y a moins de STANDING_GAP_S (arrivée au
        stand ou perdue de vue depuis plus longtemps, une sur deux ne repart pas ; 10 s est le délai qui se trompe le
        moins souvent de place, sur 6275 départs simulés dans 13 courses, 28/12). Pas celle qui l'enregistre : c'est
        son départ qui l'arrête. Aucune une fois la session close : iRacing attend la dernière voiture en piste."""
        if car in self.standing.finish_s or car == trace.recorder or (trace.state[-1] or 0) >= STATE_COOLDOWN:
            return False
        recent = range(trace.index_at(trace.t[-1] - STANDING_GAP_S), len(trace))
        return any(trace.dist[car][k] is not None and trace.surface[car][k] != IN_PIT_STALL for k in recent)

    def _final_key(self, trace: Trace, car: int) -> tuple[float, float, float]:
        """Ce qui classe une voiture à l'arrivée : ses tours bouclés, l'instant où elle a bouclé le dernier (plus
        tôt = devant), et à défaut la distance."""
        end = len(trace) - 1
        d = self.standing.distance(car, end)
        if car in self.standing.finish_s:
            return d, -self.standing.clock(car, end), d
        if self._still_racing(trace, car):   # drapeau pas encore sorti : elle fera plus de tours qu'une voiture partie
            return math.floor(d) + 1 if self.checkered_s is not None else math.inf, -math.inf, d
        laps = max(0, math.floor(d))
        done = trace.time_at_dist(car, float(laps)) if laps else None   # même passée pendant une absence
        return laps, -math.inf if done is None else -done, d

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


def start_seen(trace: Trace, start_s: float) -> bool:
    """Le départ est dans le replay : au plus tôt de ce qu'il montre, le peloton est encore sur la ligne."""
    k = trace.index_at(start_s)
    there = [d for c in trace.cars if (d := trace.driven(c, k)) is not None]
    return not there or statistics.median(there) < START_SEEN_LAP


def find_race(trace: Trace) -> Race:
    start = find_start(trace)
    laps = trace.lap_times(trace.player)
    clean = [lt for (_n, _a, _b, lt) in laps if _n > 1] or [lt for (*_x, lt) in laps]
    if clean:
        ref = statistics.median(clean)
    else:
        v = [x for x in trace.speed(trace.player) if x and x > 0]
        ref = 1.0 / statistics.median(v) if v else 90.0

    # un premier relevé qui porte encore l'état de la session d'avant n'est pas un drapeau à damier
    state = [s or 0 for s in trace.state]
    checkered = next((trace.t[k] for k in range(1, len(trace)) if state[k] >= STATE_CHECKERED > state[k - 1]), None)
    total_laps = None
    from_state = any(s is not None for s in trace.state)
    if not from_state:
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
                standing=Standing(trace.t, trace.dist, finish, waiting_in_pits(trace.t, trace.dist, trace.pit, start)),
                start_seen=start_seen(trace, start))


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


def pit_times(trace: Trace, car: int, margin_s: float) -> list[tuple[float, float]]:
    """Quand la voiture est au stand, ou à moins de margin_s d'y entrer ou d'en être sortie : elle y roule à la vitesse
    de son arrêt, qui ne dit rien de sa course."""
    return [(trace.t[a] - margin_s, trace.t[b] + margin_s) for a, b in runs(trace.pit[car], trace.t)]
