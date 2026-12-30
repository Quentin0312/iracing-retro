"""La trajectoire d'une voiture : sa place en largeur, lue dans l'image, à l'avancement que donne le SDK.

Le SDK dit où elle en est du tour à 2 mm près, à chaque image. L'image dit où elle est à quelques millimètres près, mais pas tout à
fait à l'heure. Chacun sert à ce qu'il sait : l'avancement et l'heure viennent du SDK, la largeur de l'image, lissée sur quelques mètres.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..other_driver.track import Track
from .film import Film, UnreadableFilm

REACH_M, REACH = 5.0, 5             # où prendre les places voisines : à tant de mètres, et au moins tant d'images de part et d'autre
FAR_REACH_M = 9.0, 18.0, 30.0, 45.0     # plus loin, là où un arbre cache la voiture
STEP_M = 1.0
KNOWN_M = 0.003


@dataclass(frozen=True)
class Path:
    """La trajectoire, à chaque image du replay."""
    frame: np.ndarray
    x: np.ndarray               # avancement, en mètres depuis la ligne d'arrivée du tour filmé
    y: np.ndarray               # mètres à gauche de ma ligne médiane
    hidden: np.ndarray          # la voiture n'était pas visible : sa place est tirée de celles d'avant et d'après


def on_track(place: np.ndarray, x: np.ndarray, track: Track) -> tuple[np.ndarray, np.ndarray]:
    """(avancement, mètres à gauche de ma ligne médiane) de ces places : la perpendiculaire à la piste qui passe par chacune.
    `x` : leur avancement, à quelques mètres près."""
    for _ in range(4):
        gap, normal = place - track.at(x, "centre"), track.at(x, "normal")
        y = (gap * normal).sum(1)
        along = gap[:, 0] * normal[:, 1] - gap[:, 1] * normal[:, 0]
        x = x + along / np.maximum(track.at(x, "scale") - track.at(x, "bend") * y, 0.3)
    return x, y


def _local(u: np.ndarray, z: np.ndarray) -> float:
    """La valeur en 0 de la parabole qui passe au mieux par les points ; ceux qui s'en écartent comptent peu."""
    share = (1 - np.abs(u) ** 3) ** 3
    basis = np.vander(u, 3, increasing=True)
    kept = share
    for _ in range(2):
        root = np.sqrt(kept)
        value = np.linalg.lstsq(basis * root[:, None], z * root, rcond=None)[0]
        error = z - basis @ value
        usual = 1.4826 * np.median(np.abs(error)) + KNOWN_M
        kept = share / (1 + (error / (3 * usual)) ** 2)
    return float(value[0])


def _across(place: np.ndarray, x: np.ndarray, grid: np.ndarray, reach_m: np.ndarray, track: Track) -> tuple[np.ndarray, np.ndarray]:
    """(place en largeur, cachée ou non) à chaque avancement de `grid`. `reach_m` : là où elle se voit, où prendre les places voisines.
    Le lissage se fait dans un repère droit, posé là : les ondulations de la ligne de référence n'entrent pas dans la trajectoire."""
    order = np.argsort(x)
    place, x = place[order], x[order]
    centre, normal = track.at(grid, "centre"), track.at(grid, "normal")
    out, hidden = np.full(len(grid), np.nan), np.zeros(len(grid), bool)
    for j, at in enumerate(grid):
        for reach in (reach_m[j], *(far for far in FAR_REACH_M if far > reach_m[j])):
            a, b = np.searchsorted(x, [at - 1.5 * reach, at + 1.5 * reach])
            gap = place[a:b] - centre[j]
            along, aside = gap[:, 0] * normal[j, 1] - gap[:, 1] * normal[j, 0], gap @ normal[j]
            near = np.abs(along) < reach
            if near.sum() >= 6 and along[near].min() < -reach / 4 and along[near].max() > reach / 4:
                out[j], hidden[j] = _local(along[near] / reach, aside[near]), reach > reach_m[j]
                break
    return out, hidden


def trace(place: np.ndarray, x: np.ndarray, film: Film, track: Track) -> Path:
    """La trajectoire de la voiture du film, qui passe par ces places. `x` : leur avancement."""
    frame, given = film.progress(track.length_m)
    grid = np.arange(x.min(), x.max(), STEP_M) if len(x) else x
    y, hidden = _across(place, x, grid, np.maximum(REACH_M, REACH * np.interp(grid, given, np.gradient(given))), track)
    there = np.isfinite(y)
    if not there.any():
        raise UnreadableFilm(f"{film.name} : la voiture n'y est vue nulle part")
    grid, y, hidden = grid[there], y[there], hidden[there]
    inside = (given >= grid[0]) & (given <= grid[-1])
    return Path(frame[inside], given[inside], np.interp(given[inside], grid, y), np.interp(given[inside], grid, hidden) > 0)
