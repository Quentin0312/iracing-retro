"""Où et quand chaque image d'un film pris à la verticale d'une voiture a été prise, une fois le sol lu (ground.py).

Mon tour d'abord. Mon .ibt dit où j'étais à chaque instant ; le sol qui défile dit à quel instant chaque image a été prise. Ce n'est
pas régulier : le jeu affiche une centaine d'images par seconde, la vidéo en garde soixante, et chacune montre la voiture jusqu'à
un tiers d'image du replay plus tôt ou plus tard.

Puis l'autre voiture. Ses images posées sur les miennes donnent ses places, le défilement les relie. L'instant de chacune est celui
où, d'après le SDK, elle en était là du tour : l'image et le SDK se contrôlent donc l'un l'autre (checks.py).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from ..other_driver.filters import polynomial
from ..other_driver.recording import Recording
from ..other_driver.track import Track
from ..track_frame import plane
from .film import Film, UnreadableFilm
from .ground import Laid, Under, compass, lay, lay_again, scroll
from .heading import Turned
from .path import on_track

EDGE = 3                                # images laissées de part et d'autre d'une coupe, ou d'un passage où la voiture est cachée
USUAL_DELAY = -0.9                      # images : une image du film montre ce que le replay montrait un peu avant son numéro (le même sur trois films)
USUAL_PX_PER_M = 71.2                   # au sol, dans l'image réduite de moitié ; mesuré sur chaque tour de référence, à 0,3 % près
MEASURED = 150                          # images : sur autant, l'irrégularité du film ne compte plus dans l'échelle
IRREGULAR = 0.17                        # images : écart ordinaire de l'instant d'une image à un film régulier
LAID_M, STEP_M = 0.006, 0.0035          # précision d'une image posée sur la mienne, d'un pas du sol
LOST_STEP_M = 0.05                      # d'un pas qui n'a pas été lu : celui de la piste le remplace
ROUNDED = 17                            # images : le .ibt arrondit ma place au centimètre, elle est lissée sur autant
APART_M, DRIFTS = 0.1, 4.0              # deux images posées se suivent si elles s'écartent, de côté, de moins que cela et que l'erreur des pas entre elles
AHEAD = 1.5                             # images : une place plus loin que cela de ce que donne le SDK est fausse
SEARCHED = 8                            # images : l'enregistrement et le film peuvent être décalés d'autant, à heure de session égale


@dataclass(frozen=True)
class Camera:
    """La vue à la verticale : pixels par mètre au sol, et angle de l'est dans l'image, en radians."""
    px_per_m: float
    angle_of_east: float


@dataclass(frozen=True)
class Placed:
    """Où et quand chaque image d'un film a été prise."""
    under: Under                # avec l'avancement que donne cette place, plus juste que celui d'un film supposé régulier
    place: np.ndarray           # (images, 2) mètres vers l'est, vers le nord
    time: np.ndarray            # en images du replay
    seen: np.ndarray            # le sol a été lu ; sinon la place vient de celles d'avant et d'après
    laid: float                 # part des images posées sur les miennes


def under(film: Film, turned: Turned, track: Track, camera: Camera) -> Under:
    """Ce qu'il faut savoir d'un film pour y lire le sol."""
    k = np.arange(film.span.start + EDGE, film.span.stop - EDGE)
    x = np.interp(k + film.offset + USUAL_DELAY, *film.progress(track.length_m))
    way, far = track.direction(x), np.gradient(x) * track.at(x, "scale")
    step = -camera.px_per_m * far[:, None] * (np.stack([np.cos(way), np.sin(way)], 1) @ compass(camera.angle_of_east))
    hidden = np.convolve(~np.isin(k, turned.frame), np.ones(2 * EDGE + 1), "same") > 0
    return Under(film.video, k, np.interp(k, turned.frame, turned.angle), x, step, ~hidden)


