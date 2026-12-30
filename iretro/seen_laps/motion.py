"""Le mouvement d'une voiture, tiré de sa trajectoire : vitesse, accélérations, direction."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..other_driver.filters import polynomial
from ..other_driver.recording import DT
from ..other_driver.track import Track
from .path import Path

GRAVITY = 9.81
WINDOW = 17                     # images : un changement d'accélération est vu à un dixième de seconde près


@dataclass(frozen=True)
class Motion:
    """À chaque image."""
    place: np.ndarray           # (images, 2) mètres vers l'est, vers le nord
    speed: np.ndarray           # m/s, le long de la route
    ahead: np.ndarray           # m/s², vers l'avant, à plat
    aside: np.ndarray           # m/s², vers la gauche
    direction: np.ndarray       # radians, depuis l'est
    slope: np.ndarray           # de la route, là où elle est
    camber: np.ndarray
    crest: np.ndarray


def motion(path: Path, track: Track) -> Motion:
    x = path.x
    place = track.at(x, "centre") + track.at(x, "normal") * path.y[:, None]
    velocity, force = polynomial(place, WINDOW, 2, 1, DT), polynomial(place, WINDOW, 3, 2, DT)
    flat = np.hypot(*velocity.T)
    forward = velocity / flat[:, None]
    slope = track.at(x, "slope")
    return Motion(place, flat * np.sqrt(1 + slope ** 2), (force * forward).sum(1), force[:, 1] * forward[:, 0] - force[:, 0] * forward[:, 1],
                  np.unwrap(np.arctan2(velocity[:, 1], velocity[:, 0])), slope, track.at(x, "camber"), track.at(x, "crest"))
