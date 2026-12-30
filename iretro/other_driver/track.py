"""Le repère de la piste, tiré de mes tours.

iRacing donne l'avancement d'une voiture en la projetant sur une ligne de référence qu'il ne montre pas. Mais à avancement
égal, toutes mes positions GPS sont alignées, à 3 mm près, sur la perpendiculaire à cette ligne : mes tours la redonnent.

À l'avancement x, le repère a un centre (ma ligne médiane) et une perpendiculaire. Une voiture à y mètres à gauche de ma
ligne parcourt `scale - bend * y` mètres de piste par mètre d'avancement. `bend`, la courbure de la ligne, saute à ses
nœuds, tous les 20 m environ : dans un virage, l'avancement d'une voiture change d'allure d'un coup, selon sa place en
largeur. C'est ce qui la trahit (smoother.py).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..track_frame import plane
from .recording import ON_TRACK, RATE, Recording
from .filters import odd, polynomial

STEP_M = 1.0
SMOOTH_M = 3.0              # à peine : les sauts de courbure doivent rester
SLOPE_M, CREST_M, CAMBER_M, SPREAD_M = 25, 15, 21, 51
LOAD_M = 5                  # une bosse charge ou allège la voiture sur quelques mètres
ROAD_M = 151                # assez large pour ne plus voir que le tracé : virage ou ligne droite
LINE_M = 60.0               # un tour entier commence et finit à moins de 60 m de la ligne
MIN_SPEED = 8.0             # m/s : plus lent, le tour n'est pas à garder
MIN_SHARE_ON_TRACK = 0.97
MIN_SPREAD_M = 0.5
G = 9.80665
MIN_LAPS = 4                # en deçà, mes positions ne donnent pas la direction de la perpendiculaire


class NotEnoughLaps(ValueError):
    """Trop peu de mes tours complets sur ce circuit pour en tirer un repère."""


@dataclass
class Track:
    length_m: float
    origin: tuple[float, float]
    s: np.ndarray                   # avancement de chaque point des tableaux
    tables: dict[str, np.ndarray]

    def at(self, x: np.ndarray, name: str) -> np.ndarray:
        """Une valeur du repère à l'avancement x."""
        values, u = self.tables[name], np.mod(x, self.length_m)
        if values.ndim == 1:
            return np.interp(u, self.s, values, period=self.length_m)
        return np.stack([np.interp(u, self.s, c, period=self.length_m) for c in values.T], axis=1)

    def direction(self, x: np.ndarray) -> np.ndarray:
        """Où va la piste, en radians depuis l'est."""
        normal = self.at(x, "normal")
        return np.unwrap(np.arctan2(-normal[:, 0], normal[:, 1]))

    def between(self, x: np.ndarray, name: str) -> np.ndarray:
        """La moyenne d'une valeur sur le chemin de chaque image à la suivante."""
        values, step = self.tables[name], self.s[1]
        total = np.concatenate([[0], np.cumsum((values + np.roll(values, -1)) / 2)]) * step
        lap = np.floor(x / self.length_m)
        reached = lap * total[-1] + np.interp(x - lap * self.length_m, np.append(self.s, self.length_m), total)
        far = np.append(np.diff(x), 0.0)
        moving = np.abs(far) > 0.02
        return np.where(moving, np.append(np.diff(reached), 0.0) / np.where(moving, far, 1.0), self.at(x, name))

    def place(self, recording: Recording) -> np.ndarray:
        """Ma vraie place : mètres à gauche de ma ligne médiane."""
        x = recording.seen.x
        gap = plane(recording.lat, recording.lon, self.origin) - self.at(x, "centre")
        return (gap * self.at(x, "normal")).sum(1)


def full_laps(recording: Recording) -> list[tuple[float, np.ndarray]]:
    """(avancement à la ligne, images) de chacun de mes tours entiers, en piste."""
    x, length = recording.seen.x, recording.seen.length_m
    lap = np.floor(x / length).astype(int)
    out = []
    for n in np.unique(lap):
        i = np.flatnonzero(lap == n)
        if (len(i) >= 10 * RATE and x[i[0]] - n * length <= LINE_M and (n + 1) * length - x[i[-1]] <= LINE_M
                and np.mean(recording.seen.surface[i] == ON_TRACK) >= MIN_SHARE_ON_TRACK and recording.speed[i].min() >= MIN_SPEED):
            out.append((n * length, i))
    return out


