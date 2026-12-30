"""D'un film à un tour : tout ce qu'une voiture a fait, au même format que mon tour tiré de ma télémétrie.

Chaque tour se lit sur un des miens, filmé dans le même replay : je sais où j'y étais et comment la voiture y penchait.

Le calcul des phases, des rapports et des techniques est celui de mon tour (driven_lap, telemetrie.techniques) : seules les voies
d'entrée changent. Les repères de la voiture (adhérence, équilibre) sont ceux de mes autres courses avec elle.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..driven_lap import driven_lap
from ..other_driver.recording import ON_TRACK, RATE, Recording
from ..other_driver.track import G, Track
from ..telemetrie.signals import Signals
from ..telemetrie.techniques import detect
from . import car_picture, heading, lights
from .film import Film, UnreadableFilm
from .knowledge import CarReferences
from .motion import Motion, motion
from .path import Path, trace
from .pedals import Pedals
from .place import USUAL_DELAY, Camera, Placed, mine, other, rows_of, under

BRAKING, FLAT_OUT, STRAIGHT = 0.35, 0.90, 1.5       # pédales lues, m/s² : moments sûrs, qui apprennent où sont les feux stop


@dataclass(frozen=True)
class Drive:
    """Ce qu'une voiture a fait, à chaque image du replay."""
    path: Path
    motion: Motion
    steering_deg: np.ndarray
    gear: np.ndarray
    throttle: np.ndarray
    brake: np.ndarray
    slip: np.ndarray            # radians, de là où elle pointe à là où elle va
    yaw_rate: np.ndarray        # radians par seconde


@dataclass(frozen=True)
class Reference:
    """Un de mes tours, filmé : celui sur lequel les autres se lisent."""
    placed: Placed
    camera: Camera
    lean: tuple[float, float]


def _turned(film: Film, track: Track, camera: Camera, workers: int) -> heading.Turned:
    """L'angle de la voiture dans chaque image, cherché autour de celui de la piste sous elle."""
    guess = camera.angle_of_east - track.direction(np.interp(np.arange(film.count) + film.offset, *film.progress(track.length_m)))
    return heading.read(film, guess, car_picture.take(film, guess), workers)


def _moving(film: Film, placed: Placed, turned: heading.Turned, track: Track):
    """(trajectoire, mouvement, volant, rapport, instant des images où l'angle de la voiture a été lu)"""
    path = trace(placed.place[placed.seen], placed.under.x[placed.seen], film, track)
    told, here = film.seen(track.length_m), path.frame - film.frames.frame[0]
    return (path, motion(path, track), told.steering_deg[here], np.round(told.gear[here]).astype(int),
            np.interp(turned.frame, placed.under.frame, placed.time))


def reference(film: Film, recording: Recording, track: Track, camera: Camera, workers: int) -> Reference:
    """Le tour de référence, tiré du film d'un de mes tours et de mon enregistrement. `camera` : à peu près."""
    turned = _turned(film, track, camera, workers)
    placed, camera = mine(under(film, turned, track, camera), film, recording, track, camera, workers)
    path, moving, steering, _, time = _moving(film, placed, turned, track)
    read, _ = heading.slip(turned, time, path.frame, moving, steering, camera.angle_of_east)
    return Reference(placed, camera, heading.leaning(read, recording.slip[path.frame + rows_of(film, recording)], moving))


def _lit(rear: Film, frame: np.ndarray, moving: Motion, raw: np.ndarray, workers: int) -> np.ndarray | None:
    """Feux stop allumés ou non, à chaque image du replay ; None si la voiture n'en a pas."""
    at, (throttle, brake) = frame - rear.offset - USUAL_DELAY, raw.T
    shown, flat_out = np.round(at).astype(int), throttle > FLAT_OUT
    lit = lights.read(rear, shown[brake > BRAKING], shown[flat_out], shown[flat_out & (np.abs(moving.aside) < STRAIGHT)], workers)
    if lit is None:
        return None
    known = np.isfinite(lit)
    return lights.on_time(np.interp(at, np.arange(rear.span.start, rear.span.stop)[known], lit[known]) > 0.5, brake)


def read(film: Film, rear: Film | None, against: Reference, track: Track, pedals: Pedals, workers: int) -> tuple[Drive, Placed]:
    """Ce qu'a fait la voiture d'un film, lu sur mon tour. `rear` : la même, vue de derrière, pour ses feux stop."""
    camera = against.camera
    turned = _turned(film, track, camera, workers)
    placed = other(under(film, turned, track, camera), film, against.placed, track, camera, workers)
    path, moving, steering, gear, time = _moving(film, placed, turned, track)
    slip, yaw_rate = heading.slip(turned, time, path.frame, moving, steering, camera.angle_of_east, against.lean)
    raw = pedals.raw(moving, gear, steering)
    lit = None if rear is None else _lit(rear, path.frame, moving, raw, workers)
    return Drive(path, moving, steering, gear, *pedals.read(raw, moving, gear, lit), slip, yaw_rate), placed


def channels(drive: Drive, track: Track, start_time: float) -> dict:
    """Les voies de `telemetrie.json.gz` que ce tour peut remplir. `start_time` : l'heure de session de l'image 0 du replay."""
    p, m, count = drive.path, drive.motion, len(drive.path.frame)
    return {
        "t": (p.frame / RATE + start_time).tolist(), "lap_pct": (np.mod(p.x, track.length_m) / track.length_m).tolist(), "lap": [1] * count,
        "x_m": m.place[:, 0].tolist(), "y_m": m.place[:, 1].tolist(), "speed_kmh": (m.speed * 3.6).tolist(),
        "throttle": drive.throttle.tolist(), "brake": drive.brake.tolist(), "steering_deg": drive.steering_deg.tolist(),
        "gear": [int(g) for g in drive.gear], "track_surface": [ON_TRACK] * count, "on_pit_road": [0] * count,
        "lat_accel_g": (m.aside / G).tolist(), "long_accel_g": (m.ahead * np.sqrt(1 + m.slope ** 2) / G + m.slope).tolist(),
        "vert_accel_g": (1 + track.at(p.x, "load") * m.speed ** 2).tolist(),
        "velocity_x_ms": (m.speed * np.cos(drive.slip)).tolist(), "velocity_y_ms": (m.speed * np.sin(drive.slip)).tolist(),
        "yaw_rate_deg_s": np.degrees(drive.yaw_rate).tolist()}


def lap_times(path: Path, track: Track) -> tuple[float, float]:
    """Les deux passages de la ligne, en images du replay."""
    i = np.flatnonzero(np.diff(np.floor(path.x / track.length_m)) > 0)
    line = np.ceil(path.x[i] / track.length_m) * track.length_m
    at = path.frame[i] + (line - path.x[i]) / (path.x[i + 1] - path.x[i])
    if len(at) < 2:
        raise UnreadableFilm("le film ne montre pas un tour entier")
    return float(at[0]), float(at[-1])


def lap(drive: Drive, track: Track, start_time: float, number: int, official_s: float | None, corners: list[dict], car: CarReferences) -> dict:
    """Le tour, au format commun (docs/format-tour.md)."""
    shown = channels(drive, track, start_time)
    begins, ends = (at / RATE + start_time for at in lap_times(drive.path, track))
    one = {"n": number, "debut_s": begins, "fin_s": ends, "temps_officiel_s": official_s}
    signals = Signals(shown, car.front_weight)
    signals.max_lat = car.max_lat
    signals.use_car(car.measured)
    signals.max_braking = car.max_braking
    return driven_lap(shown, track.length_m, one, detect(signals, track.length_m, [one], corners), track.origin)
