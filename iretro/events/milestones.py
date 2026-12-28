"""Les passages obligés de ma course : départ, sorties des stands, arrivée serrée, et le dernier tour,
qui donne plus d'importance à ce qui s'y passe.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from ..trace import Trace
from .event import Event
from .race import Race, lap_of
from .settings import Settings

# Échange de places en sortie des stands : valeurs de `stands.py` (en français), noms d'events.json
EXCHANGE = {"gagne": "gained", "perdu": "lost"}


def detect_start(trace: Trace, race: Race, s: Settings) -> list[Event]:
    """Mon départ ; aucun quand il n'est pas dans le replay, ou que je n'y étais pas (course rejointe plus tard)."""
    me = trace.player
    end = race.start_s + 25.0
    if not race.start_seen or all(trace.dist[me][k] is None for k in range(trace.index_at(race.start_s), trace.index_at(end) + 1)):
        return []
    lap1 = trace.crossing_time(me, 1.0, after_s=race.start_s)
    if lap1 is not None:
        # jusqu'au premier tiers du premier tour, entre 25 et 40 s
        third = trace.crossing_time(me, 0.35, after_s=race.start_s)
        if third is not None:
            end = min(max(end, third), race.start_s + 40.0)
    grid = race.grid_position(trace, me)
    after = race.standing.position(me, trace.index_at(lap1)) if lap1 else None
    m = Event("start", race.start_s - 5.0, end, race.start_s, 90, lap=1,
              position_before=grid, position_after=after)
    if grid and after:
        m.details["places_first_lap"] = grid - after
        m.score = min(100, 90 + max(0, grid - after) * 2)
    return [m]


def detect_pit_exits(trace: Trace, race: Race, s: Settings, stops: list[dict]) -> list[Event]:
    """Arrêts aux stands : exclus des moments forts, sauf s'il se passe quelque
    chose à la sortie (spec). Une voiture du même tour à moins de 1 s de moi
    après mon retour en piste, ou un adversaire qui ressort de son arrêt juste
    devant ou derrière moi. Les places gagnées ou perdues par l'arrêt sont
    dans les détails ; tous les arrêts, avec ou sans action, sont dans
    « pit_stops » de la sortie."""
    me = trace.player
    out: list[Event] = []
    mine = [st for st in stops if st["car_idx"] == me]
    for st in stops:
        act = st["exit_action"]
        if act is None:
            continue
        own = st["car_idx"] == me
        opp = act["car_idx"]
        if not own and any(m["exit_action"] and m["exit_action"]["car_idx"] == opp
                           and abs(m["exit_s"] - st["exit_s"]) < s.stands.window_s for m in mine):
            continue  # nous sommes ressortis ensemble : déjà couvert par mon propre arrêt
        t_exit = st["exit_s"]
        score = 50 + int(max(0.0, 1 - act["gap_min_s"]) * 15) + int(min(10, act["close_s"] / 3))
        if act["exchange"] == "gagne":
            score += 15
        elif act["exchange"] == "perdu":
            score += 10
        defending = not act["ahead_at_exit"]  # l'adversaire est derrière moi au retour en piste
        start = t_exit - 6.0 if own else act["start_s"] - 6.0
        end = max(act["end_s"], act["peak_s"]) + 4.0
        tags = ["my_stop" if own else "opponent_stop", "defense" if defending else "attack"]
        details = {"gap_at_exit_s": act["gap_at_exit_s"], "min_gap_s": act["gap_min_s"], "close_s": act["close_s"],
                   "exchange": EXCHANGE.get(act["exchange"], act["exchange"]), "stop_s": st["duration_s"], "pit_entry_s": st["entry_s"],
                   "pit_exit_s": t_exit}
        if own:
            details["places_from_stop"] = st["places"]
        k_peak = trace.index_at(act["peak_s"])
        out.append(Event("pit_exit", start, end, act["peak_s"], min(90, score), lap=lap_of(trace, k_peak),
                         opponent=opp, tags=tags, details=details,
                         position_before=st["position_before"] if own else race.standing.position(me, trace.index_at(act["start_s"])),
                         position_after=race.standing.position(me, trace.index_at(end))))
    return out


def detect_finish(trace: Trace, race: Race, s: Settings) -> list[Event]:
    me = trace.player
    tf = race.finish_s.get(me)
    if tf is None:
        return []
    kf = trace.index_at(tf)
    line = round(trace.dist[me][kf]) if trace.dist[me][kf] is not None else None
    if line is None:
        return []
    best = None
    for c in trace.cars:
        if c == me:
            continue
        tc = trace.crossing_time(c, float(line), after_s=tf - 30)
        if tc is None or abs(tc - tf) > s.close_finish_s:
            continue
        if best is None or abs(tc - tf) < abs(best[1] - tf):
            best = (c, tc)
    if best is None:
        return []
    c, tc = best
    gap = abs(tc - tf)
    m = Event("close_finish", tf - 10, tf + 5, tf, int(85 + (s.close_finish_s - gap) * 15), lap=line,
              opponent=c,
              details={"gap_s": round(gap, 3), "ahead": tc > tf},
              position_after=race.standing.position(me, trace.index_at(tf + 1)))
    return [m]


def apply_last_lap(trace: Trace, race: Race, s: Settings, moments: list[Event]) -> None:
    tf = race.finish_s.get(trace.player)
    if tf is None:
        return
    line = trace.dist[trace.player][trace.index_at(tf)]
    lap_start = trace.crossing_time(trace.player, float(round(line) - 1)) if line is not None else None
    if lap_start is None:
        return
    for m in moments:
        if m.type in ("battle", "overtake", "overtaken", "incident", "off_track", "mistake") \
                and m.end_s >= lap_start and m.peak_s <= tf + 1:
            m.tags.append("last_lap")
            m.score = min(100, m.score + s.last_lap_bonus)
