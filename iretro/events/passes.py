"""Dépassements en piste, faits et subis : quand l'ordre change avec une autre voiture et que le
changement tient. S'il compte vraiment comme un dépassement, c'est `causes.py` qui le dit.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import bisect

from ..trace import Trace
from .event import Event
from .my_reaction import apply_reaction, my_reaction
from .neighbours import approach_start, gap_s, physical_gap_s
from .race import Race, lap_of
from .settings import Settings
from .slowdowns import fault_windows, in_trouble, incident_window


def detect_overtakes(trace: Trace, race: Race, s: Settings, incidents: dict[int, list[dict]],
                     channels: dict | None = None) -> list[Event]:
    me, t = trace.player, trace.t
    out = []
    mine = [w for _k0, w in fault_windows(trace, s, incidents.get(me, []))]
    for c in trace.cars:
        if c == me:
            continue
        side = None      # +1 : c devant moi, -1 : c derrière (côté confirmé)
        cand = None      # (indice du croisement, nouveau côté)
        for k in range(len(t)):
            g = gap_s(trace, race, c, k)
            if g is None or abs(g) > race.ref_lap_s / 2:
                cand = None
                continue
            cur = 1 if g > 0 else -1
            if side is None:
                side = cur
                continue
            if cur == side:
                cand = None
                continue
            if cand is None or cand[1] != cur:
                cand = (k, cur)
            if t[k] - t[cand[0]] < s.confirm_pass_s or not (trace.valid(c, k) and trace.valid(me, k)):
                continue
            kc = cand[0]
            side, cand = cur, None
            m = _overtake(trace, race, s, c, kc, gained=(cur == -1), incidents=incidents, mine=mine,
                          channels=channels)
            if m:
                out.append(m)
    return out


def _seen_around(trace: Trace, c: int, kc: int) -> tuple[int, int]:
    """Le dernier relevé avant un croisement et le premier après où l'on voit les deux voitures : kc - 1 et kc, ou plus
    loin quand l'une est perdue de vue un instant (`Trace.path`)."""
    seen = [k for k in range(len(trace)) if trace.valid(c, k) and trace.valid(trace.player, k)]
    i = bisect.bisect_left(seen, kc)
    return seen[max(0, i - 1)], seen[i]


def _overtake(trace: Trace, race: Race, s: Settings, c: int, kc: int, gained: bool, incidents,
              mine: list[tuple[float, float]], channels: dict | None = None) -> Event | None:
    me, t = trace.player, trace.t
    a, b = _seen_around(trace, c, kc)
    hidden = b - a > 1     # croisement pendant une absence : son instant n'est qu'estimé
    if hidden and not gained:   # j'ai perdu le contrôle pendant ce temps : c'est là que j'ai perdu la place
        fault = next((w for w in mine if w[0] <= t[b] and t[a] <= w[1]), None)
        kc = kc if fault is None else trace.index_at(min(max(t[kc], fault[0]), fault[1]))
    tc = t[kc]
    if not (race.racing(me, tc) and race.racing(c, tc)):
        return None
    # Au moins une des deux voitures au stand autour du croisement : ce n'est pas un dépassement en piste
    k_lo, k_hi = trace.index_at(tc - s.pit_margin_s), trace.index_at(tc + s.pit_margin_s)
    if any(trace.pit[me][k] or trace.pit[c][k] for k in range(k_lo, k_hi + 1)):
        return None
    # Croisement brutal (téléportation, voiture retirée) : écart trop grand juste avant ou après
    for k in (trace.index_at(tc - 1), trace.index_at(tc + 1)):
        g = gap_s(trace, race, c, k)
        if g is None or abs(g) > s.pass_max_gap_s:
            return None
    typ = "overtake" if gained else "overtaken"
    score = 80 if gained else 70
    tags = []
    if gained:   # elle est en perdition (`in_trouble`) quand je la passe, ou l'était à 4 s ou moins
        trouble = next((x for x in incidents.get(c, []) if x["start"] - 4 <= tc <= x["end"] + 4 and in_trouble(x, s)),
                       None)
        if trouble is None and hidden and gap_s(trace, race, c, a) - gap_s(trace, race, c, b) >= s.in_trouble_lost_s:
            trouble = {"a": a, "b": b, "start": t[a], "end": t[b]}   # tout ce temps perdu pendant qu'on ne la voyait pas
    else:        # pendant ma faute : de 1 s avant ma perte de contrôle à mon retour au rythme (écart N°15)
        trouble = next((w for w in mine if w[0] - 1.0 <= tc <= w[1]), None)
    if trouble is not None:
        tags.append("opponent_in_trouble" if gained else "during_my_incident")
        score -= 20
    before = race.standing.position(me, min(a, trace.index_at(tc - 3)))
    after = race.standing.position(me, max(b, trace.index_at(tc + 3)))
    start = tc - 8
    # dépassé sans être pris dans mon propre incident : une défense, dont on veut voir l'approche
    if not gained and "during_my_incident" not in tags:
        start = min(start, approach_start(trace, race, s, c, start) - 1.0)
    e = Event(typ, start, tc + 4, tc, score, lap=lap_of(trace, kc), opponent=c,
              tags=tags, position_before=before, position_after=after)
    if gained and trouble is not None:
        # je passe une voiture en perdition : ma réaction à son incident (règle 1), seulement s'il a
        # commencé devant moi, avant que je la passe (sinon il n'y avait rien à éviter)
        window = incident_window(trace, c, trouble, s)
        g = physical_gap_s(trace, race, c, trace.index_at(window[0]))
        if window[0] < tc and g is not None and g > 0:
            e.incident_window = window
            r = my_reaction(trace, race, s, incidents, c, window, g, channels)
            if r is not None:
                apply_reaction(e, r)
    return e
