"""Le cap d'une voiture et son angle de glisse, lus dans le film pris à sa verticale.

L'image y reste orientée comme le circuit : l'angle de la voiture dans l'image donne son cap. La glisse est l'écart entre ce cap et
la direction de la trajectoire.
"""
from __future__ import annotations

import math
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from ..other_driver.filters import polynomial
from ..other_driver.recording import DT
from .car_picture import LONG_M, PX_PER_M, WIDE_M, Picture, upright
from .film import Film, UnreadableFilm, some
from .motion import Motion

HALF = 0.5                      # les images sont lues à moitié de leur finesse
WIDTH, HEIGHT = round(LONG_M * PX_PER_M * HALF), round(WIDE_M * PX_PER_M * HALF)
RIM_M = 0.03
SECTORS = 24                    # un modèle par orientation : l'éclairage de la carrosserie en dépend
SAMPLE_EVERY = 12
FIRST_TURNS = tuple(math.radians(a) for a in (-10, -5, 0, 5, 10))      # la voiture glisse, et ne suit pas la ligne : où la chercher
GOOD = 0.6                      # ressemblance : cap lu
STOP = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-5)

LEANING = 15                    # images
LEARN_SPEED, LEARN_LIMIT = 15.0, math.radians(3)        # m/s, radians : au-delà, un moment n'apprend rien
STRAIGHT_ACCEL, STRAIGHT_WHEEL = 0.8, 6.0       # m/s² et degrés : la voiture va droit, elle ne glisse pas


@dataclass(frozen=True)
class Turned:
    """L'angle de la voiture dans chaque image du film où il se lit."""
    frame: np.ndarray
    angle: np.ndarray           # radians, continu


def _relief(grey: np.ndarray) -> np.ndarray:
    """Les contours : ils restent les mêmes au soleil et à l'ombre."""
    soft = cv2.GaussianBlur(grey.astype(np.float32), (0, 0), 1.0)
    return np.log1p(np.hypot(cv2.Sobel(soft, cv2.CV_32F, 1, 0), cv2.Sobel(soft, cv2.CV_32F, 0, 1)) / 8)


def _cut(grey: np.ndarray, angle: float, du: float, dv: float) -> np.ndarray:
    return _relief(upright(grey, 959.5 + du, 539.5 + dv, angle, WIDTH, HEIGHT, 1 / HALF))


def _aligned(cut: np.ndarray, model: np.ndarray, inside: np.ndarray) -> tuple[float, float, float, float]:
    """(angle, le long, en travers, ressemblance) : de combien la découpe s'écarte du modèle, en radians et en pixels de l'image."""
    try:
        likeness, warp = cv2.findTransformECC(model, cut, np.eye(2, 3, dtype=np.float32), cv2.MOTION_EUCLIDEAN, STOP, inside, 5)
    except cv2.error:
        return 0.0, 0.0, 0.0, -1.0
    centre = np.array([(WIDTH - 1) / 2, (HEIGHT - 1) / 2])
    shift = (warp[:, :2] @ centre + warp[:, 2] - centre) / HALF
    return math.atan2(warp[1, 0], warp[0, 0]), float(shift[0]), float(shift[1]), likeness


def _sector(angle: float) -> int:
    return int(angle % (2 * math.pi) / (2 * math.pi) * SECTORS) % SECTORS


def _nearest(grey: np.ndarray, angle: float, model: np.ndarray, inside: np.ndarray, turns) -> float:
    """L'angle, parmi quelques-uns, dont part le meilleur recalage."""
    if len(turns) == 1:
        return angle + turns[0]
    tried = [(angle + turn, *_aligned(_cut(grey, angle + turn, 0, 0), model, inside)) for turn in turns]
    start, turn, _, _, _ = max(tried, key=lambda t: t[-1])
    return start + turn


def _read_part(video: Path, frames: np.ndarray, angles: np.ndarray, models: np.ndarray, inside: np.ndarray, learn: bool, turns=(0.0,)):
    """(image, angle, ressemblance) de chaque image, et la somme des découpes redressées par orientation, pour en refaire les modèles."""
    cv2.setNumThreads(1)
    rows, total, count = [], np.zeros((SECTORS, HEIGHT, WIDTH)), np.zeros(SECTORS)
    for k, angle, image in zip(frames, map(float, angles), some(video, frames)):
        grey = cv2.GaussianBlur(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), (0, 0), 0.8)
        du = dv = 0.0
        likeness = -1.0
        angle = _nearest(grey, angle, models[_sector(angle)], inside, turns)
        for _ in range(3):
            turn, ahead, aside, likeness = _aligned(_cut(grey, angle, du, dv), models[_sector(angle)], inside)
            if likeness < 0:
                break
            angle += turn
            du += math.cos(angle) * ahead - math.sin(angle) * aside
            dv += math.sin(angle) * ahead + math.cos(angle) * aside
            if abs(turn) < 1e-4 and abs(ahead) + abs(aside) < 0.05:
                break
        rows.append((k, angle, likeness))
        if learn and likeness > 0.3:
            total[_sector(angle)] += _cut(grey, angle, du, dv)
            count[_sector(angle)] += 1
    return np.array(rows).reshape(-1, 3), total, count


