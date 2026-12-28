"""Ma réaction face à l'incident d'une autre voiture (règle 1), que je l'évite ou que je la dépasse :
quand la mesurer, et où l'écrire dans l'événement. La mesure elle-même est dans `reaction.py`.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from ..trace import Trace
from . import reaction
from .event import Event
from .neighbours import physical_gap_s
from .race import Race, pit_times
from .settings import Settings


def my_reaction(trace: Trace, race: Race, s: Settings, incidents: dict[int, list[dict]], car: int,
                window: tuple[float, float], gap: float, channels: dict | None) -> reaction.Reaction | None:
    """Ce que j'ai fait face à l'incident de `car` (`window` : de sa perte de contrôle à son retour au
    rythme), `gap` secondes devant moi : mesuré jusqu'à reaction_window_s après être arrivé là où elle a
    perdu le contrôle, et au moins jusqu'à ce que je la passe. Elle roule encore après l'avoir perdu :
    je peux ne la rejoindre, et ne freiner, que plus loin.

    À mon stand ou tout près, ma vitesse est celle de l'arrêt : la mesure s'y arrête, ou en part. None quand il la
    cache : je suis au stand au moment de passer cette voiture, ou d'arriver là où elle a perdu le contrôle."""
    me = trace.player
    there = window[0] + max(0.0, gap)
    since, until = window[0], there + s.reaction_window_s
    passed = passing_s(trace, race, car, window)
    if passed is not None:
        there, until = passed, max(until, passed)
    stops = pit_times(trace, me, s.pit_margin_s)
    if any(a <= there <= b for a, b in stops):
        return None
    since = max([since] + [b for _, b in stops if b < there])
    until = min([until] + [a for a, _ in stops if a > there])
    excluded = [(x["start"] - 2.0, x["end"] + 2.0) for x in incidents.get(me, [])] + stops
    return reaction.measure(trace, me, since, until, excluded, race.player_end(trace), s, channels, race.track)


def passing_s(trace: Trace, race: Race, car: int, window: tuple[float, float]) -> float | None:
    """Instant où je passe une voiture pendant son incident (`window`), tours d'avance ignorés ; None
    si elle repart devant moi."""
    ahead = False
    for k in range(trace.index_at(window[0]), trace.index_at(window[1]) + 1):
        g = physical_gap_s(trace, race, car, k)
        if g is None:
            continue
        if ahead and -race.ref_lap_s / 4 < g <= 0:   # pas le demi-tour d'écart, où le signe s'inverse aussi
            return trace.t[k]
        ahead = g > 0
    return None


def apply_reaction(e: Event, r: reaction.Reaction) -> None:
    e.my_reaction, e.cost_s, e.evidence, e.sources = r.my_reaction, r.cost_s, r.evidence, r.sources