def _linked(known: np.ndarray, trust: np.ndarray, step: np.ndarray, hold: np.ndarray) -> np.ndarray:
    """La suite qui s'écarte le moins des valeurs connues, et dont les pas s'écartent le moins des pas mesurés. `trust`, `hold` : ce
    que pèse chaque valeur, chaque pas depuis la précédente (le premier ne compte pas)."""
    hold = np.append(hold, 0.0)
    hold[0] = 0.0
    pull = hold[:-1, None] * step
    diagonal = (trust + hold[:-1] + hold[1:] + 1e-9).tolist()
    out = trust[:, None] * known + pull - np.append(pull[1:], np.zeros((1, pull.shape[1])), 0)
    hold = hold.tolist()
    for i in range(1, len(out)):                # un système à trois diagonales : une descente, une remontée
        share = hold[i] / diagonal[i - 1]
        diagonal[i] -= share * hold[i]
        out[i] += share * out[i - 1]
    out[-1] /= diagonal[-1]
    for i in range(len(out) - 2, -1, -1):
        out[i] = (out[i] + hold[i + 1] * out[i + 1]) / diagonal[i]
    return out


def _joined(known: np.ndarray, trust: np.ndarray, step: np.ndarray, error: np.ndarray, precision: float) -> np.ndarray:
    """La même, sans se laisser tirer par les valeurs et les pas faux : ce qui s'écarte beaucoup des autres compte peu."""
    known, fair, straight = np.nan_to_num(known), np.ones(len(known)), np.ones(len(known))
    for _ in range(12):
        out = _linked(known, trust * fair / precision ** 2, step, straight / error ** 2)
        fair = 1 / (1 + (np.linalg.norm(known - out, axis=1) / (3 * precision)) ** 2)
        straight[1:] = 1 / (1 + (np.linalg.norm(np.diff(out, axis=0) - step[1:], axis=1) / (3 * error[1:])) ** 2)
    return out


def rows_of(film: Film, recording: Recording) -> int:
    """La ligne de mon enregistrement qui va avec l'image 0 du replay : là où il donne le même avancement que le film."""
    seen, told = recording.seen, film.frames
    lap = np.mod(seen.x / seen.length_m, 1)
    frame, given = np.array(told.frame), np.array(told.cars[film.car]["lap_pct"])
    guess = round(float(np.median(np.interp(told.t, seen.t, np.arange(len(seen.t))) - frame)))
    frame, given = frame[given >= 0], given[given >= 0]

    def off(row: int) -> float:
        gap = lap[np.clip(frame + row, 0, len(lap) - 1)] - given
        return float(np.median(np.abs(gap - np.round(gap))))

    return min(range(guess - SEARCHED, guess + SEARCHED + 1), key=off)


