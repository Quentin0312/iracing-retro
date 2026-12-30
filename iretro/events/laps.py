"""Mes tours vus par la circulation autour de moi : pression, part du tour gênée, air libre.

Décision de Quentin du 20/12/2026 (conception de la brique, « Tour propre et régularité ») : deux
notions séparées. Le tour propre est le verdict d'iRacing (course.json) ; le **tour à l'air libre**
est un tour sans aucune voiture à moins de 1 s, ni devant ni derrière, hors stand et tour 1. Chaque
page choisit celle qui lui sert.

- `pressing_share`, `pressed_share` : part du tour où je mets la pression (voisine directe devant à
  moins de 1 s) et où je suis sous pression (derrière) ; `pressing`, `pressed` : au moins la moitié
  du tour (règle de `gaps.lap_context`, celle de la vue d'une course, reprise telle quelle).
- `disturbed_share` : part du tour où une voiture, quelle qu'elle soit (un attardé, un pilote qui a
  déjà fini aussi), roule à moins de 1 s de moi en piste, devant ou derrière (écart au chrono).
- `clear_air` : aucune voiture à moins de 1 s de tout le tour ; `null` au tour 1 et pour un tour
  avec passage au stand, où la question ne se pose pas.

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from ..trace import Trace
from .gaps import NeighbourGaps, chrono_gap, lap_context


MAX_HOLE_S = 5.0   # trou de données toléré dans un tour (quelques échantillons manquants)


def _hole_s(trace: Trace, car: int, k0: int, k1: int) -> float:
    """Plus long trou de données (distance inconnue) d'une voiture entre deux échantillons."""
    longest, last = 0.0, None
    for k in range(k0, k1 + 1):
        if trace.dist[car][k] is not None:
            if last is not None:
                longest = max(longest, trace.t[k] - trace.t[last])
            last = k
    return longest


def my_laps(trace: Trace, race) -> list[dict]:
    """Mes tours complets dans le replay, du départ à l'arrivée : numéro, début, fin, stand, tour du
    départ. Un tour dont un passage de ligne manque (trace commencée en cours de course) ou qui a un
    trou de données n'est pas donné : ce ne serait pas un tour complet."""
    me = trace.player
    end = race.player_end(trace)
    last = max((x for x in trace.dist[me] if x is not None), default=0.0)
    out: list[dict] = []
    start: float | None = race.start_s if race.start_seen else None
    for n in range(1, int(last) + 1):
        t1 = trace.time_at_dist(me, float(n))
        if t1 is None:
            start = None          # passage de ligne inconnu : le tour suivant n'a pas de début
            continue
        if start is None:
            start = t1
            continue
        if t1 <= start:
            continue              # ligne franchie avant le départ (départ lancé) : le tour du départ suit
        if t1 > end + 1.0:
            break
        k0, k1 = trace.index_at(start), trace.index_at(t1)
        if _hole_s(trace, me, k0, k1) > MAX_HOLE_S:
            start = t1            # trou dans les données pendant le tour : pas un tour complet
            continue
        out.append({"n": n, "start_s": start, "end_s": t1,
                    "pit": any(trace.pit[me][k] for k in range(k0, k1 + 1)),
                    "first_lap": not out and start == race.start_s})
        start = t1
    return out


class Proximity:
    """Écart au chrono (`gaps.chrono_gap`) avec chaque autre voiture en piste, tours d'avance ignorés : un attardé ou un
    leader qui a déjà fini et fait son tour de décélération gênent autant qu'un rival."""

    def __init__(self, trace: Trace):
        self.trace = trace

    def near(self, k: int, gap_s: float, ref_lap_s: float) -> bool:
        """Une autre voiture en piste à moins de gap_s de moi à l'échantillon k."""
        tr, me = self.trace, self.trace.player
        dm, tk = tr.path(me)[k], tr.t[k]
        if dm is None:
            return False
        for c in tr.cars:
            dc = tr.path(c)[k]
            if c == me or not tr.on_track(c, k, filled=True):
                continue
            ahead = (dc - dm) % 1.0          # elle est devant moi de « ahead » tour en piste…
            behind = 1.0 - ahead             # … ou derrière de « behind »
            if min(ahead, behind) * ref_lap_s > 2 * gap_s:
                continue                     # loin même au rythme moyen : pas la peine de chronométrer
            if ahead <= behind:              # elle mène : temps depuis qu'elle est passée là où je suis
                gap = chrono_gap(tk, dc, dc - ahead, ref_lap_s, tr.reach(c, filled=True).time_at)
            else:                            # je mène : temps depuis que je suis passé là où elle est
                gap = chrono_gap(tk, dm, dm - behind, ref_lap_s, tr.reach(me, filled=True).time_at)
            if gap < gap_s:
                return True
        return False


def disturbed(trace: Trace, proximity: Proximity, start_s: float, end_s: float, gap_s: float,
              ref_lap_s: float) -> tuple[int, int]:
    """(échantillons où une autre voiture roule à moins de gap_s de moi, échantillons du tour)."""
    me = trace.player
    ks = [k for k in range(trace.index_at(start_s), trace.index_at(end_s) + 1) if trace.dist[me][k] is not None]
    return sum(1 for k in ks if proximity.near(k, gap_s, ref_lap_s)), len(ks)


def laps_context(trace: Trace, race, gaps: NeighbourGaps, s) -> list[dict]:
    """Chaque tour avec sa pression, sa part gênée et s'il s'est fait à l'air libre ; `s` : les
    réglages de la détection (`settings.Settings`)."""
    laps = my_laps(trace, race)
    lap_context(laps, gaps, s.pressure_gap_s, s.pressure_share)
    clear_gap_s = s.clear_air_gap_s
    proximity = Proximity(trace)
    for lap in laps:
        near, total = disturbed(trace, proximity, lap["start_s"], lap["end_s"], clear_gap_s, race.ref_lap_s)
        lap["disturbed_share"] = round(near / total, 2) if total else None
        # air libre : aucun échantillon gêné (pas la part arrondie, qui cacherait un passage bref)
        lap["clear_air"] = None if lap["first_lap"] or lap["pit"] or not total else near == 0
        lap["start_s"], lap["end_s"] = round(lap["start_s"], 2), round(lap["end_s"], 2)
    return laps
