"""Mon meilleur tour d'une course et les bords de son circuit : de la télémétrie gardée aux fichiers que l'appli dessine."""
from __future__ import annotations

import time
from pathlib import Path

from ..formats import COURSE, DRIVEN_LAP, DRIVING, TELEMETRY, TRACE, TRACK_EDGES, circuit_folder, read_session
from ..telemetrie.extraction import mes_tours
from ..track_frame import origin
from ..version import code_version
from .edges import measure_edges
from .lap import STEP_M, driven_lap

ALL_MY_DATA, ANY_CAR = "all", "any_car"     # d'où vient un tour : tout ce que j'ai de ma voiture, ou ce qu'un replay donne de n'importe laquelle
MY_LAPS, CAMERA = "my_laps", "camera"       # d'où viennent les bords
EDGE_RACES = 20                             # mes courses les plus récentes sur le circuit : assez pour ses bords


class NoTelemetry(FileNotFoundError):
    """La course n'a pas de télémétrie, ou pas de quoi y situer un tour."""


def best_lap(course: dict) -> dict | None:
    """Mon meilleur tour de la course, celui que toute l'appli montre (`resume.meilleur_tour_n`) ; None sans tour propre."""
    me = (course.get("pilote") or {}).get("car_idx")
    mine = next((car for car in course.get("voitures") or [] if car.get("car_idx") == me), {})
    n = (mine.get("resume") or {}).get("meilleur_tour_n")
    return next((lap for lap in mes_tours(course) if lap["n"] == n), None)


def _track(folder: Path, course: dict, telemetry: dict) -> dict:
    point = origin(read_session(TRACE.path(folder)))
    if point is None:
        raise NoTelemetry(f"la trace de {folder.name} ne dit pas où est le circuit")
    mine, seen = telemetry.get("track") or {}, course.get("circuit") or {}
    track = {key: mine.get(key) or seen.get(name) for key, name in (("id", "id"), ("name", "nom_affiche"), ("config", "configuration"), ("length_m", "longueur_m"))}
    if not track["length_m"]:
        raise NoTelemetry(f"longueur du circuit de {folder.name} inconnue")
    return {**track, "origin": list(point)}


def _my_film(folder: Path, mine: dict, lap: dict) -> dict | None:
    """Le film de mon tour, fait à part, que le fichier d'avant portait déjà : un nouveau calcul du même tour le garde."""
    before = DRIVEN_LAP.read(folder) or {}
    return next((old.get("video") for old in before.get("laps") or [] if (old["car_idx"], old["lap"]) == (mine["car_idx"], lap["lap"])), None)


def analyse_folder(folder: Path, write: bool = True) -> dict:
    """driven_lap.json d'une course dont la télémétrie est extraite, et les bords de son circuit remis à jour."""
    folder = Path(folder)
    course, telemetry = COURSE.load(folder), TELEMETRY.read(folder)
    driving = DRIVING.read(folder)
    if telemetry is None or driving is None:
        raise NoTelemetry(f"pas de télémétrie dans {folder}")
    channels, track = telemetry["channels"], _track(folder, course, telemetry)
    lap = best_lap(course)
    covered = lap is not None and channels["t"][0] <= lap["debut_s"] and lap["fin_s"] <= channels["t"][-1]
    mine = [driven_lap(channels, track["length_m"], lap, driving.get("techniques") or [], tuple(track["origin"]))] if covered else []
    doc = {"race": course.get("id") or folder.name,
           "computed": {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": code_version()},
           "track": track, "step_m": STEP_M,
           "laps": [{"car_idx": course["pilote"]["car_idx"], "me": True, "data": ALL_MY_DATA, **one,
                     "video": _my_film(folder, course["pilote"], one)} for one in mine]}
    if write:
        update_edges(folder.resolve().parent.parent, track)     # d'abord : le tour écrit dit que tout est fait
        DRIVEN_LAP.write(folder, doc)
    return doc


def _races_on(root: Path, track_id) -> list[Path]:
    """Mes courses sur un circuit qui ont une télémétrie, de la plus récente à la plus ancienne."""
    folders = [path.parent for path in Path(root).glob(f"courses/*/{TELEMETRY.filename}")]
    here = [(course.get("date") or "", folder) for folder in folders if (course := COURSE.read(folder)) and (course.get("circuit") or {}).get("id") == track_id]
    return [folder for _, folder in sorted(here, key=lambda x: (x[0], x[1].name), reverse=True)]


def update_edges(root: Path, track: dict) -> dict | None:
    """Les bords d'un circuit, refaits de mes courses qui y ont une télémétrie. Des bords vus par la caméra valent mieux : ils restent."""
    where = circuit_folder(root, track["id"])
    known = TRACK_EDGES.read(where)
    if known and known["source"] == CAMERA and known["track"]["origin"] == track["origin"]:
        return known
    races, channels = [], []
    for folder in _races_on(root, track["id"])[:EDGE_RACES]:
        ch = (TELEMETRY.read(folder) or {}).get("channels") or {}
        if all(ch.get(name) for name in ("lap_pct", "lat", "lon", "speed_kmh", "track_surface", "surface_material", "on_pit_road", "lap")):
            races.append(folder.name)
            channels.append(ch)
    found = measure_edges(channels, track["length_m"], tuple(track["origin"])) if channels else None
    if found is None:
        return None
    doc = {"track": track, "source": MY_LAPS, "races": races, **found}
    TRACK_EDGES.write(where, doc)
    return doc


def is_up_to_date(folder: Path) -> bool:
    """driven_lap.json est à la version actuelle, et plus récent que ce dont il est tiré."""
    return DRIVEN_LAP.up_to_date(folder, [f.path(folder) for f in (COURSE, TELEMETRY, DRIVING)])
