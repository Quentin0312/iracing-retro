"""Toutes les voitures, image par image (`car_frames.jsonl.gz`) : docs/format-car-frames.md.

Relevé pendant le filmage de la course par `iretro.iracing.car_recorder`. Une ligne JSON par enregistrement, chacune
avec un champ « type » :
  header   première ligne : format, version, version d'iRacing, session de course ;
  frames   une demi-seconde de course, en colonnes : numéro de chaque image, temps de session, et une suite de
           valeurs par voiture présente.

`CarFramesWriter` prépare le fichier en mémoire, déjà compressé : rien sur le disque avant `save`.
`read_car_frames` rend les colonnes d'un bout à l'autre de la course.
"""
from __future__ import annotations

import gzip
import io
import json
import zlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from .core import Format, dumps, read_file, write_bytes_atomic

LINE_HEADER, LINE_FRAMES = "header", "frames"
RATE_HZ = 60                 # images du replay par seconde de course

CAR_FRAMES = Format(name="iretro.car-frames", version="1.0", filename="car_frames.jsonl.gz", page="format-car-frames.md")

# Les colonnes d'une voiture, et ce qu'iRacing y met quand elle n'est pas dans le décor.
COLUMNS = {"lap_pct": -1.0, "steering_deg": 0.0, "gear": -1, "track_surface": -1, "lap": -1}


class CarFramesWriter:
    """Le fichier en train de se faire, compressé en mémoire ligne après ligne."""

    def __init__(self, session_num: int, iracing: dict):
        self.frames = 0
        self.cars: set[int] = set()
        self._gzip = zlib.compressobj(6, zlib.DEFLATED, zlib.MAX_WBITS | 16)      # 16 : un fichier .gz complet
        self._parts: list[bytes] = []
        self._line({"type": LINE_HEADER, **CAR_FRAMES.stamp({"iracing": iracing, "session_num": session_num, "rate_hz": RATE_HZ})})

    def _line(self, obj: dict) -> None:
        self._parts.append(self._gzip.compress(dumps(obj, compact=True) + b"\n"))

    def add(self, frame: list[int], t: list[float], cars: dict[int, dict[str, list]]) -> None:
        """Des images qui se suivent : `cars[car_idx][colonne]` a une valeur par image de `frame`."""
        self._line({"type": LINE_FRAMES, "frame": frame, "t": t, "cars": cars})
        self.frames += len(frame)
        self.cars |= cars.keys()

    def save(self, where: str | Path) -> Path:
        """Écrit le fichier d'un coup. Rien ne s'y ajoute ensuite."""
        return write_bytes_atomic(CAR_FRAMES.path(where), b"".join([*self._parts, self._gzip.flush()]))


@dataclass
class CarFrames:
    """Le relevé d'une course : `cars[car_idx][colonne][i]` va avec l'image `frame[i]`. Les images se suivent dans l'ordre
    du replay, sans double ; une image que personne n'a pu lire n'y est pas."""
    header: dict
    frame: list[int]
    t: list[float]
    cars: dict[int, dict[str, list]]


def read_car_frames(where: str | Path, cars: Iterable[int] | None = None) -> CarFrames | None:
    """Le relevé d'une course (dossier ou fichier), pour toutes les voitures ou seulement celles de `cars` ; une voiture
    jamais vue n'y est pas. None s'il est absent, abîmé ou d'une version que l'outil ne sait pas lire.

    Une voiture sortie du décor garde ses images, avec les valeurs de COLUMNS ; une colonne que cet iRacing ne donnait
    pas vaut None."""
    wanted = None if cars is None else set(cars)
    out = CarFrames({}, [], [], {})
    try:
        with gzip.open(io.BytesIO(read_file(CAR_FRAMES.path(where))), "rt", encoding="utf-8") as lines:
            out.header = CAR_FRAMES.check(json.loads(next(lines, "")))
            for line in lines:
                block = json.loads(line)
                if block["type"] == LINE_FRAMES:
                    _extend(out, block, wanted)
    except (OSError, ValueError, EOFError, zlib.error):
        return None
    _in_order(out)
    return out


def _extend(out: CarFrames, block: dict, wanted: set[int] | None) -> None:
    before, n = len(out.frame), len(block["frame"])
    seen = {int(idx): columns for idx, columns in block["cars"].items() if wanted is None or int(idx) in wanted}
    for idx in seen.keys() - out.cars.keys():
        out.cars[idx] = {name: [absent] * before for name, absent in COLUMNS.items()}
    for idx, car in out.cars.items():
        for name, absent in COLUMNS.items():
            car[name] += seen[idx].get(name, [None] * n) if idx in seen else [absent] * n
    out.frame += block["frame"]
    out.t += block["t"]


def _in_order(out: CarFrames) -> None:
    """Le replay a pu revenir en arrière pendant le relevé : images remises dans l'ordre, la première lecture gardée."""
    first: dict[int, int] = {}
    for i, frame in enumerate(out.frame):
        first.setdefault(frame, i)
    order = [first[frame] for frame in sorted(first)]
    if order == list(range(len(out.frame))):
        return
    out.frame, out.t = [out.frame[i] for i in order], [out.t[i] for i in order]
    for car in out.cars.values():
        for name, values in car.items():
            car[name] = [values[i] for i in order]
