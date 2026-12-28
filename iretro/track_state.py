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

TRACK_CHANGE = 0.04   # la piste change : le rythme du peloton bouge de plus de 4 % entre deux moments de la course
WINDOW_S = 45.0       # rythme d'un moment : ce que le peloton roule de 45 s avant à 45 s après, un tour environ
STEP_S = 5.0
MIN_CARS = 3          # au-dessous, une voiture lente passerait pour une piste qui change
TROUBLE = 1.5         # un bout de tour qui prend moitié plus de temps : un accident ou un arrêt au stand, pas l'état de la piste

Mark = tuple[float, int, int, float]   # (instant, voiture, endroit du tour, secondes mises à cet endroit)


class TrackState:
    """Le rythme du peloton tout au long de la course, et les moments où la piste était dans le même état.

    `marks` : les temps des autres voitures, bout de tour par bout de tour (dixièmes, virages…) ; pas la mienne, c'est elle
    qu'on juge, ni le premier tour (départ, peloton), ni ce qui suit l'arrivée, où tout le monde ralentit."""

    def __init__(self, marks: Iterable[Mark], track_change: float = TRACK_CHANGE):
        self.track_change = track_change
        by_place: dict[tuple[int, int], list[tuple[float, float]]] = {}
        for time_s, car, place, seconds in marks:
            by_place.setdefault((car, place), []).append((time_s, seconds))
        self.t, self.pace = _field_pace(by_place, statistics.median)
        self.changed = bool(self.pace) and max(self.pace) / min(self.pace) - 1 > track_change
        if self.changed:   # la pluie tombée à mi-course, le temps médian est celui du sec ici, du mouillé là : le meilleur, non
            self.t, self.pace = _field_pace(by_place, min)
            self.changed = bool(self.pace)   # rien à lire autour des meilleurs temps : un accident ou un drapeau, pas la pluie

    def _at(self, time_s: float) -> float:
        """Le rythme du peloton à cet instant ; inconnu, celui de l'instant connu le plus proche."""
        i = bisect.bisect_left(self.t, time_s)
        near = min((j for j in (i - 1, i) if 0 <= j < len(self.t)), key=lambda j: abs(self.t[j] - time_s))
        return self.pace[near]

    def scale(self, time_s: float, other_s: float) -> float:
        """Ce que vaut à l'instant `time_s` un temps fait à l'instant `other_s` : 1 tant que la piste ne change pas."""
        return self._at(time_s) / self._at(other_s) if self.changed else 1.0

    def alike(self, time_s: float, other_s: float) -> bool:
        """La piste était-elle dans le même état à ces deux instants ?"""
        return abs(self.scale(time_s, other_s) - 1) <= self.track_change


def _field_pace(by_place: dict[tuple[int, int], list[tuple[float, float]]],
                usual: Callable[[Iterable[float]], float]) -> tuple[list[float], list[float]]:
    """Toutes les STEP_S secondes, le temps que met le peloton rapporté à l'habitude (`usual`) de chaque voiture à chaque
    endroit : 1,10 quand les voitures mettent 10 % de plus."""
    paces = []
    for (car, _), times in by_place.items():
        if len(times) >= 2:
            ref = usual(seconds for _, seconds in times)
            paces += [(time_s, car, seconds / ref) for time_s, seconds in times if seconds < TROUBLE * ref]
    paces.sort()
    when = [p[0] for p in paces]
    instants, field = [], []
    for i in range(int((when[-1] - when[0]) / STEP_S) + 1 if when else 0):
        t = when[0] + i * STEP_S
        by_car: dict[int, list[float]] = {}
        for _, car, pace in paces[bisect.bisect_left(when, t - WINDOW_S):bisect.bisect_right(when, t + WINDOW_S)]:
            by_car.setdefault(car, []).append(pace)
        if len(by_car) >= MIN_CARS:
            instants.append(t)
            field.append(statistics.median(statistics.median(xs) for xs in by_car.values()))
    return instants, field
