"""Ce qui se vérifie d'un tour lu, sans connaître la vérité : c'est le seul contrôle possible pour un autre pilote.

L'image et le SDK disent tous deux où en est la voiture sur le tour, sans se connaître. L'instant qu'ils donnent ensemble à chaque
image du film doit avancer d'un pas régulier, au retard du film près. Une autre voiture suivie, un tour posé au mauvais endroit
ou une caméra mal tournée se voient là.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..other_driver.recording import RATE
from ..other_driver.track import G, Track
from .film import Film
from .knowledge import RARELY, CarReferences, load
from .path import Path
from .place import Placed
from .reading import Drive, lap_times

NOT_LAID = 0.15                     # part des images qui ne se posent pas sur mon tour (4 à 6 % sur les miens)
UNEVEN = 0.6                        # images : écart d'un instant à un film régulier, que 95 % des images ne passent pas
HIDDEN_M = 80.0                     # plus long bout de piste sans voir la voiture
TIME_S = 0.02                       # temps au tour lu contre temps officiel
GRIP = 1.25                         # adhérence, pour 1 atteint par moi avec la même voiture


@dataclass(frozen=True)
class Check:
    name: str
    value: float
    limit: float

    @property
    def passed(self) -> bool:
        return self.value <= self.limit


def uneven(placed: Placed, film: Film) -> float:
    """De combien d'images l'instant lu s'écarte de celui d'un film régulier : ce que 95 % des images ne dépassent pas."""
    late = (placed.time - placed.under.frame - film.offset)[placed.seen]
    return float(np.quantile(np.abs(late - np.median(late)), 0.95))


def longest_hidden(path: Path) -> float:
    """Le plus long bout de piste, en mètres, où la voiture n'est pas vue."""
    edges = np.flatnonzero(np.diff(np.concatenate([[False], path.hidden, [False]]).astype(int)))
    last = len(path.x) - 1
    return max((float(path.x[min(b, last)] - path.x[max(a - 1, 0)]) for a, b in zip(edges[::2], edges[1::2])), default=0.0)


def check(placed: Placed, film: Film, drive: Drive, track: Track, car: CarReferences, official_s: float | None) -> list[Check]:
    """Un tour qui rate un de ces contrôles ne se montre pas."""
    grip = np.hypot(drive.motion.aside, drive.motion.ahead) / G / load(car.measured, drive.motion.speed)
    begins, ends = lap_times(drive.path, track)
    found = [Check("images qui ne se posent pas sur mon tour", 1 - placed.laid, NOT_LAID),
             Check("instants irréguliers (images)", uneven(placed, film), UNEVEN),
             Check("plus long passage caché (m)", longest_hidden(drive.path), HIDDEN_M),
             Check("part du tour au-delà de l'adhérence connue", float((grip > GRIP * car.grip).mean()), RARELY)]
    if official_s:
        found.append(Check("temps lu contre officiel (s)", abs((ends - begins) / RATE - official_s), TIME_S))
    return found
