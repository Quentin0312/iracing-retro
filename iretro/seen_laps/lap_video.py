"""Le tour d'une autre voiture en vidéo, à regarder à côté du mien : la vue de poursuite et le réglage de la course entière, à vitesse
normale, avec le son.

La course entière suit ma voiture, d'un bout à l'autre ; ici, un seul tour, et un peu de piste avant et après.
"""
from __future__ import annotations

from contextlib import nullcontext, suppress
from pathlib import Path

from ..compression import erreurs_de_lecture, options_video
from ..course_entiere import RETARD_SON_S, relatif
from ..ffmpeg import nvenc_available, trouver_outils
from ..formats import remove_file, replace_file
from ..other_driver.recording import RATE
from . import filming
from .camera_set import CHASE
from .film import Film, UnreadableFilm
from .place import USUAL_DELAY
from .race import Lap, video_name

AROUND = 5 * RATE               # images gardées avant et après le tour
EDGE = 10                       # images : aux deux bouts d'un replay, son compteur peut s'arrêter un peu avant
OTHERS_LATE_S = 0.15            # le son d'une autre voiture arrive encore 0,1 à 0,2 s après celui de la mienne (30/12/2026)
KEY = RATE                      # une image entière par seconde : la vidéo saute vite à l'endroit choisi sur la carte


def take(session, lap: Lap, where: Path, folder: Path, say=print) -> dict:
    """Filme ce tour dans un replay ouvert (`filming.opened`) et le range dans `folder`, le dossier de la course : la vidéo, et les heures
    de session de sa première et de sa dernière image. `where` : là où se pose le film dont elle est tirée."""
    from ..enregistreur_son import Enregistreur
    end = session.ir["ReplayFrameNum"] + session.ir["ReplayFrameNumEnd"] - EDGE
    # il a pu commencer ou finir avec ce tour : la piste autour est celle qu'il en reste
    first = min(lap.first, max(lap.first - AROUND, filming.LEAD + EDGE))
    last = max(lap.last, min(lap.last + AROUND, end - filming.MARGIN - filming.AFTER))
    recorder = Enregistreur(session.sound.id, where.with_suffix(".wav")) if session.sound else nullcontext()
    with recorder:              # ne lève jamais : sans le son, la vidéo se fait quand même
        film = filming.shoot(session.ir, lap.car, CHASE, first, last, where, say)
    heard = recorder.prise if session.sound else None
    if heard is None or heard.muette:                   # iRacing jouait ailleurs : sa propre capture a peut-être le son
        say("  vidéo du tour : son de la capture d'iRacing")
        heard = None
    file = write(film, first, last, folder / video_name(lap.car, lap.lap["n"]), heard)
    start_s, end_s = (round(film.start_time + (frame + USUAL_DELAY) / RATE, 3) for frame in (first, last - 1))
    return {"path": relatif(file), "start_s": start_s, "end_s": end_s}


def write(film: Film, first: int, last: int, file: Path, heard=None) -> Path:
    """Les images `first` (comprise) à `last` (exclue) du replay, compressées dans `file`. `heard` : le son enregistré pendant le film
    (enregistreur_son.Prise) ; None pour garder celui du film, s'il en a un."""
    if not (film.span.start <= first - film.offset and last - film.offset <= film.span.stop):
        raise UnreadableFilm(f"{film.name} : la vidéo ne couvre pas tout le tour")
    tools, part = trouver_outils(None, "auto", False), file.with_suffix(".part.mp4")
    sound_in, sound_out = [], ["-map", "0:a:0?"]
    if heard:
        begins = film.began + first / RATE + RETARD_SON_S + OTHERS_LATE_S - heard.debut
        sound_in, sound_out = ["-ss", f"{begins:.3f}", "-i", str(heard.wav)], ["-map", "1:a:0", "-af", "apad", "-shortest"]
    try:
        # un quart d'image d'avance : la première image tombe à zéro, quel que soit l'arrondi. `fps` remet celles qu'iRacing a oubliées
        tools.lancer(["-ss", f"{(first - film.offset - 0.25) / RATE:.5f}", "-i", str(film.video), *sound_in, "-map", "0:v:0",
                      "-vf", f"fps={RATE}", "-frames:v", str(last - first), *options_video(nvenc_available(tools.ffmpeg, "hevc_nvenc")),
                      "-g", str(KEY), *sound_out, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(part)])
        if errors := erreurs_de_lecture(tools, part, lambda _: None):
            raise UnreadableFilm(f"{file.name} : {errors[0]}")
        replace_file(part, file)
    finally:
        with suppress(OSError):         # ffmpeg peut mettre un instant à le lâcher ; une demande d'arrêt ne doit pas s'y perdre
            remove_file(part)
    return file