def _laps_on_grid(recordings: list[Recording], s: np.ndarray, origin) -> tuple[np.ndarray, np.ndarray]:
    """(positions, altitudes) de chaque tour entier à chaque avancement du repère."""
    points, heights = [], []
    for r in recordings:
        xy = plane(r.lat, r.lon, origin)
        for line, i in full_laps(r):
            j = np.arange(max(i[0] - 3, 0), min(i[-1] + 4, len(xy)))
            u = r.seen.x[j] - line
            j, u = j[np.diff(u, prepend=u[0] - 1) > 1e-4], u[np.diff(u, prepend=u[0] - 1) > 1e-4]
            points.append(np.stack([np.interp(s, u, xy[j, 0]), np.interp(s, u, xy[j, 1])], axis=1))
            heights.append(np.interp(s, u, r.alt[j]))
    if len(points) < MIN_LAPS:
        raise NotEnoughLaps(f"{len(points)} tour(s) complet(s), il en faut {MIN_LAPS}")
    return np.array(points), np.array(heights)


def _load(recordings: list[Recording], length_m: float, n: int) -> np.ndarray:
    """Ce que le relief ajoute au poids de la voiture, en part du poids par (m/s)² : bosses, creux, cuvettes."""
    added, square = np.zeros(n), np.zeros(n)
    for r in recordings:
        if r.vert_accel is None:
            continue
        weight = np.convolve(np.pad(r.vert_accel, 4, mode="edge"), np.ones(9) / 9, "valid") / G - 1
        i = np.flatnonzero((r.seen.surface == ON_TRACK) & (r.speed > 2 * MIN_SPEED))
        where = (np.mod(r.seen.x[i], length_m) / length_m * n).astype(int) % n
        added += np.bincount(where, weight[i] * r.speed[i] ** 2, n)
        square += np.bincount(where, r.speed[i] ** 4, n)
    around = np.ones(LOAD_M)
    added, square = (np.convolve(np.pad(v, LOAD_M // 2, mode="wrap"), around, "valid") for v in (added, square))
    return added / np.maximum(square, 1.0)


def learn(recordings: list[Recording], origin: tuple[float, float] | None = None) -> Track:
    """Le repère du circuit de mes enregistrements. `origin` : la latitude et la longitude de son point (0, 0)."""
    length = recordings[0].seen.length_m
    n = round(length / STEP_M)
    step = length / n
    s = np.arange(n) * step
    origin = origin or (float(np.median(recordings[0].lat)), float(np.median(recordings[0].lon)))
    points, heights = _laps_on_grid(recordings, s, origin)

    def smooth(values, width_m, order=0, derivative=0):
        return polynomial(values, odd(width_m / step), order, derivative, step, loop=True)

    # la perpendiculaire : la direction où mes tours s'étalent, tournée à gauche de la marche
    centre = np.median(points, 0)
    spread = points - centre
    across = np.linalg.eigh(np.einsum("kni,knj->nij", spread, spread))[1][:, :, 1]
    ahead = np.roll(centre, -1, 0) - np.roll(centre, 1, 0)
    across *= np.sign(across[:, 1] * ahead[:, 0] - across[:, 0] * ahead[:, 1])[:, None]
    angle = np.unwrap(np.arctan2(across[:, 1], across[:, 0]))
    turned = np.round((angle[-1] - angle[0]) / (2 * np.pi)) * 2 * np.pi * np.arange(n) / n     # le tour complet, retiré puis rendu
    around = 2 * np.pi * np.round((angle[-1] - angle[0]) / (2 * np.pi)) / length
    bend = smooth(angle - turned, SMOOTH_M, 1, 1) + around
    angle = smooth(angle - turned, SMOOTH_M, 1) + turned
    normal = np.stack([np.cos(angle), np.sin(angle)], axis=1)
    tangent = np.stack([normal[:, 1], -normal[:, 0]], axis=1)
    # la médiane de chaque coordonnée n'est pas tout à fait sur la perpendiculaire : elle y est ramenée
    centre = centre + np.median(np.einsum("kni,ni->kn", points - centre, tangent), 0)[:, None] * tangent
    y = np.einsum("kni,ni->kn", points - centre, normal)
    ahead = np.array([np.einsum("ni,ni->n", smooth(p, SMOOTH_M, 1, 1), tangent) for p in points])

    height = np.median(heights, 0)
    aside, above = y - np.median(y, 0), heights - height
    off = 1.4826 * np.median(np.abs(aside), 0)
    return Track(length, origin, s, {
        "centre": centre, "normal": normal, "bend": bend, "scale": np.median(ahead + bend * y, 0),
        "drift": (smooth(centre, SMOOTH_M, 1, 1) * normal).sum(1),                  # ma ligne s'écarte de la référence
        "bend_rate": np.gradient(bend, step), "road_bend": smooth(bend, ROAD_M),
        "slope": smooth(height, SLOPE_M, 2, 1), "crest": smooth(height, CREST_M, 2, 2),
        "camber": smooth((aside * above).mean(0), CAMBER_M) / np.maximum(smooth((aside ** 2).mean(0), CAMBER_M), 0.05),
        "spread": smooth(np.maximum(MIN_SPREAD_M, off), SPREAD_M), "load": _load(recordings, length, n)})
