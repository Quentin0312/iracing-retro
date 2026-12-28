"""Incidents des autres voitures devant moi, et ma réaction à chacun (`my_reaction.py`).

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from ..trace import Trace
from .event import Event
from .my_reaction import apply_reaction, my_reaction
from .neighbours import physical_gap_s
from .race import Race, lap_of, pit_times
from .settings import Settings
from .slowdowns import in_trouble, incident_window


def detect_avoided(trace: Trace, race: Race, s: Settings, incidents: dict[int, list[dict]],
                   channels: dict | None = None) -> list[Event]:
    """Incident d'une voiture jusqu'à avoided_max_gap_s devant moi, où je ne suis pas pris, vu à sa perte
    de vitesse. Un marqueur du replay seul n'en crée pas : il double un incident déjà vu, ou ne coûte
    presque rien à cette voiture (mesuré le 22/12). Ma
    réaction y est mesurée (règle 1) : sans réaction, events.json l'écrit `nearby_incident`. À mon stand ou tout
    près, elle ne se mesure pas : garé après un abandon, je « réagissais » à toute la course."""
    me, t = trace.player, trace.t
    mine = incidents.get(me, [])
    stops = pit_times(trace, me, s.pit_margin_s)
    out = []
    for c in trace.cars:
        if c == me:
            continue
        for inc in incidents.get(c, []):
            if not in_trouble(inc, s):
                continue
            k = inc["a"]
            g = physical_gap_s(trace, race, c, k)
            if g is None or not (0 < g <= s.avoided_max_gap_s) or not race.racing(me, t[k]):
                continue
            if any(a <= t[k] + 8 and b >= t[k] for a, b in stops):
                continue  # à mon stand ou tout près, ma vitesse est celle de l'arrêt, pas une réaction
            if any(m["start"] - 2 <= t[k] <= m["end"] + 2 or t[k] <= m["start"] <= t[k] + 8 for m in mine):
                continue  # j'ai été pris dedans : déjà couvert par mon propre incident
            score = int(55 + (s.avoided_max_gap_s - g) * 8)
            window = incident_window(trace, c, inc, s)
            e = Event("avoidance", t[k] - 4, t[k] + 8, t[k], score, lap=lap_of(trace, k), opponent=c,
                      details={"gap_s": round(g, 2), "opponent_time_lost_s": inc["time_lost_s"]},
                      incident_window=window)
            apply_reaction(e, my_reaction(trace, race, s, incidents, c, window, g, channels))
            out.append(e)
    return out
