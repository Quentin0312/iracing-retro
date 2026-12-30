"""D'une course à seen_laps.json : filmer les tours choisis (race.py), les lire (reading.py), garder ceux qui passent les contrôles."""
from __future__ import annotations

import os
import re
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from itertools import groupby
from pathlib import Path

from ..awake import keep_awake
from ..driven_lap import STEP_M
from ..formats import ANALYSE, COURSE, SEEN_LAPS, TELEMETRY, TRACE, read_session
from ..other_driver.recording import from_ibt
from ..track_frame import origin
from ..version import code_version
from . import checks, filming, knowledge, race, reading
from .camera_set import ABOVE, BEHIND
from .film import Film, UnreadableFilm
from .place import USUAL_PX_PER_M, Camera

FILMS = "seen_laps_films"           # dans le dossier de la course, le temps de les lire
WORKERS = max(1, (os.cpu_count() or 2) * 5 // 8)
TRIES = 2                           # un film raté est repris, tant qu'iRacing est ouvert
ANY_CAR = "any_car"                 # d'où vient un tour : ce qu'un replay donne de n'importe quelle voiture


@dataclass(frozen=True)
class Take:
    """Un film à prendre : le replay, le tour, la caméra, et le dossier où il se range."""
    replay: str
    lap: race.Lap
    view: str
    folder: Path


def _camera(session: dict) -> Camera:
    """La vue à la verticale, à peu près : l'image reste orientée comme les axes d'iRacing, dont il dit l'angle au nord (« 1.5876 rad »)."""
    north = re.match(r"\s*(-?\d+(?:\.\d+)?)", str((session.get("WeekendInfo") or {}).get("TrackNorthOffset")))
    if not north:
        raise race.NothingToRead("la trace ne dit pas où est le nord du circuit")
    return Camera(USUAL_PX_PER_M, -float(north[1]))


def _wanted(folder: Path, course: dict, control: bool) -> list[race.Lap]:
    """Les tours à lire : le mien d'abord, s'il sert de contrôle ou si ma télémétrie manque, puis celui du plus rapide."""
    if race.was_wet(course):
        raise race.NothingToRead("la piste était mouillée : ce que j'ai appris de la voiture vaut au sec")
    mine = control or not TELEMETRY.path(folder).is_file()      # sans elle, le plus rapide n'aurait rien à quoi se comparer
    laps = [(race.me(course), lap) for lap in race.clean_laps(course, race.me(course))[:1] if mine]
    if quickest := race.fastest(course):
        laps.append(quickest)
    if not laps:
        raise race.NothingToRead("personne n'a fait de tour propre plus rapide que le mien")
    return [race.found(folder, course, car, lap) for car, lap in laps]


def _on_time(take: Callable[[], Film], say) -> Film | None:
    """Le film que rend `take()`, si ses deux changements de caméra s'y voient : il se met à l'heure."""
    try:
        film = take()
        return film if film.span else None
    except (filming.NotFilmed, UnreadableFilm) as e:
        say(f"  {e}")
        return None


def _film(takes: list[Take], track: str, say) -> None:
    """Chaque replay n'est ouvert qu'une fois. Le premier film est celui de mon tour : raté, rien d'autre ne se lirait."""
    keep_awake(screen=True)
    try:
        for replay, those in groupby(takes, key=lambda take: take.replay):
            with filming.opened(replay, track, say) as ir:
                for take in those:
                    say(f"Film du tour {take.lap.lap['n']} de la voiture {take.lap.car}, caméra {take.view}")
                    shoot = partial(filming.shoot, ir, take.lap.car, take.view, take.lap.first, take.lap.last, take.folder, say)
                    if not any(_on_time(shoot, say) for _ in range(TRIES)) and take is takes[0]:
                        raise filming.NotFilmed("mon tour ne se laisse pas filmer")
    finally:
        keep_awake()


def _read(lap: race.Lap, films: Path, against: reading.Reference, known: knowledge.Knowledge, car: knowledge.CarReferences,
          corners: list[dict], say) -> dict | None:
    """Un tour filmé, au format commun ; None s'il ne se lit pas, ou s'il rate un contrôle. Le journal les dit tous."""
    number, official_s = lap.lap["n"], lap.lap.get("temps_officiel_s")
    say(f"Lecture du tour {number} de la voiture {lap.car}")
    behind = _on_time(partial(Film.kept, films / f"{lap.car}-{BEHIND}"), say)       # sans ses feux stop, son mouvement dit encore quand elle freine
    try:
        above = Film.kept(films / f"{lap.car}-{ABOVE}")
        drive, placed = reading.read(above, behind, against, known.track, known.pedals, WORKERS)
        done = checks.check(placed, above, drive, known.track, car, official_s)
    except UnreadableFilm as e:
        say(f"  RATÉ : {e}")
        return None
    for one in done:
        say(f"  {'bon' if one.passed else 'RATÉ'} : {one.name}, {one.value:.3f} pour {one.limit:g} au plus")
    if not all(one.passed for one in done):
        return None
    return {"car_idx": lap.car, "me": lap.me, "data": ANY_CAR,
            **reading.lap(drive, known.track, above.start_time, number, official_s, corners, car)}


def read_race(folder: Path, control: bool = False, film: bool = True, keep: bool = False, say=print) -> list[dict]:
    """Les tours lus et écrits dans seen_laps.json ; aucun, et rien d'écrit, si tous ratent un contrôle. `control` : lire aussi mon
    meilleur tour, même quand ma télémétrie le donne. `film` : faux pour relire des films gardés (`keep`)."""
    folder = Path(folder)
    course, session = COURSE.load(folder), read_session(TRACE.path(folder))
    camera, centre = _camera(session), origin(session)
    if centre is None:
        raise race.NothingToRead("la trace ne dit pas où est le circuit")
    # tout ce qui peut manquer se sait avant d'ouvrir iRacing, ce que vaut la lecture des pédales aussi
    wanted, replay = _wanted(folder, course, control), race.replay(course)
    if film and replay is None:
        raise race.NothingToRead("son replay n'est plus là, ou un autre a pris son nom")
    mine = race.reference(folder, course, besides=next((lap.lap["n"] for lap in wanted if lap.me), None))
    recordings = [from_ibt(path) for path in knowledge.other_recordings(course)]
    cars = [knowledge.car_references(folder, course, same_race=not lap.me) for lap in wanted]
    known = knowledge.learn(recordings, centre)
    say(f"Appris sur {len(recordings)} de mes enregistrements : la bonne pédale {100 * (1 - known.pedals.wrong):.1f} % du temps sur l'un d'eux")
    films = folder / FILMS
    takes = [Take(mine.replay, mine.lap, ABOVE, films / "reference")]
    takes += [Take(replay, lap, view, films / f"{lap.car}-{view}") for lap in wanted for view in (ABOVE, BEHIND)]
    try:
        if film:
            shutil.rmtree(films, ignore_errors=True)
            _film(takes, course["circuit"]["nom"], say)
        against = reading.reference(Film.kept(films / "reference"), from_ibt(mine.recording, mine.session), known.track, camera, WORKERS)
        say(f"Mon tour {mine.lap.lap['n']} posé sur le circuit")
        corners = ((ANALYSE.read(folder) or {}).get("decoupage") or {}).get("virages") or []
        laps = [read for lap, car in zip(wanted, cars) if (read := _read(lap, films, against, known, car, corners, say))]
    finally:
        if not keep:
            shutil.rmtree(films, ignore_errors=True)
    if laps:
        track = {"id": course["circuit"]["id"], "name": course["circuit"].get("nom_affiche"), "config": course["circuit"].get("configuration"),
                 "length_m": known.track.length_m, "origin": list(centre)}
        SEEN_LAPS.write(folder, {"race": course["id"], "computed": {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": code_version()},
                                 "track": track, "step_m": STEP_M, "laps": laps})
        say(f"{len(laps)} tour(s) écrit(s) dans {SEEN_LAPS.path(folder).name}")
    return laps
