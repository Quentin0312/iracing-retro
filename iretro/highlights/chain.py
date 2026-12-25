"""Choc en chaîne : une voiture en pousse une autre contre la mienne (course du 24/12 au Red Bull Ring).

La trace ne donne que la place des voitures le long de la piste : la poussée se lit à une troisième voiture
arrivée à une longueur derrière celle qui me touche, elle-même derrière moi, avant que je perde ma vitesse.
Seule la caméra en dépend : aucun événement n'est détecté ni requalifié ici."""
from __future__ import annotations

from ..events import Race, apart_m
from ..trace import Trace
from .moment import Moment
from .settings import Settings


def push_time(trace: Trace, race: Race, m: Moment, s: Settings) -> float | None:
    """L'instant où une troisième voiture arrive sur celle qui me touche par l'arrière ; None sans elle."""
    if m.opponent is None:
        return None
    others = [c for c in trace.cars if c not in (trace.player, m.opponent)]
    for k in range(trace.index_at(m.start_s), trace.index_at(m.peak_s) + 1):
        hitter = apart_m(trace, race, m.opponent, k)
        if hitter is None or hitter >= 0:
            continue
        for c in others:
            pusher = apart_m(trace, race, c, k) if trace.on_track(c, k) else None
            if pusher is not None and 0 < hitter - pusher <= s.chain_push_m:
                return trace.t[k]
    return None


def film_chain_contacts(moments: list[Moment], trace: Trace, race: Race, s: Settings) -> None:
    """Les contacts en chaîne filmés en vue d'hélicoptère, dès chain_lead_s avant la poussée (en place)."""
    for m in moments:
        if m.type != "incident" or m.situation != "contact":
            continue
        push = push_time(trace, race, m, s)
        if push is not None:
            m.start_s = max(trace.t[0], min(m.start_s, push - s.chain_lead_s))
            m.film_as("chain_contact")
