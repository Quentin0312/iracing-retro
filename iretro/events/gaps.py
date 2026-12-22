"""Écarts au chrono entre voitures, pression et attaque ou défense probable, à partir de
positions.json (une distance par voiture et par échantillon) : le contexte de chaque tour.

Déplacé tel quel de `race_view.py` (étape 1 de la centralisation des événements, conception du
20/12/2026). Mots du vocabulaire de la course (spec de l'appli) : je mets la pression, je suis sous
pression, attaque ou défense probable.

Bibliothèque standard seulement : tourne sous Windows et Linux.
"""
from __future__ import annotations

import bisect
from collections.abc import Callable

from ..trace import Reach, Standing

# Les seuils (pression, attaque ou défense) sont dans `settings.Settings`, seule source, écrits dans
# l'objet `settings` d'events.json : les fonctions ci-dessous les reçoivent.


def _round(x, nd=3):
    return None if x is None else round(float(x), nd)


def chrono_gap(t: float, d_lead: float, d_follow: float, ref_lap_s: float,
               lead_time_at: Callable[[float], float | None]) -> float:
    """Écart « au chrono » (positif) entre la voiture de tête, à la distance d_lead, et celle qui suit,
    à d_follow, à l'instant t : temps écoulé depuis que la voiture de tête est passée là où se trouve
    l'autre, comme un chronométrage (une simple différence de distance fausserait l'écart selon que
    l'on est dans une ligne droite ou dans un virage lent). Plus d'un demi-tour d'écart, ou passage
    inconnu : la différence de distance au rythme du tour de référence. `lead_time_at` : l'instant où
    la voiture de tête a atteint une distance (`Reach.time_at`).

    Seule définition de l'écart au chrono du projet : la détection (`neighbours.gap_s`, sur la trace),
    les voisines directes (`NeighbourGaps`, sur positions.json), la part du tour gênée
    (`laps.Proximity`), la vue d'une course (`race_view`) et la caméra (`highlights.GapCameras`, par
    `neighbours.neighbour_gaps`) la reprennent."""
    if d_lead - d_follow > 0.5 or ref_lap_s <= 0:
        return (d_lead - d_follow) * ref_lap_s
    tl = lead_time_at(d_follow)
    return t - tl if tl is not None else (d_lead - d_follow) * ref_lap_s


def chrono_gap_s(reach: dict[int, Reach], t: float, lead: int, d_lead: float, d_follow: float, ref_lap_s: float) -> float:
    """`chrono_gap` d'une voiture de tête désignée par son numéro dans `reach` (positions.json)."""
    return chrono_gap(t, d_lead, d_follow, ref_lap_s, reach[lead].time_at)


def standing_gap_s(standing: Standing, reach: Reach, lead: int, follow: int, k: int, ref_lap_s: float) -> float:
    """`chrono_gap` entre deux voitures du classement (`reach` : celle de tête) ; une fois les deux
    arrivées, l'écart sur la ligne, qui ne bouge plus."""
    return chrono_gap(standing.clock(follow, k), standing.distance(lead, k), standing.distance(follow, k),
                      ref_lap_s, reach.time_at)


