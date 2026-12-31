"""Filmer un tour d'une voiture avec une de mes caméras (camera_set.py), dans un replay ouvert avec elles.

iRacing choisit le jeu de caméras d'un circuit en s'ouvrant, d'après camera.ini : j'y mets le mien juste avant, et tout est remis
ensuite, même si la chaîne est coupée (ecran_capture.mettre_de_cote).

La vidéo est celle d'iRacing, toujours de la même taille et à 60 images par seconde, quoi que dise la configuration : la lecture en
dépend. Elle commence et finit sur une autre vue que celle du tour : ces deux coupes donnent son heure (film.py). Le replay est lu à
sa vitesse normale : à toute autre, iRacing saute des images. Ce que le SDK donne des voitures se relève à côté, comme pendant le
filmage de la course.
"""
from __future__ import annotations

import shutil
import statistics
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ..common import IRACING_VIDEOS, camera_groups
from ..fermeture import sim_ouvert
from ..formats import read_car_frames, read_json, write_json
from ..ini_iracing import modifier_ini
from ..iracing.car_recorder import CarRecorder
from ..iracing.videos import discard_interrupted_capture, new_files, snapshot, snapshot_at, wait_new_file
from ..other_driver.recording import RATE
from ..replay_session import ReplaySession
from . import cut_short, note, race
from .camera_set import ABOVE, CHASE, FILE, SETTINGS, encoded, with_chosen
from .film import FORMAT, Film

LEAD = 240                      # images jouées avant le tour : la vidéo commence jusqu'à 90 images après l'ordre (le premier film est le pire)
MARGIN = 60                     # images filmées par la caméra de mesure avant et après le tour : au bout d'un film, les pédales se lisent mal
AFTER = 120                     # images jouées après la seconde coupe : la vidéo ne garde pas la dernière seconde, entamée
LOADED_S, AGAIN_S = 120.0, 2.0  # le SDK répond avant que le jeu ait fini de charger : un ordre donné trop tôt se perd, il se redonne
THERE_S = 20.0                  # une fois chargé, il va vite : plus long que cela, il ne répond plus
SETTLED_S, SPARE_S = 1.0, 30.0
BEGUN_S = 2 * THERE_S + SETTLED_S + 10  # un film demandé : iRacing en commence la vidéo dans ce délai (le replay, puis la caméra)
NAP_S = 0.002
VIDEO = "film"


class NotFilmed(RuntimeError):
    """Le film n'a pas pu être pris."""


def _check_closed() -> None:
    if sim_ouvert():
        raise NotFilmed("iRacing est déjà ouvert : rien ne se filme pendant qu'il sert")


@contextmanager
def temporary(films: Path, new: bool = True, keep: bool = False, say=print) -> Iterator[None]:
    """Le temps d'une lecture, le dossier de ses films : effacé à la fin, sauf `keep`, avec les vidéos dont le tour n'est pas écrit.
    `new` : ils vont être pris. Une note le désigne alors, et reste si la lecture est tuée net : la suivante, ou l'analyse suivante,
    efface ce qu'elle a laissé."""
    if new:
        _check_closed()
        clean_up(say)
        shutil.rmtree(films, ignore_errors=True)
        write_json(note(), {"films": str(films.resolve())})
    try:
        yield
    finally:
        race.sweep(films.parent)
        if not keep:
            shutil.rmtree(films, ignore_errors=True)
        if new and (keep or not films.exists()):
            note().unlink(missing_ok=True)


def clean_up(say) -> None:
    """Efface ce qu'une lecture tuée net a laissé : ses films, et la vidéo qu'iRacing écrivait, celle du dossier encore vide."""
    if not cut_short():
        return
    films = Path(read_json(note())["films"])
    for folder in films.glob("*/"):
        if not any(folder.iterdir()):
            asked = folder.stat().st_mtime
            before = snapshot_at(IRACING_VIDEOS, asked, asked + BEGUN_S)
            if new_files(IRACING_VIDEOS, before):
                discard_interrupted_capture(IRACING_VIDEOS, before, [], say, "Lecture arrêtée net")
    shutil.rmtree(films, ignore_errors=True)
    race.sweep(films.parent)
    remove_cameras()
    if not films.exists():
        note().unlink()


def _put_settings(track: str) -> None:
    """Mes caméras, pour ce circuit, et la vidéo qu'il me faut, au prochain lancement d'iRacing. `track` : le nom qu'il lui donne
    (« spielberg gp »)."""
    from ..ecran_capture import APP_INI, CAPTURE_ACTIVE, IRACING_DOCS, VIDEO_FRAMERATE, VIDEO_IMG_SIZE, mettre_de_cote
    path = "tracks\\" + track.replace(" ", "\\")
    file = IRACING_DOCS.joinpath("cameras", *path.split("\\"), FILE)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(encoded())
    settings = mettre_de_cote(SETTINGS)
    settings.write_bytes(with_chosen(settings.read_bytes() if settings.exists() else b"", path, f"{path}\\{FILE}"))
    app = mettre_de_cote(APP_INI)
    text = app.read_bytes().decode("utf-8", errors="surrogateescape") if app.exists() else ""
    video = {**CAPTURE_ACTIVE, "videoFramerate": VIDEO_FRAMERATE[RATE], "videoImgSize": VIDEO_IMG_SIZE[FORMAT[:2]]}
    app.write_bytes(modifier_ini(text, "Video", video).encode("utf-8", errors="surrogateescape"))


def remove_cameras() -> None:
    """Retire mon jeu de caméras, et les dossiers restés vides, sur tous les circuits : une lecture coupée net a pu en laisser un."""
    from ..ecran_capture import IRACING_DOCS
    root = IRACING_DOCS / "cameras"
    for file in list(root.rglob(FILE)):
        file.unlink()
        folder = file.parent
        while folder != root and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent


