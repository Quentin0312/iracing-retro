"""Les films que mes caméras de mesure prendraient d'une voiture simulée (tests/simulated_circuit.py), sur un bitume inventé.

Comme iRacing : l'image reste orientée comme le circuit, la voiture en est le centre, chaque image montre le replay un peu avant son
numéro, et le film commence et finit sur une autre vue.
"""
from pathlib import Path

import cv2
import numpy as np

from iretro.formats import CarFrames
from iretro.other_driver.filters import polynomial
from iretro.other_driver.recording import DT, Recording, wheel_of_others
from iretro.seen_laps.film import Film
from iretro.seen_laps.ground import compass
from iretro.seen_laps.place import USUAL_DELAY
from iretro.track_frame import plane
from tests.simulated_circuit import ORIGIN

WIDTH, HEIGHT = 1920, 1080
PX_PER_M, EAST = 142.8, 0.6         # au sol, image entière ; angle de l'est dans l'image
CAR_M = 4.2, 1.8
BEFORE, AFTER = 12, 6               # images d'une autre vue, au début et à la fin
CAR = 5


def asphalt(size: int = 2048) -> np.ndarray:
    """Un bitume : du grain, quelques taches ; il se répète, comme celui du jeu."""
    rng = np.random.default_rng(4)
    grain = cv2.GaussianBlur(rng.normal(0, 1, (size, size)).astype(np.float32), (0, 0), 2.5)
    stains = cv2.GaussianBlur(rng.normal(0, 1, (size, size)).astype(np.float32), (0, 0), 14)
    grey = 105 + 24 * grain / grain.std() + 12 * stains / stains.std()
    return cv2.cvtColor(np.clip(grey, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def body() -> tuple[np.ndarray, np.ndarray]:
    """Une voiture vue d'en haut, nez à droite, et où elle est dans son image."""
    long, wide = (round(m * PX_PER_M) for m in CAR_M)
    image = np.zeros((wide + 40, long + 40, 3), np.uint8)
    cv2.rectangle(image, (20, 20), (20 + long, 20 + wide), (40, 60, 190), -1)
    for left, right, colour in ((.10, .22, (30, 30, 30)), (.30, .42, (25, 25, 25)), (.58, .72, (20, 20, 20)), (.90, .97, (220, 220, 220))):
        cv2.rectangle(image, (20 + round(left * long), 45), (20 + round(right * long), wide - 5), colour, -1)
    cv2.line(image, (20, 20 + wide // 3), (20 + long, 20 + wide // 3), (230, 230, 230), 8)
    solid = np.zeros(image.shape[:2], np.float32)
    solid[20:21 + wide, 20:21 + long] = 1
    return image, solid


class Filmed:
    """Une séance simulée, et de quoi en filmer un morceau : une image du replay par ligne de l'enregistrement."""

    def __init__(self, recording: Recording):
        self.recording = recording
        self.place = plane(recording.lat, recording.lon, ORIGIN)
        way = polynomial(self.place, 9, 2, 1, DT)
        self.heading = np.unwrap(np.arctan2(way[:, 1], way[:, 0])) - recording.slip

    def frames(self, first: int, last: int) -> CarFrames:
        """Ce que le SDK donnerait d'elle, si elle était à un autre pilote."""
        s, k = self.recording.seen, np.arange(first - BEFORE - 4, last + AFTER + 4)
        return CarFrames({}, k.tolist(), s.t[k].tolist(), {CAR: {
            "lap_pct": np.round(np.mod(s.x[k] / s.length_m, 1), 7).tolist(), "steering_deg": wheel_of_others(s.steering_deg[k]).tolist(),
            "gear": s.gear[k].astype(int).tolist(), "track_surface": s.surface[k].astype(int).tolist(), "lap": s.lap[k].astype(int).tolist()}})

    def _film(self, path: Path, first: int, last: int, picture, size, forgotten: tuple[int, ...] = ()) -> Film:
        """Les images `first` à `last` du replay, entre deux bouts d'une autre vue. `forgotten` : celles que la vidéo a oubliées, telles
        que film.some les rend : celle d'après à leur place."""
        out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 60, size)
        other = np.random.default_rng(9).integers(0, 255, (9, 16, 3), np.uint8)
        other = cv2.resize(other, size, interpolation=cv2.INTER_NEAREST)
        for k in range(first - BEFORE, last + AFTER):
            out.write(picture(k + (k in forgotten) + USUAL_DELAY) if first <= k < last else other)
        out.release()
        return Film(path, self.frames(first, last), CAR, (first, last))

    def above(self, path: Path, first: int, last: int, forgotten: tuple[int, ...] = ()) -> Film:
        """Prise à la verticale."""
        ground, (car, solid) = asphalt(), body()
        axes, centre = compass(EAST), np.array([(WIDTH - 1) / 2, (HEIGHT - 1) / 2])
        middle, rows = np.array([(car.shape[1] - 1) / 2, (car.shape[0] - 1) / 2]), np.arange(len(self.place))

        def picture(at):
            place = np.array([np.interp(at, rows, c) for c in self.place.T]) * PX_PER_M
            shown = cv2.warpAffine(ground, np.c_[axes, np.mod(place - axes @ centre, len(ground))], (WIDTH, HEIGHT),
                                   flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_WRAP)
            angle = EAST - np.interp(at, rows, self.heading)
            turn = np.array([[np.cos(angle), np.sin(angle)], [-np.sin(angle), np.cos(angle)]])
            onto = np.c_[turn, middle - turn @ centre]
            inside = cv2.warpAffine(solid, onto, (WIDTH, HEIGHT), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)[..., None]
            drawn = cv2.warpAffine(car, onto, (WIDTH, HEIGHT), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
            return np.round(shown * (1 - inside) + drawn * inside).astype(np.uint8)

        return self._film(path, first, last, picture, (WIDTH, HEIGHT), forgotten)

    def behind(self, path: Path, first: int, last: int, lit, wide: int = 300, aside=lambda at: 0, body=lambda at: (120, 90, 40),
               under=None) -> Film:
        """Prise de derrière : la voiture ne bouge presque pas, le décor défile. `lit` : ses feux sont allumés, à chaque image du replay.
        `wide` : sa largeur ; `aside` : de combien elle se décale en virage, à une image du replay. Ses feux s'écartent alors de leur place.
        `body` : la couleur de sa carrosserie, à une image du replay ; `under` : celle de ce qui est juste sous ses feux, si elle diffère."""
        scenery, noise = cv2.resize(asphalt(), (1600, 540)), np.random.default_rng(2)

        def picture(at):
            image = np.roll(scenery, round(at * 23), axis=1)[:, :960].copy()
            shift = round(aside(at))
            x, y = (960 - wide) // 2 + shift + noise.integers(-2, 3), 230 + noise.integers(-2, 3)
            cv2.rectangle(image, (x, y), (x + wide, y + 190), body(at), -1)
            cv2.rectangle(image, (x + 60, y + 20), (x + wide - 60, y + 80), (30, 25, 20), -1)
            cv2.rectangle(image, (x + wide // 2 - 40, y + 130), (x + wide // 2 + 40, y + 165), (235, 235, 235), -1)
            for left in (15 + shift // 8, wide - 55 + shift // 8):
                cv2.rectangle(image, (x + left, y + 122), (x + left + 40, y + 147), (under or body)(at), -1)
                cv2.rectangle(image, (x + left, y + 95), (x + left + 40, y + 120), (30, 30, 255) if lit[round(at)] else (25, 25, 110), -1)
            return image

        return self._film(path, first, last, picture, (960, 540))
