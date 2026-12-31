"""Le film d'un tour, pris par une de mes caméras (filming.py), et ce que le SDK donnait de la voiture à chaque image du replay.

L'heure du film vient de ses deux coupes : la caméra de mesure passe à l'antenne, puis la rend, à des images du replay qui ont
été notées, et une coupe se voit dans l'image. Jamais du son : celui d'une autre voiture arrive 0,1 à 0,2 s en retard sur son
mouvement, pas celui de la mienne (mesuré le 30/12/2026).

Le numéro d'une image est son heure dans la vidéo, en soixantièmes de seconde, pas son rang : iRacing en oublie parfois une, le plus
souvent la deuxième (13 films sur 70).
"""
from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import cached_property
from multiprocessing import get_context
from pathlib import Path

import cv2
import numpy as np

from ..formats import CarFrames, read_car_frames, read_json, write_json
from ..other_driver.recording import RATE, Seen, seen

WITHIN = 300            # images : entre le début de la vidéo et le premier relevé, au plus tant, dans un sens ou dans l'autre
AROUND = 9              # images voisines : elles disent ce qu'est un changement ordinaire
CLEAR = 1.0             # l'heure retenue doit valoir au moins tant de plus que toute autre (à une image près, elles se valent)
SMALL = 96, 54
EARLY, FAR = 4, 60      # images : une lecture part un peu avant celle qu'elle cherche ; plus près que cela, lire à la suite va plus vite
ABOUT = "film.json"
FORMAT = 1920, 1080, RATE       # la vidéo que la lecture attend : largeur, hauteur, images par seconde


class UnreadableFilm(ValueError):
    """Le film ne dit pas ce qu'il devrait : pas de coupe reconnue, voiture absente..."""


def pool(workers: int) -> ProcessPoolExecutor:
    """De quoi lire un film à plusieurs programmes, chacun reparti de zéro comme sous Windows : sous Linux, une copie de celui-ci
    attendrait sans fin les fils d'OpenCV, qui ne se copient pas."""
    return ProcessPoolExecutor(workers, mp_context=get_context("spawn"))


def some(video: Path, numbers) -> Iterator[np.ndarray]:
    """Les images d'une vidéo dont voici les numéros, du plus petit au plus grand, jusqu'à la fin du film. À la place d'une image
    oubliée, celle d'après.

    OpenCV va à une image d'après leur nombre moyen par seconde : qu'il en manque une seule, et il se trompe d'une image dans toute
    une partie du film. L'heure de l'image lue, elle, est juste."""
    file = cv2.VideoCapture(str(video))
    try:
        at, image = -FAR - 1, None
        for wanted in map(int, numbers):
            if wanted > at + FAR:
                file.set(cv2.CAP_PROP_POS_FRAMES, max(0, int((wanted - EARLY) * file.get(cv2.CAP_PROP_FPS) / RATE)))
            while at < wanted:
                if not file.grab():
                    return
                at, image = round(file.get(cv2.CAP_PROP_POS_MSEC) * RATE / 1000), None
            if image is None:
                _, image = file.retrieve()
            yield image
    finally:
        file.release()


def images(video: Path, first: int, last: int) -> Iterator[np.ndarray]:
    """Les images d'une vidéo, de `first` (compris) à `last` (exclu)."""
    return some(video, range(first, last))


def threes(video: Path, moments, view) -> list[list[np.ndarray]]:
    """Trois images qui se suivent à partir de chacun de ces moments, chacune telle que la rend `view(numéro, image)`."""
    numbers = sorted({int(k) + j for k in moments for j in range(3)})
    seen = {k: view(k, image) for k, image in zip(numbers, some(video, numbers))}
    return [[seen[int(k) + j] for j in range(3)] for k in moments if int(k) + 2 in seen]


