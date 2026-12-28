"""Dépassements en piste, faits et subis : quand l'ordre change avec une autre voiture et que le
changement tient. S'il compte vraiment comme un dépassement, c'est `causes.py` qui le dit.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from ..trace import Trace
from .event import Event
from .my_reaction import apply_reaction, my_reaction
from .neighbours import approach_start, gap_s, physical_gap_s
from .race import Race, lap_of
from .settings import Settings
from .slowdowns import fault_windows, in_trouble, incident_window


def detect_overtakes(trace: Trace, race: Race, s: Settings, incidents: dict[int, list[dict]],
                     stopping: dict[int, list[tuple[float, float]]], channels: dict | None = None) -> list[Event]:
    """`stopping` : quand chaque voiture freine pour entrer au stand, ou reprend son rythme en en sortant."""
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
            if t[k] - t[cand[0]] < s.confirm_pass_s:
                continue
            kc = cand[0]
            side, cand = cur, None
            if any(a <= t[kc] <= b for a, b in stopping[me] + stopping[c]):
                continue   # une place prise à une voiture qui s'arrête au stand n'est pas un dépassement en piste
            m = _overtake(trace, race, s, c, kc, gained=(cur == -1), incidents=incidents, mine=mine,
                          channels=channels)
            if m:
                out.append(m)
    return out


def _overtake(trace: Trace, race: Race, s: Settings, c: int, kc: int, gained: bool, incidents,
              mine: list[tuple[float, float]], channels: dict | None = None) -> Event | None:
    me, t = trace.player, trace.t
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
        trouble = next((a for a in incidents.get(c, []) if a["start"] - 4 <= tc <= a["end"] + 4 and in_trouble(a, s)),
                       None)
    else:        # pendant ma faute : de 1 s avant ma perte de contrôle à mon retour au rythme (écart N°15)
        trouble = next((w for w in mine if w[0] - 1.0 <= tc <= w[1]), None)
    if trouble is not None:
        tags.append("opponent_in_trouble" if gained else "during_my_incident")
        score -= 20
    before = race.standing.position(me, trace.index_at(tc - 3))
    after = race.standing.position(me, trace.index_at(tc + 3))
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
            apply_reaction(e, my_reaction(trace, race, s, incidents, c, window, g, channels))
    return e
