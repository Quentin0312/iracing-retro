"""Mes retours sur un circuit : toutes mes semaines au même endroit, avec la même voiture, réunies.

Le bilan est celui d'une semaine (`bilan`), sur les courses de toutes mes visites. S'y ajoutent les visites
elles-mêmes et, dans chaque virage, ce qui a changé entre l'avant-dernière et la dernière. Rien n'est écrit :
`iretro.week_view` le demande à l'ouverture de la page (docs/api.md).
"""
from __future__ import annotations

import math
import statistics
from pathlib import Path

from .. import weather
from ..season import season_week
from ..values import rounded
from .document import bilan
from .donnees import CourseSemaine, lire_course, reference_virages, summaries_by_week, visits_by_combo

MIN_PASSAGES = 3      # passages propres de chaque côté : au-dessous, une médiane ne dit rien
MIN_CHANGE_S = 0.1    # comme la couleur d'un virage dans La semaine
# Un changement ne compte que s'il dépasse le hasard : 2,6 fois l'erreur type de la différence des médianes (99 %).
# Mesuré le 28/12/2026 sur des visites tirées au hasard dans une même semaine, où rien n'a changé (10 courses
# d'Oulton Park, 5 du Red Bull Ring, 1 à 5 courses par visite) : 3 à 8 % des virages le dépassent, contre 23 à 79 %
# avec 0,1 s seul.
NOISE_FACTOR = 2.6


def _median_error(times: list[float]) -> float:
    """L'erreur type d'une médiane, tirée de l'écart interquartile : un passage raté ne la gonfle pas."""
    low, _, high = statistics.quantiles(times, n=4)
    return 1.253 * (high - low) / 1.349 / math.sqrt(len(times))


def _dry(races: list[CourseSemaine]) -> set[str]:
    """Les courses courues au sec : sous la pluie, un virage se passe bien plus lentement, et ça ne dit rien de moi."""
    return {c.id for c in races if not (weather.of_course(c.manifeste) or {}).get("rain_pct")}


def since_last(passages: dict[str, list[dict]], before: list[CourseSemaine], last: list[CourseSemaine]) -> dict[str, dict]:
    """Dans chaque virage, mon passage médian de la dernière visite moins celui de la visite d'avant (passages propres,
    au sec ; négatif : je vais plus vite), et `sure` : le changement dépasse le hasard. Un virage sans assez de
    passages d'un des deux côtés n'y est pas."""
    races = _dry(before), _dry(last)
    out = {}
    for corner, every in passages.items():
        was, now = ([p["temps_s"] for p in every if p["propre"] and p["course"] in ids] for ids in races)
        if min(len(was), len(now)) < MIN_PASSAGES:
            continue
        gap = statistics.median(now) - statistics.median(was)
        noise = NOISE_FACTOR * math.hypot(_median_error(was), _median_error(now))
        out[corner] = {"gap_s": rounded(gap), "sure": abs(gap) >= max(MIN_CHANGE_S, noise)}
    return out


def gather(root: Path, combo: str) -> dict | None:
    """Toutes mes visites d'un circuit avec une voiture (`combo`, « circuit-voiture ») : `week`, leur bilan commun, et
    `visits` ; None si je n'y suis pas revenu."""
    root = Path(root)
    summaries = visits_by_combo(summaries_by_week(root)).get(combo) or []
    read = [[lire_course(root / "courses" / race.folder) for race in races] for races in summaries]
    visits = [found for races in read if (found := [race for race in races if race is not None])]
    if len(visits) < 2:
        return None
    races = [race for visit in visits for race in visit]
    reference, path = reference_virages(root, (races[-1].manifeste.get("circuit") or {}).get("id"))
    week = bilan(combo, races, reference, path.relative_to(root).as_posix())
    return {"week": week, "visits": {
        "weeks": [{"season_week": season_week(visit[-1].date, (visit[-1].manifeste.get("cles") or {}).get("week_end")),
                   "races": [race.id for race in visit]} for visit in visits],
        "since_last": since_last(week["passages"], visits[-2], visits[-1])}}