class NeighbourGaps:
    """Écart au chrono avec la voiture juste devant et juste derrière une voiture donnée, à chaque
    échantillon de positions.json (voisines par la distance parcourue, pour n'importe quelle voiture : sert à la
    pression pendant les tours ; la place et les voisines au classement : `trace.Standing`)."""

    def __init__(self, positions: dict, car: int, ref_lap_s: float):
        t = positions.get("t") or []
        cars = {int(k): v.get("distance") or [] for k, v in (positions.get("voitures") or {}).items()}
        self.t, self.ahead, self.behind = t, [], []
        self.ahead_car: list[int | None] = []    # la voiture juste devant, juste derrière, à chaque échantillon
        self.behind_car: list[int | None] = []
        if car not in cars:
            self.t = []
            return
        reach = {c: Reach(t, d) for c, d in cars.items()}
        mine = cars[car]
        for k, tk in enumerate(t):
            dm = mine[k] if k < len(mine) else None
            if dm is None:
                self.ahead.append(None)
                self.behind.append(None)
                self.ahead_car.append(None)
                self.behind_car.append(None)
                continue
            here = {c: d[k] for c, d in cars.items() if c != car and k < len(d) and d[k] is not None}
            front = [c for c, v in here.items() if v > dm]
            back = [c for c, v in here.items() if v < dm]
            a = min(front, key=lambda c: here[c], default=None)
            b = max(back, key=lambda c: here[c], default=None)
            self.ahead.append(None if a is None else chrono_gap_s(reach, tk, a, here[a], dm, ref_lap_s))
            self.behind.append(None if b is None else chrono_gap_s(reach, tk, car, dm, here[b], ref_lap_s))
            self.ahead_car.append(a)
            self.behind_car.append(b)

    def _span(self, start: float, end: float) -> range:
        return range(bisect.bisect_left(self.t, start), bisect.bisect_right(self.t, end))

    def shares(self, start: float | None, end: float | None, gap: float) -> tuple[float | None, float | None]:
        """Part du temps entre start et end avec une voiture à moins de `gap` devant, puis derrière."""
        if start is None or end is None:
            return None, None
        ks = [k for k in self._span(start, end) if self.ahead[k] is not None or self.behind[k] is not None]
        if not ks:
            return None, None
        close = lambda xs: round(sum(1 for k in ks if xs[k] is not None and xs[k] < gap) / len(ks), 2)  # noqa: E731
        return close(self.ahead), close(self.behind)

    def closest(self, start: float, end: float) -> tuple[float | None, float | None]:
        """Plus petit écart devant, puis derrière, entre start et end."""
        (a, _), (b, _) = self.closest_cars(start, end)
        return a, b

    def closest_cars(self, start: float, end: float) -> tuple[tuple[float | None, int | None], tuple[float | None, int | None]]:
        """Plus petit écart devant, puis derrière, entre start et end, avec la voiture concernée."""
        ks = list(self._span(start, end))
        a = [(self.ahead[k], self.ahead_car[k]) for k in ks if self.ahead[k] is not None]
        b = [(self.behind[k], self.behind_car[k]) for k in ks if self.behind[k] is not None]
        first = lambda xs: min(xs, key=lambda x: x[0]) if xs else (None, None)  # noqa: E731
        return first(a), first(b)


def contested_moments(analyse: dict | None, gaps: NeighbourGaps, gap_s: float, loss_s: float,
                      explained: list[tuple[float, float]] = ()) -> list[dict]:
    """Attaque ou défense probable, virage par virage : un virage où je perds au moins
    loss_s face à mon temps médian, avec une voiture à moins de gap_s devant
    (attaque) ou derrière (défense). Approché seulement (spec, « Ce que les données permettent ») :
    une erreur ou l'aspiration laissent la même trace ; la télémétrie le précisera. Un virage qui
    chevauche un moment de `explained` (erreur, incident évité…) n'en est pas : ce moment explique
    le temps perdu. Chaque moment : tour, virage, début et fin du passage, temps perdu, côté et
    voiture la plus proche, écart."""
    if not analyse:
        return []
    median = {v["virage"]: v.get("median_s") for v in analyse.get("virages") or []}
    out: list[dict] = []
    for p in analyse.get("passages") or []:
        ref = median.get(p["virage"])
        if not p.get("propre") or ref is None or p.get("temps_s") is None or p.get("debut_s") is None:
            continue
        cost = p["temps_s"] - ref
        if cost < loss_s or any(a <= p["fin_s"] and b >= p["debut_s"] for a, b in explained):
            continue
        (ga, ca), (gb, cb) = gaps.closest_cars(p["debut_s"], p["fin_s"])
        near = [(g, side, c) for g, side, c in ((ga, "ahead", ca), (gb, "behind", cb)) if g is not None and g < gap_s]
        if near:
            g, side, c = min(near, key=lambda x: x[0])
            out.append({"lap": p["tour"], "corner": p["virage"], "start_s": p["debut_s"], "end_s": p["fin_s"],
                        "cost_s": _round(cost), "close_car": side, "car_idx": c, "gap_s": _round(g)})
    return out


def lap_context(laps: list[dict], gaps: NeighbourGaps, gap_s: float, share: float) -> None:
    """Part de chaque tour où je mets la pression (voiture devant à moins de gap_s) et où je suis
    sous pression (voiture derrière à moins de gap_s), et si le tour porte la bande (au moins `share`)."""
    for lap in laps:
        ahead, behind = gaps.shares(lap["start_s"], lap["end_s"], gap_s)
        lap["pressing_share"], lap["pressed_share"] = ahead, behind
        lap["pressing"] = ahead is not None and ahead >= share
        lap["pressed"] = behind is not None and behind >= share