@dataclass(frozen=True)
class Film:
    video: Path
    frames: CarFrames           # relevé pendant le filmage
    car: int
    cuts: tuple[int, int]       # images du replay : la caméra du tour prend l'antenne, puis la rend
    began: float | None = None  # l'heure du PC où serait passée l'image 0 du replay ; perdue une fois le film rangé

    @property
    def name(self) -> str:
        return self.video.parent.name

    def keep(self) -> None:
        """Ce qui manque à côté de la vidéo et du relevé pour relire le film plus tard."""
        write_json(self.video.with_name(ABOUT), {"video": self.video.name, "car": self.car, "cuts": list(self.cuts)})

    @classmethod
    def kept(cls, folder: Path) -> Film:
        """Un film rangé dans ce dossier."""
        if not (folder / ABOUT).is_file():
            raise UnreadableFilm(f"{folder.name} : pas de film")
        about = read_json(folder / ABOUT)
        return cls(folder / about["video"], read_car_frames(folder, cars=[about["car"]]), about["car"], tuple(about["cuts"]))

    @cached_property
    def _told(self) -> tuple[float, ...]:
        file = cv2.VideoCapture(str(self.video))
        try:
            return tuple(file.get(what) for what in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FPS, cv2.CAP_PROP_FRAME_COUNT))
        finally:
            file.release()

    @property
    def format(self) -> tuple[int, ...]:
        """Largeur, hauteur, images par seconde."""
        return tuple(map(round, self._told[:3]))

    @property
    def count(self) -> int:
        """Le nombre d'images de la vidéo, avec les oubliées."""
        *_, rate, count = self._told
        return round(count / rate * RATE) if rate else 0

    @cached_property
    def start_time(self) -> float:
        """L'heure de session de l'image 0 du replay."""
        return float(np.median(np.array(self.frames.t) - np.array(self.frames.frame) / RATE))

    @cached_property
    def offset(self) -> int:
        """L'image k de la vidéo montre l'image k + offset du replay : l'heure où les deux coupes tombent sur un saut de l'image.
        Un saut se reconnaît à ses voisines : d'un circuit à l'autre, une coupe change plus ou moins l'image, et le décor aussi.
        PC occupé, une coupe a pu être relevée une image trop tard : une seule des deux, jamais trop tôt. Et iRacing a pu filmer
        une seconde déjà quand le replay part enfin : la vidéo commence alors avant le relevé."""
        start = self.frames.frame[0]
        jump = np.full(self.count + 1, np.nan)
        for at in self.cuts:
            a, b = max(0, at - start - WITHIN), min(self.count, at - start + WITHIN + 2 * AROUND)
            if b > a:
                found = self._jumps(a, b)
                jump[a:a + len(found)] = found
        strength = np.zeros(len(jump))
        for k in np.flatnonzero(np.isfinite(jump)):
            around = np.concatenate([jump[max(0, k - AROUND):max(0, k - 1)], jump[k + 2:k + 1 + AROUND]])
            around = around[np.isfinite(around)]
            if len(around) > 3:
                strength[k] = np.log((jump[k] + 1) / (np.median(around) + 1))
        offsets = np.arange(start - WITHIN, start + WITHIN)

        def shown_at(late: tuple[int, int]) -> np.ndarray:
            at = (np.array(self.cuts) - late)[:, None] - offsets
            return np.where((at >= 0) & (at < self.count), strength[np.clip(at, 0, self.count)], -np.inf).sum(0)    # les deux, ou rien

        shown = np.max([shown_at(late) for late in ((0, 0), (1, 0), (0, 1))], 0)
        best = int(shown.argmax())
        elsewhere = np.abs(np.arange(len(shown)) - best) > 1
        if not shown[best] >= max(shown[elsewhere].max(), 0) + CLEAR:
            raise UnreadableFilm(f"{self.name} : ses changements de caméra ne se voient pas dans la vidéo")
        return int(offsets[best])

    @cached_property
    def span(self) -> range:
        """Les images de la vidéo prises par la caméra du tour."""
        return range(*(int(np.clip(at - self.offset, 0, self.count)) for at in self.cuts))

    def seen(self, length_m: float) -> Seen:
        """La voiture, image par image, telle que le replay la donne."""
        car = self.frames.cars.get(self.car)
        if car is None:
            raise UnreadableFilm(f"{self.name} : la voiture n'était pas dans le décor")
        return seen(self.frames.frame, self.frames.t, car["lap_pct"], car["steering_deg"], car["gear"], car["track_surface"], car["lap"],
                    length_m)

    def progress(self, length_m: float) -> tuple[np.ndarray, np.ndarray]:
        """(images du replay, avancement en mètres) de la voiture, depuis la ligne où commence le tour filmé."""
        x = self.seen(length_m).x
        return np.arange(len(x)) + self.frames.frame[0], x - np.floor(np.median(x) / length_m) * length_m

    def _jumps(self, first: int, last: int) -> np.ndarray:
        """De combien chaque image diffère de la précédente."""
        before, out = None, []
        for image in images(self.video, max(0, first - 1), last):
            small = cv2.resize(image, SMALL, interpolation=cv2.INTER_AREA).astype(np.int16)
            out.append(np.nan if before is None else float(np.abs(small - before).mean()))
            before = small
        return np.array(out[1:] if first > 0 else out)