def read(film: Film, guess: np.ndarray, picture: Picture, workers: int) -> Turned:
    """L'angle de la voiture dans chaque image du film. `guess` : dans chaque image de la vidéo, celui de la piste sous la voiture."""
    size = (WIDTH, HEIGHT)
    grey = cv2.cvtColor(np.clip(picture.image, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY)
    first = _relief(cv2.resize(cv2.GaussianBlur(grey, (0, 0), 0.8), size, interpolation=cv2.INTER_AREA))
    rim = round(2 * RIM_M * picture.px_per_m) + 1
    solid = cv2.erode(picture.solid.astype(np.uint8), np.ones((rim, rim), np.uint8))
    inside = (cv2.resize(solid, size, interpolation=cv2.INTER_AREA) > 0).astype(np.uint8) * 255

    with ProcessPoolExecutor(workers) as pool:
        def run(frames, angles, models, learn, turns=(0.0,)):
            parts = [p for p in np.array_split(np.arange(len(frames)), workers * 2) if len(p)]
            tasks = [pool.submit(_read_part, film.video, frames[p], angles[p], models, inside, learn, turns) for p in parts]
            done = [t.result() for t in tasks]
            return np.concatenate([d[0] for d in done]), sum(d[1] for d in done), sum(d[2] for d in done)

        every = np.arange(film.span.start + 3, film.span.stop - 3)
        few, model = every[::SAMPLE_EVERY], first
        angles = np.unwrap(guess[few])
        for turns in (FIRST_TURNS, (0.0,), (0.0,)):
            rows, total, count = run(few, angles, np.stack([model] * SECTORS).astype(np.float32), True, turns)
            angles = np.where(rows[:, 2] > 0.3, rows[:, 1], angles)
            model = (total.sum(0) / max(count.sum(), 1)).astype(np.float32)
        models = []
        for part, seen in zip(total, count):        # chaque orientation a son modèle, ramené sur le modèle commun : même zéro
            own = (0.7 * part / seen + 0.3 * model if seen > 5 else model).astype(np.float32)
            turn, ahead, aside, likeness = _aligned(own, model, inside)
            if likeness > 0:
                back = cv2.getRotationMatrix2D(((WIDTH - 1) / 2, (HEIGHT - 1) / 2), math.degrees(turn), 1)
                back[:, 2] -= [ahead * HALF, aside * HALF]
                own = cv2.warpAffine(own, back, size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            models.append(own)
        start = guess[every] + np.interp(every, few, np.unwrap(angles - guess[few]))
        rows, _, _ = run(every, start, np.stack(models), False)
    good = rows[:, 2] > GOOD
    if not good.any():
        raise UnreadableFilm(f"{film.name} : la voiture ne s'y reconnaît pas")
    return Turned(rows[good, 0].astype(int), np.unwrap(rows[good, 1]))


def _push(motion: Motion) -> np.ndarray:
    """L'appui, lissé : c'est lui qui fait pencher la voiture."""
    return np.convolve(np.pad(motion.aside, LEANING // 2, mode="edge"), np.ones(LEANING) / LEANING, "valid")


def slip(turned: Turned, time: np.ndarray, frame: np.ndarray, motion: Motion, steering_deg: np.ndarray, angle_of_east: float,
         lean: tuple[float, float] = (0.0, 0.0)) -> tuple[np.ndarray, np.ndarray]:
    """(angle de glisse, vitesse de lacet) à chaque image du replay, en radians. `time` : l'instant de chaque image du film où l'angle a
    été lu. `lean` : ce que donne `leaning`."""
    heading = np.interp(frame, time, angle_of_east - turned.angle) - lean[0] * motion.camber - lean[1] * _push(motion)
    heading = polynomial(heading, 9, 2, 0, DT)
    gap = np.angle(np.exp(1j * (motion.direction - heading)))
    straight = (np.abs(motion.aside) < STRAIGHT_ACCEL) & (np.abs(steering_deg) < STRAIGHT_WHEEL) & (frame > time[0]) & (frame < time[-1])
    gap -= np.median(gap[straight])
    around = np.lib.stride_tricks.sliding_window_view(np.pad(gap, 3, mode="edge"), 7)
    return polynomial(np.median(around, 1), 13, 2, 0, DT), polynomial(heading, 9, 2, 1, DT)


def leaning(read: np.ndarray, truth: np.ndarray, motion: Motion) -> tuple[float, float]:
    """Vue d'en haut, une voiture qui penche semble tourner, son toit n'étant pas au-dessus de ses roues : de combien, en radians par
    unité de dévers et par m/s² d'appui. Tiré d'un de mes tours, dont je sais la glisse."""
    error = np.angle(np.exp(1j * (truth - read)))
    kept = (motion.speed > LEARN_SPEED) & (np.abs(error) < LEARN_LIMIT)
    terms = np.stack([motion.camber, _push(motion), np.ones(len(error))], 1)
    for _ in range(3):
        fit = np.linalg.lstsq(terms[kept], error[kept], rcond=None)[0]
        rest = np.abs(error - terms @ fit)
        kept = (motion.speed > LEARN_SPEED) & (rest < 6 * np.median(rest[kept]))
    return float(fit[0]), float(fit[1])