def _camera(step: np.ndarray, there, frame: np.ndarray, guess: Camera) -> tuple[Camera, float]:
    """(la caméra, le retard du film en images) : ceux qui font coïncider le sol qui défile et mon déplacement."""
    seen = np.isfinite(step[:, 0])
    moved = there(frame) - there(frame - 1)
    way = np.unwrap(np.arctan2(moved[:, 1], moved[:, 0]))
    going = np.arctan2(-step[:, 1], -step[:, 0]) + way - guess.angle_of_east
    going = (going + math.pi) % (2 * math.pi) - math.pi
    terms, kept = np.stack([np.ones(len(way)), -np.gradient(way)], 1), seen & (np.abs(going) < 0.2)
    for _ in range(6):
        fit = np.linalg.lstsq(terms[kept], going[kept], rcond=None)[0]
        error = np.abs(going - terms @ fit)
        kept = seen & (error < 4 * np.median(error[kept]))
    turned, late = map(float, fit)
    moved = np.linalg.norm(there(frame + late) - there(frame + late - 1), axis=1)       # au freinage, une image plus tôt va plus vite
    parts = np.array_split(np.flatnonzero(seen), max(1, seen.sum() // MEASURED))
    scale = np.median([np.linalg.norm(step[p], axis=1).sum() / moved[p].sum() for p in parts])
    return Camera(float(scale), guess.angle_of_east + turned), late


def _dated(step: np.ndarray, there, regular: np.ndarray, camera: Camera) -> np.ndarray:
    """L'instant de chaque image de mon tour : `regular`, celui d'un film régulier, corrigé de ce que le sol a défilé de plus ou de
    moins que je n'ai roulé."""
    seen, time = np.isfinite(step[:, 0]), regular
    moved = -step @ compass(camera.angle_of_east) / camera.px_per_m
    for _ in range(4):
        far = there(time) - np.concatenate([there(time[:1] - 1), there(time[:-1])])
        way = far / np.maximum(np.linalg.norm(far, axis=1), 1e-3)[:, None]
        speed = np.maximum(np.linalg.norm(there(time + 0.5) - there(time - 0.5), axis=1), 0.05)
        done = (time - regular) * speed
        more = np.where(seen, (moved * way).sum(1) - (far * way).sum(1), 0) + np.diff(done, prepend=done[0])
        ahead = _joined(np.zeros((len(time), 1)), 1 / (IRREGULAR * speed) ** 2, more[:, None], np.where(seen, STEP_M, LOST_STEP_M), 1.0)
        time = regular + ahead[:, 0] / speed
    return time


def mine(under: Under, film: Film, recording: Recording, track: Track, guess: Camera, workers: int) -> tuple[Placed, Camera]:
    """Mon tour : où et quand chacune de ses images a été prise, et la caméra."""
    truth, row = polynomial(plane(recording.lat, recording.lon, track.origin), ROUNDED, 3), rows_of(film, recording)
    rows, frame = np.arange(len(truth)), under.frame + film.offset

    def there(at: np.ndarray) -> np.ndarray:
        return np.stack([np.interp(at + row, rows, c) for c in truth.T], 1)

    step = scroll(under, guess.px_per_m, workers)
    camera, late = _camera(step, there, frame, guess)
    time = _dated(step, there, frame + late, camera)
    x = np.interp(time + row, rows, recording.seen.x)
    x += np.round((under.x[0] - x[0]) / track.length_m) * track.length_m
    return Placed(replace(under, x=x), there(time), time, np.isfinite(step[:, 0]), 1.0), camera


def _chained(known: np.ndarray, laid: np.ndarray, step: np.ndarray, error: np.ndarray) -> np.ndarray:
    """Celles des images posées qui se suivent : de l'une à l'autre, la voiture s'est déplacée comme le sol l'a dit. Le grain du bitume
    se répète tous les cinq mètres : posée un motif à côté, une image entraîne les suivantes. La plus longue suite est la bonne."""
    rank = np.flatnonzero(laid)
    way = step[rank] / np.maximum(np.linalg.norm(step[rank], axis=1), 1e-3)[:, None]
    left, doubt = known[rank] - np.cumsum(step, 0)[rank], np.cumsum(error ** 2)[rank]

    def follows(a, b):
        gap = left[b] - left[a]
        return np.abs(gap[..., 0] * way[b, 1] - gap[..., 1] * way[b, 0]) < APART_M + DRIFTS * np.sqrt(doubt[b] - doubt[a])

    every, count, before = np.arange(len(rank)), np.ones(len(rank), int), np.full(len(rank), -1)
    for b in every[1:]:
        longest = count[:b] * follows(every[:b], b)
        a = int(longest.argmax())
        if longest[a]:
            count[b], before[b] = longest[a] + 1, a
    out, i = np.zeros(len(known), bool), int(count.argmax())
    while i >= 0:
        out[rank[i]], i = True, int(before[i])
    return out


def other(under: Under, film: Film, reference: Placed, track: Track, camera: Camera, workers: int) -> Placed:
    """Une autre voiture : où et quand chacune de ses images a été prise."""
    axes, scale = compass(camera.angle_of_east), camera.px_per_m
    ground, far = reference.place @ axes * scale, np.linalg.norm(under.step, axis=1) / scale
    read = lay(under, reference.under, ground, scale, workers)
    moved = np.isfinite(read.step[:, 0])
    step, error = np.where(moved[:, None], -read.step, -under.step) @ axes / scale, np.where(moved, STEP_M, LOST_STEP_M)

    def placed(read: Laid) -> tuple[np.ndarray, np.ndarray]:
        known, laid = (ground[read.against] - read.beside) @ axes / scale, read.trust > 0
        laid[laid] = np.abs(on_track(known[laid], under.x[laid], track)[0] - under.x[laid]) < AHEAD * far[laid] + APART_M
        if not laid.any():
            raise UnreadableFilm(f"{film.name} : son sol ne se retrouve pas sur celui de mon tour")
        laid = _chained(known, laid, step, error)
        return _joined(known, np.where(laid, read.trust, 0.0), step, error, LAID_M), laid

    place, laid = placed(read)
    place, laid = placed(lay_again(under, reference.under, ground, read, place @ axes * scale, ~laid, scale, workers))
    x = on_track(place, under.x, track)[0]
    frame, given = film.progress(track.length_m)
    ahead = np.concatenate([[True], np.diff(given) > 1e-4])
    return Placed(replace(under, x=x), place, np.interp(x, given[ahead], frame[ahead]), laid | (moved & np.append(moved[1:], True)),
                  float(laid.mean()))
