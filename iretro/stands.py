"""Arrêts aux stands et action à leur sortie.

Brique d'analyse indépendante : elle lit une trace (voir iretro/trace.py) et
renvoie des données simples (dictionnaires), sans rien savoir des moments
forts ni de la vidéo. La détection (iretro/highlights/) en fait des
moments « sortie_stand » ; une future analyse stratégique (places gagnées ou
perdues au stand, déroulé de course) pourra réutiliser les mêmes données.

Pour chaque arrêt d'une voiture pendant la course :
  - entrée et sortie de la voie des stands, durée, tour ;
  - position avant l'entrée et après la sortie, places gagnées ou perdues ;
  - pour mes arrêts, et pour ceux des autres qui ressortent près de moi :
    l'action en sortie, c'est-à-dire une voiture du même tour à moins de
    1 s de moi dans les 30 s qui suivent le retour en piste, avec qui était
    devant au retour, qui l'est à la fin, et l'écart minimum.

Les écarts sont calculés par la fonction ``gap`` fournie par l'appelant
(écart « au chrono », positif si la voiture est devant moi), pour garder une
seule définition de l'écart dans tout le projet.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .trace import Standing, Trace

Gap = Callable[[int, int], "float | None"]  # (voiture, indice d'échantillon) -> écart en s


@dataclass
class StandSettings:
    merge_s: float = 2.0          # deux passages dans la voie des stands à moins de 2 s = un seul arrêt
    window_s: float = 30.0        # on regarde ce qui se passe pendant 30 s après le retour en piste
    close_gap_s: float = 1.0      # écart max pour parler d'action en sortie
    min_close_s: float = 1.5      # temps cumulé minimum à moins de close_gap_s
    settle_s: float = 2.0         # un échange de position doit tenir 2 s
    before_s: float = 3.0         # position relevée 3 s avant l'entrée dans la voie des stands


def pit_spans(trace: Trace, car: int, start_s: float, end_s: float, merge_s: float) -> list[tuple[int, int]]:
    """Plages d'indices (entrée, dernier échantillon dans la voie) pendant la course. Une voiture perdue de vue dans la
    voie des stands n'en est pas sortie : on l'y retrouve au même endroit, sans l'avoir revue en piste."""
    t, pit, dist = trace.t, trace.pit[car], trace.dist[car]
    spans: list[list[int]] = []
    for k in range(len(t)):
        if not pit[k] or dist[k] is None or not (start_s < t[k] < end_s):
            continue
        last = spans[-1][1] if spans else None
        if last is not None and (t[k] - t[last] <= merge_s or dist[k] - dist[last] < 0.5
                                 and not any(trace.on_track(car, j) for j in range(last + 1, k))):
            spans[-1][1] = k
        else:
            spans.append([k, k])
    return [(a, b) for a, b in spans]


def _sign(g: float) -> int:
    return 1 if g > 0 else -1


