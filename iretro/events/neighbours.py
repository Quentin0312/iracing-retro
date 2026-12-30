"""Où sont les autres voitures par rapport à la mienne, à chaque instant de la trace : écart au chrono,
écart et distance en piste, ma voisine directe devant et derrière, et l'approche d'une voiture qui
revient sur moi. Le calcul de l'écart au chrono lui-même est dans `gaps.py`.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from ..trace import Trace
from .gaps import NeighbourGaps, chrono_gap
from .race import Race
from .settings import Settings

# Vitesse moyenne sur un tour quand le replay ne donne pas la longueur du circuit (≈ 145 km/h)
FALLBACK_SPEED_MS = 40.0


def gap_s(trace: Trace, race: Race, car: int, k: int) -> float | None:
    """Écart au chrono en secondes (`gaps.chrono_gap`), positif si car est devant moi (même tour de course)."""
    a, b = trace.path(car)[k], trace.path(trace.player)[k]
    if a is None or b is None:
        return None
    lead, d_lead, d_follow = (car, a, b) if a >= b else (trace.player, b, a)
    g = chrono_gap(trace.t[k], d_lead, d_follow, race.ref_lap_s, trace.reach(lead, filled=True).time_at)
    return g if a >= b else -g


def _ahead_laps(a: float | None, b: float | None) -> float | None:
    """De combien `a` est devant `b` sur la piste, en tours (de -0,5 à 0,5), tours d'avance ignorés."""
    if a is None or b is None:
        return None
    rel = (a - b) % 1.0
    return rel - 1.0 if rel > 0.5 else rel


def physical_gap_s(trace: Trace, race: Race, car: int, k: int) -> float | None:
    """Écart physique en piste (tours d'avance ignorés), positif si car est devant."""
    rel = _ahead_laps(trace.path(car)[k], trace.path(trace.player)[k])
    return None if rel is None else rel * race.ref_lap_s


def lap_length_m(trace: Trace, race: Race) -> float:
    """Longueur du tour ; sans elle dans le replay : au rythme moyen de FALLBACK_SPEED_MS."""
    return trace.lap_length_m or race.ref_lap_s * FALLBACK_SPEED_MS


def apart_m(trace: Trace, race: Race, car: int, k: int) -> float | None:
    """Distance en piste entre ma voiture et `car`, en mètres (tours d'avance ignorés), positive si elle
    est devant."""
    rel = _ahead_laps(trace.dist[car][k], trace.dist[trace.player][k])
    return None if rel is None else rel * lap_length_m(trace, race)


def neighbour_gaps(trace: Trace, race: Race, start_s: float) -> dict[int, list[float | None]]:
    """Écart avec chaque voiture, gardé seulement quand elle est ma voisine directe.

    À chaque instant, seules la voiture juste devant moi et celle juste
    derrière (dans l'ordre de la course, au même tour ou non) gardent leur
    écart ; les autres valent None. Dans un peloton, la voiture deux places
    devant peut être à moins de 1 s sans que je lutte avec elle : je suis en
    bataille avec la voiture qui me précède ou me suit, pas avec tout le train
    (spec de l'appli, Vocabulaire de la course : pression, bataille)."""
    me, t = trace.player, trace.t
    out: dict[int, list[float | None]] = {c: [None] * len(t) for c in trace.cars if c != me}
    for k in range(len(t)):
        if t[k] < start_s or not trace.on_track(me, k, filled=True) or not race.racing(me, t[k]):
            continue
        ahead: tuple[int, float] | None = None
        behind: tuple[int, float] | None = None
        for c in out:
            if not trace.on_track(c, k, filled=True) or not race.racing(c, t[k]):
                continue
            g = gap_s(trace, race, c, k)
            if g is None:
                continue
            if g >= 0 and (ahead is None or g < ahead[1]):
                ahead = (c, g)
            elif g < 0 and (behind is None or g > behind[1]):
                behind = (c, g)
        for n in (ahead, behind):
            if n is not None:
                out[n[0]][k] = n[1]
    return out


def racing_gaps(trace: Trace, race: Race) -> NeighbourGaps:
    """Écart au chrono avec ma voisine directe devant et derrière, à chaque échantillon : les autres
    voitures seulement quand elles sont en piste et en course (comme `neighbour_gaps`) ; une voiture
    qui entre au stand ou a fini n'est ni attaquée, ni défendue, ni ne met la pression."""
    me, t = trace.player, trace.t
    racing = {c: [d if c == me or (trace.on_track(c, k, filled=True) and race.racing(c, t[k])) else None
                  for k, d in enumerate(trace.path(c))] for c in trace.cars}
    return NeighbourGaps({"t": t, "voitures": {c: {"distance": racing[c]} for c in trace.cars}}, me, race.ref_lap_s)


def approach_start(trace: Trace, race: Race, s: Settings, car: int, time_s: float) -> float:
    """Début de l'approche d'une voiture qui revient sur moi par derrière.

    En remontant le temps depuis time_s, tant que la voiture est derrière moi à
    moins de approach_gap_s, au plus approach_extra_s plus tôt : on voit d'où vient
    son élan (mon erreur dans le virage d'avant, par exemple)."""
    k = trace.index_at(time_s)
    k_min = trace.index_at(max(race.start_s, time_s - s.approach_extra_s))
    first = k + 1
    while k >= k_min:
        g = gap_s(trace, race, car, k)
        if g is None or not -s.approach_gap_s <= g < 0:
            break
        first = k
        k -= 1
    return min(time_s, trace.t[first]) if first < len(trace.t) else time_s
