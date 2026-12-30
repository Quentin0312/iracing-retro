"""La voiture vue à la verticale. Une caméra l'accompagne 60 m au-dessus d'elle, l'image toujours orientée comme le circuit : la
voiture reste au centre et y tourne avec son cap, le sol défile dessous.

Redressées toutes dans le même sens, ces images donnent son portrait. Ce qui est à elle ne bouge pas d'une image à la suivante ;
le sol, lui, défile, même dans son ombre. C'est ce qui les sépare, quelle que soit la voiture et sa couleur.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from .film import Film, threes

PX_PER_M = 150.0
LONG_M, WIDE_M = 6.0, 3.0       # assez pour toute voiture d'iRacing
SAMPLES = 60                    # moments du tour : trois images qui se suivent à chacun
GRAIN_M, SMOOTH_M = 0.033, 0.04     # le grain du sol, qui trahit son défilement ; ce qu'on lisse pour le lire
STILL = 0.42                    # à elle : tremble moins que cette part du sol
SMALL_PART = 0.01               # un morceau détaché (une roue) compte s'il fait au moins cette part du plus grand


@dataclass(frozen=True)
class Picture:
    """Le portrait d'une voiture, nez à droite, le point qu'accompagne la caméra au centre."""
    image: np.ndarray           # (hauteur, largeur, 3)
    solid: np.ndarray           # ce qui est à elle
    px_per_m: float

    @property
    def size_m(self) -> tuple[float, float]:
        """Longueur et largeur."""
        rows, columns = np.nonzero(self.solid)
        return (np.ptp(columns) + 1) / self.px_per_m, (np.ptp(rows) + 1) / self.px_per_m


def upright(image: np.ndarray, u: float, v: float, angle: float, width: int, height: int, scale: float = 1.0) -> np.ndarray:
    """La découpe centrée en (u, v) où la voiture, tournée de `angle` dans l'image, pointe à droite. `scale` : pixels de l'image
    par pixel de la découpe."""
    c, s = math.cos(angle) * scale, math.sin(angle) * scale
    x, y = (width - 1) / 2, (height - 1) / 2
    turn = np.array([[c, -s, u - c * x + s * y], [s, c, v - s * x - c * y]])
    return cv2.warpAffine(image, turn, (width, height), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


def _grain(cut: np.ndarray) -> np.ndarray:
    grey = cv2.cvtColor(cut, cv2.COLOR_BGR2GRAY).astype(np.float32)
    return grey - cv2.GaussianBlur(grey, (0, 0), GRAIN_M * PX_PER_M)


def _solid(moving: np.ndarray) -> np.ndarray:
    """Ce qui est à la voiture, d'après ce qui a changé d'une image à la suivante."""
    height, width = moving.shape
    moving = cv2.GaussianBlur(moving, (0, 0), SMOOTH_M * PX_PER_M)
    rim = np.ones((height, width), bool)
    rim[height // 10:-(height // 10), width // 20:-(width // 20)] = False
    still = (moving < STILL * np.median(moving[rim])).astype(np.uint8)
    still = cv2.morphologyEx(still, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    outlines, _ = cv2.findContours(still, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    largest = max((cv2.contourArea(o) for o in outlines), default=0)
    parts = [o for o in outlines if cv2.contourArea(o) >= SMALL_PART * largest]
    return cv2.drawContours(np.zeros((height, width), np.uint8), parts, -1, 1, cv2.FILLED) > 0


def take(film: Film, angles: np.ndarray) -> Picture:
    """Le portrait de la voiture d'un film. `angles` : son angle dans chaque image de la vidéo, à quelques degrés près."""
    width, height = round(LONG_M * PX_PER_M), round(WIDE_M * PX_PER_M)
    moments = np.linspace(film.span.start + 5, film.span.stop - 8, SAMPLES).astype(int)
    pictures, moving = [], []
    for three in threes(film.video, moments, lambda k, image: upright(image, 959.5, 539.5, float(angles[k]), width, height)):
        pictures.append(three[1])
        a, b, c = map(_grain, three)
        moving.append(np.minimum(np.abs(b - a), np.abs(c - b)))      # un reflet qui saute une fois n'est pas le sol
    return Picture(np.median(np.stack(pictures), axis=0).astype(np.float32), _solid(np.median(np.stack(moving), axis=0)), PX_PER_M)