def exit_action(trace: Trace, gap: Gap, car: int, k_exit: int, end_s: float, s: StandSettings) -> dict | None:
    """Action en sortie de stand de ``car`` (moi ou un autre), vue de ma voiture.

    Renvoie la voiture la plus longtemps à moins de close_gap_s de moi (même
    tour, toutes deux en piste) pendant la fenêtre qui suit le retour en piste,
    ou None s'il ne se passe rien."""
    me, t = trace.player, trace.t
    t_exit = t[k_exit]
    stop = min(t_exit + s.window_s, end_s)
    rivals = [c for c in trace.cars if c != me] if car == me else [car]
    best = None
    for c in rivals:
        samples = []  # (indice, écart)
        for k in range(k_exit, len(t)):
            if t[k] > stop:
                break
            if not (trace.on_track(me, k, filled=True) and trace.on_track(c, k, filled=True)):
                continue
            g = gap(c, k)
            if g is not None and abs(g) <= s.close_gap_s:
                samples.append((k, g))
        if len(samples) < 2:
            continue
        close = sum(min(t[k2] - t[k1], 1.0) for (k1, _), (k2, _) in zip(samples, samples[1:]))
        if close < s.min_close_s:
            continue
        if best is None or close > best[0]:
            best = (close, c, samples)
    if best is None:
        return None
    close, c, samples = best
    k_first, g_first = samples[0]
    k_last, _ = samples[-1]
    # Côté final : ce qui tient settle_s après le dernier instant proche (ou à la fin des données)
    k_end = trace.index_at(t[k_last] + s.settle_s)
    g_end = gap(c, k_end) if trace.on_track(me, k_end, filled=True) and trace.on_track(c, k_end, filled=True) else None
    if g_end is None:
        g_end = samples[-1][1]
    side_first, side_end = _sign(g_first), _sign(g_end)
    exchange = None
    if side_first != side_end:
        exchange = "gagne" if side_end < 0 else "perdu"
    # Instant le plus fort : le croisement s'il y en a un, sinon l'écart minimum
    peak_k, peak_g = min(samples, key=lambda x: abs(x[1]))  # au croisement, l'écart minimum est ~0
    if exchange:
        for (_k1, g1), (k2, g2) in zip(samples, samples[1:]):
            if _sign(g1) != _sign(g2):
                peak_k = k2
                break
    return {
        "car_idx": c,
        "start_s": round(t[k_first], 2), "end_s": round(t[k_last], 2), "peak_s": round(t[peak_k], 2),
        "close_s": round(close, 1), "gap_min_s": round(abs(peak_g), 2), "gap_at_exit_s": round(abs(g_first), 2),
        "ahead_at_exit": side_first > 0,   # l'adversaire était devant moi au retour en piste
        "ahead_at_end": side_end > 0,
        "exchange": exchange,              # "gagne", "perdu" ou None (bataille sans échange)
    }


def pit_stops(trace: Trace, gap: Gap, start_s: float, standing: Standing,
              settings: StandSettings | None = None) -> list[dict]:
    """Tous les arrêts de la course, dans l'ordre chronologique.

    ``standing`` : le classement, avec le passage sous le damier par voiture (les rentrées au stand
    après l'arrivée ne comptent pas). Chaque arrêt a ``exit_action`` (None si
    rien) : pour mes arrêts, toute voiture proche ; pour ceux des autres,
    seulement s'ils ressortent près de moi alors que je suis en piste."""
    s = settings or StandSettings()
    me, t = trace.player, trace.t
    finish_s = standing.finish_s
    out = []
    for c in trace.cars:
        end = finish_s.get(c, t[-1])
        for a, b in pit_spans(trace, c, start_s, end, s.merge_s):
            seen = next((j for j in range(b + 1, len(t)) if trace.valid(c, j)), None)   # perdue de vue à la sortie : plus loin
            back_on_track = seen is not None and trace.on_track(c, seen)
            k_exit = seen if back_on_track else min(b + 1, len(t) - 1)
            d = trace.dist[c][a]
            stop = {
                "car_idx": c,
                "entry_s": round(t[a], 2), "exit_s": round(t[k_exit], 2),
                "duration_s": round(t[k_exit] - t[a], 1),
                "lap": int(d) + 1 if d is not None else None,
                "position_before": standing.position(c, trace.index_at(t[a] - s.before_s)),
                "position_after": None, "places": None, "exit_action": None,
                "retired": not back_on_track,  # n'est pas ressortie (abandon, fin des données)
            }
            if back_on_track:
                after = standing.position(c, trace.index_at(min(t[k_exit] + 5.0, end)))
                stop["position_after"] = after
                if after is not None and stop["position_before"] is not None:
                    stop["places"] = stop["position_before"] - after
                me_end = finish_s.get(me, t[-1])
                if t[k_exit] < me_end and (c == me or trace.on_track(me, k_exit, filled=True)):
                    stop["exit_action"] = exit_action(trace, gap, c, k_exit, min(end, me_end), s)
            out.append(stop)
    out.sort(key=lambda x: x["entry_s"])
    return out
