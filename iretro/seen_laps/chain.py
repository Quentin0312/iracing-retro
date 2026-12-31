"""D'une course à seen_laps.json : filmer les tours choisis (race.py), les lire (reading.py), garder ceux qui passent les contrôles.
Le tour d'un autre se filme une fois de plus, pour le regarder à côté du mien (lap_video.py)."""
from __future__ import annotations

import os
import re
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
from . import checks, filming, knowledge, lap_video, race, reading
from .camera_set import ABOVE, BEHIND, CHASE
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


def _to_watch(session, take: Take, folder: Path, say) -> dict | None:
    """La vidéo à regarder de ce tour, rangée dans le dossier de la course. Ratée, le tour se lit quand même."""
    for _ in range(TRIES):
        try:
            return lap_video.take(session, take.lap, take.folder, folder, say)
        except (OSError, RuntimeError, UnreadableFilm) as e:        # filming.NotFilmed et un échec de ffmpeg en sont
            say(f"  {e}")
    return None


def _film(takes: list[Take], track: str, folder: Path, say) -> dict[tuple[int, int], dict]:
    """Chaque replay n'est ouvert qu'une fois. Le premier film d'une lecture est celui de mon tour : raté, rien d'autre ne se lirait. Ceux
    de la caméra de poursuite sont à regarder : rend leurs vidéos, (voiture, tour) -> vidéo."""
    videos = {}
    keep_awake(screen=True)
    try:
        for replay, those in groupby(takes, key=lambda take: take.replay):
            with filming.opened(replay, track, say) as session:
                for take in those:
                    car, number = take.lap.car, take.lap.lap["n"]
                    say(f"Film du tour {number} de la voiture {car}, caméra {take.view}")
                    if take.view == CHASE:
                        if video := _to_watch(session, take, folder, say):
                            videos[car, number] = video
                        continue
                    shoot = partial(filming.shoot, session.ir, car, take.view, take.lap.first, take.lap.last, take.folder, say)
                    if not any(_on_time(shoot, say) for _ in range(TRIES)) and take is takes[0]:
                        raise filming.NotFilmed("mon tour ne se laisse pas filmer")
    finally:
        keep_awake()
    return videos


def _watched(replay: str, laps: list[race.Lap], videos: dict, films: Path) -> list[Take]:
    """Les films à prendre pour regarder ces tours : ceux des autres, sauf si leur vidéo est déjà là. Le mien est dans la course entière."""
    return [Take(replay, lap, CHASE, films / f"{lap.car}-{CHASE}") for lap in laps if not lap.me and (lap.car, lap.lap["n"]) not in videos]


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
    films, videos = folder / FILMS, race.videos(folder)
    takes = [Take(mine.replay, mine.lap, ABOVE, films / "reference")]
    takes += [Take(replay, lap, view, films / f"{lap.car}-{view}") for lap in wanted for view in (ABOVE, BEHIND)]
    takes += _watched(replay, wanted, videos, films)
    with filming.temporary(films, film, keep, say):
        if film:
            videos |= _film(takes, course["circuit"]["nom"], folder, say)
        against = reading.reference(Film.kept(films / "reference"), from_ibt(mine.recording, mine.session), known.track, camera, WORKERS)
        say(f"Mon tour {mine.lap.lap['n']} posé sur le circuit")
        corners = ((ANALYSE.read(folder) or {}).get("decoupage") or {}).get("virages") or []
        laps = [{**read, "video": videos.get((lap.car, read["lap"]))}
                for lap, car in zip(wanted, cars) if (read := _read(lap, films, against, known, car, corners, say))]
        if laps:
            track = {"id": course["circuit"]["id"], "name": course["circuit"].get("nom_affiche"),
                     "config": course["circuit"].get("configuration"), "length_m": known.track.length_m, "origin": list(centre)}
            SEEN_LAPS.write(folder, {"race": course["id"], "computed": {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": code_version()},
                                     "track": track, "step_m": STEP_M, "laps": laps})
            say(f"{len(laps)} tour(s) écrit(s) dans {SEEN_LAPS.path(folder).name}")
    return laps


def film_laps(folder: Path, say=print) -> bool:
    """La vidéo des tours des autres déjà lus dans cette course, sans les relire. Rend faux s'il en manque encore une."""
    folder = Path(folder)
    course, doc, videos = COURSE.load(folder), SEEN_LAPS.load(folder), race.videos(folder)
    told = {(car["car_idx"], lap["n"]): lap for car in course["voitures"] for lap in car.get("tours") or []}
    seen = [(lap["car_idx"], lap["lap"]) for lap in doc["laps"] if not lap["me"]]
    films, replay = folder / FILMS, race.replay(course)
    takes = _watched(replay, [race.found(folder, course, car, told[car, number]) for car, number in seen], videos, films)
    if takes and replay is None:
        raise race.NothingToRead("son replay n'est plus là, ou un autre a pris son nom")
    if takes:
        with filming.temporary(films, say=say):
            videos |= _film(takes, course["circuit"]["nom"], folder, say)
            SEEN_LAPS.write(folder, {**doc, "laps": [{**lap, "video": videos.get((lap["car_idx"], lap["lap"]))} for lap in doc["laps"]]})
    return all(lap in videos for lap in seen)
