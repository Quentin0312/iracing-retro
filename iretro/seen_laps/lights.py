"""Les feux stop d'une voiture, vus de derrière : ils disent à l'image près quand elle freine.

Rien n'est dit d'avance sur la voiture : ni où sont ses feux, ni si elle en a. Vue de derrière, elle reste presque immobile dans
l'image pendant que le décor défile : ce qui ne bouge pas est elle. Ses feux sont ce qui devient rouge vif quand le mouvement dit
qu'elle freine fort, et pas quand il dit qu'elle est à fond. Une voiture sans feux stop n'a rien de tel.

En virage, elle se décale et se tourne dans l'image : un de ses feux peut en sortir. Ils s'allument ensemble, ceux qui se voient suffisent.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from ..other_driver.filters import runs
from .film import Film, images, some, threes
from .film import pool as film_pool

HALF = 0.5                      # l'image est lue à moitié de sa finesse
SPAN = 24                       # images voisines : l'arrière de la voiture n'y bouge presque pas
CALM = 40                       # moments calmes regardés pour faire son portrait
STILL = 10.0                    # niveaux : ce qui varie moins que ça d'une image à la suivante est la voiture
REACH = 150, 90                 # où la chercher autour de sa place habituelle, en pixels de l'image réduite
PATCH = 0.7                     # part de son portrait qui sert à la retrouver
RED, REDDER = 215, 55           # rouge vif : un feu allumé, une carrosserie rouge au soleil, jamais un feu éteint
SEEN = 0.35                     # ressemblance : l'arrière de la voiture est trouvé
LIT_MORE = 0.6                  # un point est dans un feu s'il est rouge vif tant plus souvent au freinage
LEAST = 60                      # points, au moins, pour croire à un feu
NEAR = 20                       # points : elle se tourne en virage, et ses feux s'écartent d'autant de leur place
IN_VIEW = 0.6                   # part d'un feu et de ses abords dans l'image : en dessous, il ne dit rien
SAMPLES = 140
CLEAR = 0.9                     # part des freinages (et des pleins gaz) que les feux doivent bien dire
LATE = 2.5                      # images : un feu ne s'allume pas après le freinage ; au-delà de cet écart médian, il est en retard
LASTS, STILL_BRAKING = 10, 0.10     # après l'extinction : tant d'images au plus où le mouvement montre encore un vrai freinage
LONG = 15                       # images : les freinages qui disent si les feux sont à l'heure


def _relief(image: np.ndarray) -> np.ndarray:
    grey = cv2.GaussianBlur(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), 1.0)
    return np.log1p(np.hypot(cv2.Sobel(grey, cv2.CV_32F, 1, 0), cv2.Sobel(grey, cv2.CV_32F, 0, 1)) / 4)


def _small(image: np.ndarray) -> np.ndarray:
    return cv2.resize(image, None, fx=HALF, fy=HALF, interpolation=cv2.INTER_AREA)


def _red(image: np.ndarray) -> np.ndarray:
    blue, green, red = (image[..., c].astype(np.int16) for c in range(3))
    return (red > RED) & (red - blue > REDDER) & (red - green > REDDER / 2)


def _rear(film: Film, calm: np.ndarray) -> tuple[np.ndarray, tuple[int, int, int, int]] | None:
    """(relief de l'arrière de la voiture, sa place habituelle : gauche, haut, droite, bas) ; None s'il ne se voit pas."""
    change, relief = [], []
    for three in threes(film.video, calm, lambda _, image: _small(image)):
        change += [np.abs(b.astype(np.int16) - a).max(2).astype(np.uint8) for a, b in zip(three, three[1:])]
        relief.append(_relief(three[-1]))
    still = cv2.GaussianBlur(np.median(np.stack(change), axis=0).astype(np.float32), (0, 0), 3) < STILL
    still = cv2.morphologyEx(still.astype(np.uint8), cv2.MORPH_OPEN, np.ones((15, 15), np.uint8))
    _, labels, stats, _ = cv2.connectedComponentsWithStats(still)
    if len(stats) < 2:
        return None
    x, y, wide, high, _ = stats[1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))]
    dx, dy = round(wide * (1 - PATCH) / 2), round(high * (1 - PATCH) / 2)
    box = int(x + dx), int(y + dy), int(x + wide - dx), int(y + high - dy)
    return np.median(np.stack(relief), axis=0).astype(np.float32), box


def _where(relief: np.ndarray, model: np.ndarray, box) -> tuple[int, int, float]:
    """(décalage en largeur, en hauteur, ressemblance) de l'arrière de la voiture par rapport à sa place habituelle."""
    left, top, right, bottom = box
    x0, y0 = max(0, left - REACH[0]), max(0, top - REACH[1])
    part = relief[y0:min(relief.shape[0], bottom + REACH[1]), x0:min(relief.shape[1], right + REACH[0])]
    match = cv2.matchTemplate(part, model[top:bottom, left:right], cv2.TM_CCOEFF_NORMED)
    _, best, _, (i, j) = cv2.minMaxLoc(match)
    return x0 + i - left, y0 + j - top, float(best)


def _bright(image: np.ndarray, model: np.ndarray, box) -> tuple[np.ndarray, int, int] | None:
    """Ce qui est rouge vif, et le décalage de la voiture par rapport à sa place habituelle ; None si elle ne se voit pas."""
    small = _small(image)
    dx, dy, likeness = _where(_relief(small), model, box)
    return (_red(small), dx, dy) if likeness > SEEN else None


def _usual(red: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """La même image, la voiture ramenée à sa place habituelle."""
    return cv2.warpAffine(red.astype(np.uint8), np.float32([[1, 0, -dx], [0, 1, -dy]]), red.shape[::-1], flags=cv2.INTER_NEAREST)


def _lamps(often: np.ndarray, seldom: np.ndarray) -> list[tuple[np.ndarray, np.ndarray, int]]:
    """Chaque feu à part : les rangées et les colonnes de ses points et de leurs abords, et combien il a de points. `often`, `seldom` :
    part du temps où chaque point est rouge vif, au freinage et à fond. Un abord qui l'est parfois à fond ne compte pas : c'est une
    carrosserie rouge au soleil."""
    points = often - seldom > LIT_MORE
    around = cv2.dilate(points.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * NEAR + 1, 2 * NEAR + 1)))
    count, labels = cv2.connectedComponents(around)
    lamps = []
    for k in range(1, count):
        zone = labels == k
        own = zone & points
        if own.sum() >= LEAST:
            lamps.append((*np.nonzero(own | zone & (seldom == 0)), int(own.sum())))
    return lamps


