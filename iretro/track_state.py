"""L'état de la piste au fil d'une course : la pluie arrive, ou la piste sèche.

« Mon temps habituel ici » vient de mes autres tours, et ne vaut que si la piste y était dans le même état : la pluie
arrivée aux deux tiers de la course, chaque virage mouillé passait pour raté, chaque voiture proche pour une attaque.

Le peloton le dit, sans rien demander à la météo : sur les 15 premières courses, toutes au sec, son rythme bouge de 2,2 % au
plus entre deux moments d'une course ; une piste mouillée lui coûte environ 10 %. Tant qu'il ne bouge pas de plus de
TRACK_CHANGE, tout se compare. Au-delà, un passage ne se compare qu'à ceux où le peloton roulait au même rythme, chacun
ramené au sien.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import bisect
import statistics
from collections.abc import Callable, Iterable

TRACK_CHANGE = 0.04    # la piste change : le rythme du peloton bouge de plus de 4 % entre deux moments de la course
STEP_S = 5.0
BRIEF_S = 2 * STEP_S
MIN_CARS = 3           # au-dessous, une voiture lente passerait pour une piste qui change
WITNESS_SHARE = 0.75   # une voiture qui n'a pas roulé les trois quarts de la course peut n'avoir connu que le mouillé : elle n'en dit rien
RUNNING_SHARE = 0.6    # à un moment donné, une voiture compte si elle y couvre au moins 60 % d'un tour : ni accident, ni stand

Mark = tuple[float, int, int, float]   # (instant, voiture, endroit du tour, secondes mises à cet endroit)


class TrackState:
    """Le rythme du peloton tout au long de la course, et les moments où la piste était dans le même état.

    `marks` : les temps des autres voitures, bout de tour par bout de tour (dixièmes, virages…) ; pas la mienne, c'est elle
    qu'on juge, ni le premier tour (départ, peloton), ni ce qui suit l'arrivée, où tout le monde ralentit."""

    def __init__(self, marks: Iterable[Mark], track_change: float = TRACK_CHANGE):
        self.track_change = track_change
        cars: dict[int, dict[int, list[tuple[float, float]]]] = {}
        for time_s, car, place, seconds in marks:
            cars.setdefault(car, {}).setdefault(place, []).append((time_s, seconds))
        cars = _witnesses(cars)
        self.t, self.pace = _field_pace(cars, statistics.median)
        self.changed = bool(self.pace) and max(self.pace) / min(self.pace) - 1 > track_change
        if self.changed:   # la pluie tombée à mi-course, le temps médian est celui du sec ici, du mouillé là : le meilleur, non
            self.t, self.pace = _field_pace(cars, min)

    def pace_at(self, time_s: float) -> float:
        """Le rythme du peloton à cet instant (inconnu, celui de l'instant connu le plus proche) : 1,10 quand la même route
        demande 10 % de temps en plus ; 1 tant que la piste ne change pas."""
        if not self.changed:
            return 1.0
        i = bisect.bisect_left(self.t, time_s)
        near = min((j for j in (i - 1, i) if 0 <= j < len(self.t)), key=lambda j: abs(self.t[j] - time_s))
        return self.pace[near]

    def scale(self, time_s: float, other_s: float) -> float:
        """Ce que vaut à l'instant `time_s` un temps fait à l'instant `other_s`."""
        return self.pace_at(time_s) / self.pace_at(other_s)

    def alike(self, time_s: float, other_s: float) -> bool:
        """La piste était-elle dans le même état à ces deux instants ?"""
        return self.same(self.pace_at(time_s), self.pace_at(other_s))

    def same(self, pace: float, other_pace: float) -> bool:
        """Ces deux rythmes du peloton (`pace_at`) sont-ils ceux d'une piste dans le même état ?"""
        return abs(pace / other_pace - 1) <= self.track_change

    def main_periods(self, times_s: Iterable[float], start_s: float, end_s: float) -> list[tuple[float, float]] | None:
        """Entre `start_s` et `end_s`, les périodes où la piste est dans l'état où tombent le plus de ces instants ; None
        tant qu'elle ne change pas. Mesuré sur un tour entier, le rythme n'en sort pas pour de bon en BRIEF_S."""
        paces = sorted(self.pace_at(t) for t in times_s) if self.changed else []
        if not paces:
            return None
        less, more = 1 - self.track_change, 1 + self.track_change
        groups = (paces[bisect.bisect_left(paces, p / more):bisect.bisect_right(paces, p / less)] for p in paces)
        main = statistics.median(max(groups, key=len))   # le milieu du groupe : son bord mêlerait le sec et le mouillé
        edges = [start_s, *((a + b) / 2 for a, b in zip(self.t, self.t[1:])), end_s]
        out: list[tuple[float, float]] = []
        for pace, a, b in zip(self.pace, edges, edges[1:]):
            if less <= main / pace <= more:
                out = [*out[:-1], (out[-1][0], b)] if out and a - out[-1][1] <= BRIEF_S else [*out, (a, b)]
        return out


def _witnesses(cars: dict[int, dict[int, list[tuple[float, float]]]]) -> dict[int, dict[int, list[tuple[float, float]]]]:
    """Les voitures qui ont roulé presque toute la course."""
    seen = {car: [time_s for times in places.values() for time_s, _ in times] for car, places in cars.items()}
    if not seen:
        return {}
    whole = max(map(max, seen.values())) - min(map(min, seen.values()))
    return {car: cars[car] for car, at in seen.items() if max(at) - min(at) >= WITNESS_SHARE * whole}


def _field_pace(cars: dict[int, dict[int, list[tuple[float, float]]]],
                usual: Callable[[Iterable[float]], float]) -> tuple[list[float], list[float]]:
    """Toutes les STEP_S secondes, d'un demi-tour avant à un demi-tour après : le temps que met le peloton, rapporté à
    l'habitude (`usual`) de chaque voiture à chaque endroit ; 1,10 quand les voitures mettent 10 % de plus."""
    paces, laps = [], []
    for car, places in cars.items():
        for times in places.values():
            ref = usual(seconds for _, seconds in times)
            paces += [(time_s, car, seconds / ref) for time_s, seconds in times]
        laps.append(sum(statistics.median(seconds for _, seconds in times) for times in places.values()))
    if len(cars) < MIN_CARS:
        return [], []
    paces.sort()
    when = [p[0] for p in paces]
    half_lap_s, enough = statistics.median(laps) / 2, RUNNING_SHARE * max(map(len, cars.values()))
    instants, field = [], []
    for i in range(int((when[-1] - when[0]) / STEP_S) + 1):
        t = when[0] + i * STEP_S
        by_car: dict[int, list[float]] = {}
        for _, car, pace in paces[bisect.bisect_left(when, t - half_lap_s):bisect.bisect_right(when, t + half_lap_s)]:
            by_car.setdefault(car, []).append(pace)
        running = [statistics.median(xs) for xs in by_car.values() if len(xs) >= enough]
        if len(running) >= MIN_CARS:
            instants.append(t)
            field.append(statistics.median(running))
    return instants, field