@contextmanager
def opened(replay: str, track: str, say=print) -> Iterator[ReplaySession]:
    """Un replay ouvert avec mes caméras. À la fin, iRacing est refermé et tout est remis."""
    _check_closed()
    session = ReplaySession(say)
    try:
        if session.open(replay, prepare=lambda: _put_settings(track)) is None:
            raise NotFilmed(f"{replay} ne s'ouvre pas")
        _go_to(session.ir, LEAD, LOADED_S)      # il obéit : il a fini de charger, sa fenêtre est là
        session.fill_screen()
        yield session
    finally:
        session.close()
        remove_cameras()


def _obeyed(ir, order, wanted: dict[str, int], within_s: float, otherwise: str) -> None:
    """Donne un ordre à iRacing jusqu'à ce que le SDK réponde `wanted` : un ordre peut se perdre."""
    until, again = time.monotonic() + within_s, 0.0
    while (now := time.monotonic()) < until:
        if now > again:
            again = now + AGAIN_S
            order()
        ir.freeze_var_buffer_latest()
        if all(ir[name] == value for name, value in wanted.items()):
            return
        time.sleep(0.01)
    raise NotFilmed(otherwise)


def _go_to(ir, frame: int, within_s: float) -> None:
    import irsdk

    def jump():
        ir.replay_set_play_speed(0)
        ir.replay_set_play_position(irsdk.RpyPosMode.begin, frame)
    _obeyed(ir, jump, {"ReplayFrameNum": frame}, within_s, f"le replay ne va pas à l'image {frame}")


def _play(ir, number: str, groups: dict[str, int], view: str, rest: str, first: int, last: int) -> tuple[list[int], float]:
    """Joue le tour, vu par `view` pendant qu'il dure et par `rest` autour. Rend les images du replay où la caméra a changé, et à quelle
    heure du PC (perf_counter) serait passée son image 0."""
    cuts, began, on_air, shown, frame = [], [], rest, None, first - LEAD
    until = time.monotonic() + (last - first + 2 * LEAD) / RATE + SPARE_S
    while frame < last + MARGIN + AFTER:
        if time.monotonic() > until:
            raise NotFilmed(f"le replay s'est arrêté à l'image {frame}")
        ir.freeze_var_buffer_latest()
        frame, group = ir["ReplayFrameNum"], ir["CamGroupNumber"]
        ir.unfreeze_var_buffer_latest()
        began.append(time.perf_counter() - frame / RATE)
        if shown not in (None, group):
            cuts.append(frame)
        shown = group
        wanted = view if first - MARGIN <= frame < last + MARGIN else rest
        if wanted != on_air:
            on_air = wanted
            ir.cam_switch_num(number, groups[wanted], 1)
        time.sleep(NAP_S)
    return cuts, statistics.median(began)


def shoot(ir, car: int, view: str, first: int, last: int, folder: Path, say=print) -> Film:
    """Filme les images `first` à `last` du replay avec la caméra `view`. La vidéo et le relevé se rangent dans `folder`, vidé avant."""
    import irsdk
    groups, rest = {g["name"]: g["num"] for g in camera_groups(ir)}, ABOVE if view == CHASE else CHASE
    if missing := {rest, view} - set(groups):
        raise NotFilmed(f"mes caméras ne sont pas chargées : {sorted(missing)}")
    number = next((str(d["CarNumber"]) for d in ir["DriverInfo"]["Drivers"] if d["CarIdx"] == car), None)
    if number is None:
        raise NotFilmed(f"la voiture {car} n'est pas dans ce replay")
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    ir.cam_set_state(irsdk.CameraState.ui_hidden)       # rien par-dessus l'image, et la caméra que je demande
    _go_to(ir, first - LEAD, THERE_S)
    _obeyed(ir, lambda: ir.cam_switch_num(number, groups[rest], 1), {"CamGroupNumber": groups[rest], "CamCarIdx": car}, THERE_S,
            f"iRacing ne passe pas à la caméra {rest}")
    recorder, before = CarRecorder(ir["SessionNum"]), snapshot(IRACING_VIDEOS)
    recorder.start()
    try:
        try:
            time.sleep(SETTLED_S)
            ir.replay_set_play_speed(1)
            ir.video_capture(irsdk.VideoCaptureMode.start_video_capture)
            cuts, began = _play(ir, number, groups, view, rest, first, last)
        finally:
            ir.video_capture(irsdk.VideoCaptureMode.end_video_capture)
            time.sleep(0.3)
            ir.replay_set_play_speed(0)
            recorder.stop()
        video = wait_new_file(IRACING_VIDEOS, before)
    except BaseException:                               # Ctrl+C compris : rien ne reste dans le dossier d'iRacing
        discard_interrupted_capture(IRACING_VIDEOS, before, [], say, "Film interrompu")
        raise
    if video is None:
        raise NotFilmed("iRacing n'a pas écrit de vidéo")
    kept = Path(shutil.move(video, folder / f"{VIDEO}{video.suffix.lower()}"))
    recorder.save(folder, say, "Film")
    frames = read_car_frames(folder, cars=[car])
    if frames is None or len(cuts) != 2:
        raise NotFilmed("les voitures n'ont pas été relevées" if frames is None else f"{len(cuts)} changements de caméra au lieu de 2")
    film = Film(kept, frames, car, (cuts[0], cuts[1]), began)
    if film.format != FORMAT:
        raise NotFilmed("iRacing a filmé en {}x{} à {} images par seconde, pas en {}x{} à {}".format(*film.format, *FORMAT))
    film.keep()
    return film