def _lit(red: np.ndarray, dx: int, dy: int, lamps) -> float:
    """À quel point ses feux sont allumés, de 0 à 1 : ceux qui se voient, chacun selon sa taille ; NaN s'ils sont tous hors de l'image."""
    lit = in_view = 0
    for rows, columns, size in lamps:
        y, x = rows + dy, columns + dx
        inside = (y >= 0) & (y < red.shape[0]) & (x >= 0) & (x < red.shape[1])
        if inside.mean() > IN_VIEW:
            lit += min(size, int(red[y[inside], x[inside]].sum()))
            in_view += size
    return lit / in_view if in_view else np.nan


def _part(video: Path, first: int, last: int, model: np.ndarray, box, lamps) -> list[float]:
    cv2.setNumThreads(1)
    seen = (_bright(image, model, box) for image in images(video, first, last))
    return [np.nan if one is None else _lit(*one, lamps) for one in seen]


def read(film: Film, braking: np.ndarray, flat_out: np.ndarray, calm: np.ndarray, workers: int) -> np.ndarray | None:
    """Feux allumés (de 0 à 1) à chaque image de `film.span`, NaN où la voiture ne se voit pas ; None si elle n'en a pas. Les trois autres
    sont des numéros d'images de la vidéo : où le mouvement dit qu'elle freine fort, qu'elle est à fond, qu'elle va tout droit sans
    changer d'allure."""
    def among(frames, count):
        inside = frames[(frames > film.span.start + 5) & (frames < film.span.stop - 5)]
        return inside[np.linspace(0, len(inside) - 1, min(count, len(inside))).astype(int)] if len(inside) else inside

    calm = among(calm, CALM)
    rear = _rear(film, calm) if len(calm) else None
    if rear is None:
        return None
    model, box = rear
    seen = [[one for image in some(film.video, among(frames, SAMPLES)) if (one := _bright(image, model, box))] for frames in (braking, flat_out)]
    if min(map(len, seen)) < SAMPLES / 4:
        return None
    often, seldom = (np.mean([_usual(*one) for one in some_of], axis=0) for some_of in seen)
    lamps = _lamps(often, seldom)
    lit, dark = (np.array([_lit(*one, lamps) for one in some_of]) for some_of in seen)
    lit, dark = lit[np.isfinite(lit)], dark[np.isfinite(dark)]
    if min(len(lit), len(dark)) < SAMPLES / 4:
        return None
    middle = (np.median(lit) + np.median(dark)) / 2
    if (lit > middle).mean() < CLEAR or (dark < middle).mean() < CLEAR:
        return None
    parts = np.linspace(film.span.start, film.span.stop, workers * 3 + 1).astype(int)
    with film_pool(workers) as pool:
        done = [pool.submit(_part, film.video, int(a), int(b), model, box, lamps) for a, b in zip(parts, parts[1:])]
        share = np.array([one for d in done for one in d.result()])
    return np.clip((share - np.median(dark)) / (np.median(lit) - np.median(dark)), 0, 1)


def on_time(lit: np.ndarray, brake: np.ndarray) -> np.ndarray:
    """Les feux remis à l'heure du mouvement. Ceux d'une autre voiture peuvent s'allumer après le début de son freinage, et s'éteindre alors
    qu'elle freine encore : l'allumage est avancé d'un même décalage pour tout le film, l'extinction attend la fin que dit le mouvement.
    `lit` : feux allumés ou non, `brake` : le frein lu dans le mouvement, à chaque image du replay."""
    out, late = lit.copy(), []
    strong = brake > STILL_BRAKING
    begins = np.flatnonzero(strong[1:] & ~strong[:-1]) + 1
    for a, _ in runs(lit, LONG):
        near = begins[(begins > a - 20) & (begins < a + 30)]
        if len(near):
            late.append(a - near[np.abs(near - a).argmin()])
    ahead = round(float(np.median(late))) if late and np.median(late) >= LATE else 0
    for a, b in runs(lit, 1):
        out[max(0, a - ahead):a] = True
        end = b
        while end < min(len(lit), b + LASTS) and strong[end]:
            end += 1
        out[b:end] = True
    return out
