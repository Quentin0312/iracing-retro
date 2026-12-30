"""Ce que mes courses apprennent d'une voiture sur un circuit, avant d'y lire un autre pilote : le repère de la piste, le lien du
mouvement aux pédales, les repères de la voiture.

Rien ne vient de la course à lire : mon propre tour y sert de contrôle, il ne doit rien avoir appris à la lecture. Une exception, pour les
autres seulement : leurs gestes se jugent avec les repères qui jugent les miens dans cette course. Deux tours ne se comparent que là.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import islice
from pathlib import Path

import numpy as np

from ..course_data.metadata import WET_FROM
from ..formats import DRIVING, TELEMETRY
from ..other_driver.recording import Recording
from ..other_driver.track import Track
from ..other_driver.track import learn as learn_track
from ..telemetrie import extraction, references
from ..telemetrie.ibt import Ibt
from ..telemetrie.signals import Signals
from . import pedals

RECORDINGS = 5              # les plus proches de la course : assez de tours pour les pédales, sans y passer la nuit
LEAST_RECORDS = 5 * 60 * 60     # cinq minutes : moins, il n'y a pas deux tours entiers
WRONG_PEDALS = 0.10         # part du temps où une de mes séances, mise de côté, est relue avec la mauvaise pédale : 4 % d'habitude
RARELY = 0.01               # part du temps où je dépasse l'adhérence retenue comme la mienne


class NotEnoughKnown(RuntimeError):
    """Mes autres séances ne suffisent pas à lire un autre pilote avec cette voiture sur ce circuit."""


@dataclass(frozen=True)
class CarReferences:
    """Ce que cette voiture sait faire, mesuré sur mes courses avec elle."""
    measured: dict
    front_weight: float | None
    max_lat: float
    max_braking: float
    grip: float                 # rapportée à la charge : voir load


@dataclass(frozen=True)
class Knowledge:
    track: Track
    pedals: pedals.Pedals


def _of(course: dict, key: str):
    return (course.get(key) or {}).get("id")


def dry(recording: Path) -> bool:
    """La piste était sèche d'un bout à l'autre de cet enregistrement."""
    with Ibt(recording) as ibt:
        return max(ibt.voies(["TrackWetness"]).get("TrackWetness") or [0]) < WET_FROM


def other_recordings(course: dict) -> list[Path]:
    """Mes enregistrements au sec avec la même voiture sur le même circuit, hors de cette course : les plus proches d'elle."""
    day, mine, found = datetime.fromisoformat(course["date"]).astimezone(), extraction.trouver(course), []
    for path in extraction.dossier_ibt_defaut().glob("*.ibt"):
        about = extraction.infos(path, sessions=False) if path not in mine else None
        if (about and about["circuit_id"] == _of(course, "circuit") and about["car_id"] == _of(course, "voiture")
                and about["enregistrements"] >= LEAST_RECORDS):
            found.append((abs((about["date"] or datetime.min.replace(tzinfo=timezone.utc)) - day), path))
    nearest = list(islice((path for _, path in sorted(found) if dry(path)), RECORDINGS))
    if not nearest:
        raise NotEnoughKnown("aucune autre de mes séances au sec avec cette voiture sur ce circuit")
    return nearest


def load(measured: dict, speed: np.ndarray) -> np.ndarray:
    """De combien l'appui charge la voiture à cette vitesse, en m/s, par rapport à l'arrêt : comme signals.py pour le freinage."""
    return np.maximum(0.3, 1 + measured.get("aero_per_ms2", 0.0) * speed ** 2)


def _grip(mine: Signals) -> float:
    held = np.hypot(mine.lat, mine.lon) / load(mine.car, np.array(mine.speed) / 3.6)
    return float(np.quantile(held[np.array(mine.valid, bool)], 1 - RARELY))


def _references(folders: list[Path], measured: dict) -> CarReferences:
    """`measured`, avec l'adhérence et le freinage que j'ai atteints dans ces courses."""
    weights = [DRIVING.read(folder)["car"]["vehicle"].get("front_weight") for folder in folders]
    seen = [Signals(TELEMETRY.read(folder)["channels"], weight) for folder, weight in zip(folders, weights)]
    for signals in seen:
        signals.use_car(measured)
    return CarReferences(measured, weights[0], *(statistics.median(getattr(s, name) for s in seen) for name in ("max_lat", "max_braking")),
                         statistics.median(map(_grip, seen)))


def car_references(folder: Path, course: dict, same_race: bool) -> CarReferences:
    """Les repères de la voiture. `same_race` : ceux qui jugent mes gestes dans cette course, si elle en a. Sinon, ceux de mes autres
    courses avec elle."""
    folder = Path(folder).resolve()
    own = (DRIVING.read(folder) or {}).get("car") or {}
    if same_race and own.get("measured") and TELEMETRY.path(folder).is_file():
        return _references([folder], own["measured"])
    root = folder.parent.parent
    measured, _, races = references.complete(root, {"id": _of(course, "voiture")}, course["id"], None)
    if measured is None:
        raise NotEnoughKnown("aucune autre course avec cette voiture n'a donné ses repères")
    return _references([root / "courses" / name for name in races], measured)


def learn(recordings: list[Recording], origin: tuple[float, float]) -> Knowledge:
    """`origin` : le point que le replay donne comme celui du circuit."""
    track = learn_track(recordings, origin)
    link = pedals.learn(recordings, track)
    if link.wrong > WRONG_PEDALS:
        raise NotEnoughKnown(f"le mouvement de cette voiture ne dit pas assez bien mes propres pédales ({100 * link.wrong:.0f} % du temps mal lu)")
    return Knowledge(track, link)
