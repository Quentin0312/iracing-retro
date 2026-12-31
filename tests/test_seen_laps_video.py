"""La vidéo du tour d'un autre, à regarder à côté du mien (iretro/seen_laps/lap_video.py) : ses images, son son, son heure."""
import shutil
import subprocess
import wave
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from iretro.course_entiere import RETARD_SON_S
from iretro.formats import core
from iretro.other_driver.recording import RATE
from iretro.seen_laps import filming, lap_video, race
from iretro.seen_laps.camera_set import CHASE
from iretro.seen_laps.film import Film, UnreadableFilm

BITS, SIZE = 2 ** np.arange(10), (480, 160)
OFFSET, CUTS = 5000, (5020, 5380)       # l'image 0 de la vidéo montre l'image 5000 du replay
HERTZ = 48000


def numbered(path, count, forgotten):
    """Un film dont chaque image porte son numéro en dix barres. Les images oubliées laissent un trou, comme celles d'iRacing."""
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), RATE, SIZE)
    for k in sorted(set(range(count)) - set(forgotten)):
        out.write(np.repeat(np.repeat((k & BITS > 0)[None, :, None] * np.uint8(255), SIZE[1], 0), SIZE[0] // 10, 1).repeat(3, 2))
    out.release()
    late = "+".join(f"gte(N\\,{k - before})" for before, k in enumerate(forgotten))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-c", "copy", "-bsf:v", f"setts=ts=TS+DURATION*({late})", path.with_name("film.mp4")],
                   check=True)
    film = Film(path.with_name("film.mp4"), None, 5, CUTS, began=100.0)
    film.__dict__["offset"] = OFFSET        # l'heure du film se vérifie ailleurs (test_seen_laps.py)
    return film


def clicks(path, starts):
    """Un son commencé à l'heure `starts` du PC, avec un clic à chaque image du replay multiple de 60, tel qu'il sort d'iRacing : en retard."""
    sound = np.zeros((HERTZ * 9, 2), "<i2")
    for frame in range(0, 9000, 60):
        at = round((100.0 + frame / RATE + RETARD_SON_S + lap_video.OTHERS_LATE_S - starts) * HERTZ)
        if 0 <= at < len(sound) - 50:
            sound[at:at + 50] = 20000
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(HERTZ)
        out.writeframes(sound.tobytes())
    return SimpleNamespace(wav=path, debut=starts, muette=False)


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg absent")
def test_la_video_a_les_images_du_tour_et_son_son(tmp_path):
    film = numbered(tmp_path / "suite.mp4", 400, (2, 90))
    out = lap_video.write(film, 5040, 5340, tmp_path / "seen_lap-5-2.mp4", clicks(tmp_path / "son.wav", 100.0 + 5000 / RATE))
    video, seen = cv2.VideoCapture(str(out)), []
    while (image := video.read()[1]) is not None:
        seen.append(int((image[80, 24::48, 1] > 127) @ BITS))
    video.release()
    assert len(seen) == 300 and [n for n in seen if n != 89] == [n for n in range(40, 340) if n not in (89, 90)], "une image par soixantième"
    assert seen[49:51] == [89, 89], "l'oubliée est remplacée, rien ne se décale"
    heard = subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-ac", "1", "-ar", str(HERTZ), "-f", "s16le", "-"], capture_output=True, check=True)
    loud = np.flatnonzero(np.abs(np.frombuffer(heard.stdout, "<i2").astype(int)) > 5000)
    frames = 5040 + loud[np.r_[True, np.diff(loud) > 2000]] / HERTZ * RATE
    assert frames == pytest.approx([5040, 5100, 5160, 5220, 5280], abs=0.5)
    assert not list(tmp_path.glob("*.part.mp4"))


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg absent")
def test_sans_enregistrement_la_video_garde_le_son_du_film(tmp_path):
    """iRacing jouait ailleurs que sur la sortie virtuelle : c'est sa capture qui l'a entendu."""
    film = numbered(tmp_path / "suite.mp4", 400, (2,))
    silent = lap_video.write(film, 5040, 5160, tmp_path / "seen_lap-5-2.mp4")
    heard = film.video.with_name("entendu.mp4")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", film.video, "-f", "lavfi", "-i", "sine=440", "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-shortest", heard], check=True)
    loud = Film(heard, None, 5, CUTS, began=100.0)
    loud.__dict__["offset"] = OFFSET
    told = [subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", file], capture_output=True, text=True,
                           check=True).stdout.split() for file in (silent, lap_video.write(loud, 5040, 5160, tmp_path / "seen_lap-5-3.mp4"))]
    assert told == [["video"], ["video", "audio"]]


def test_un_arret_demande_pendant_la_compression_n_est_pas_perdu(tmp_path, monkeypatch):
    """Sous Windows, ffmpeg arrêté tient encore son fichier un instant : cette erreur-là aurait pris la place de l'arrêt, et le tour se serait
    refilmé."""
    film = Film(tmp_path / "film.mp4", None, 5, CUTS, began=100.0)
    film.__dict__.update(offset=OFFSET, _told=(1920, 1080, 60, 400))

    def stopped(_):
        raise KeyboardInterrupt

    def held(*_, **__):
        raise PermissionError("ffmpeg le tient encore")
    monkeypatch.setattr(lap_video, "trouver_outils", lambda *_: SimpleNamespace(ffmpeg="ffmpeg", lancer=stopped))
    monkeypatch.setattr(lap_video, "nvenc_available", lambda *_: False)
    monkeypatch.setattr(core, "REPLACE_FOR_S", 0.0)
    monkeypatch.setattr(type(tmp_path), "unlink", held)
    with pytest.raises(KeyboardInterrupt):
        lap_video.write(film, 5040, 5340, tmp_path / "seen_lap-5-2.mp4")


def test_une_video_qui_ne_couvre_pas_le_tour_ne_se_garde_pas(tmp_path):
    film = Film(tmp_path / "film.mp4", None, 5, CUTS, began=100.0)
    film.__dict__.update(offset=OFFSET, _told=(1920, 1080, 60, 400))
    for first, last in ((5010, 5340), (5040, 5390)):
        with pytest.raises(UnreadableFilm, match="tout le tour"):
            lap_video.write(film, first, last, tmp_path / "tour.mp4")


@pytest.mark.parametrize("begins, first, left, last", [
    (6000, 5700, 9000, 12600), (6000, 5700, filming.MARGIN + filming.AFTER + lap_video.EDGE + 66, 12366), (6000, 5700, 0, 12300),
    (400, filming.LEAD + lap_video.EDGE, 9000, 12600), (90, 90, 9000, 12600)])
def test_le_tour_se_filme_en_poursuite_avec_un_peu_de_piste_autour(tmp_path, monkeypatch, begins, first, left, last):
    """`begins` : les images du replay avant le tour, `left` : après. Un premier ou un dernier tour se filme avec la piste qu'il en reste."""
    asked, written = [], []
    ir = {"ReplayFrameNum": 100, "ReplayFrameNumEnd": 12200 + left}
    film = SimpleNamespace(start_time=-2.0)
    monkeypatch.setattr(filming, "shoot", lambda *a: asked.append(a[:-1]) or film)
    monkeypatch.setattr(lap_video, "write", lambda *a: written.append(a) or a[3])
    monkeypatch.setattr(lap_video, "relatif", lambda p: f"courses/une/{p.name}")
    lap = race.Lap(5, False, {"n": 2}, begins, 12300)
    video = lap_video.take(SimpleNamespace(ir=ir, sound=None), lap, tmp_path / "films" / "5-Chase", tmp_path, print)
    assert asked == [(ir, 5, CHASE, first, last, tmp_path / "films" / "5-Chase")]
    assert written == [(film, first, last, tmp_path / "seen_lap-5-2.mp4", None)]
    assert video["path"] == "courses/une/seen_lap-5-2.mp4"
    assert (video["start_s"], video["end_s"]) == tuple(round((at - 0.9) / RATE - 2, 3) for at in (first, last - 1)), "une image montre le replay un peu avant son numéro"
