"""Compression : aucune originale supprimée sans copie complète, relue en entier ; rien qui traîne.

Vraies petites vidéos (ffmpeg). Les coupures autour du manifeste sont dans test_lot.py.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from iretro import compression as co
from iretro import course_entiere as ce
from iretro.formats import is_filmed

pytestmark = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg absent")


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], check=True)


@pytest.fixture(scope="module")
def modeles(tmp_path_factory):
    """Une originale de 12 s avec du son, et sa bonne copie compressée."""
    d = tmp_path_factory.mktemp("modeles")
    ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x240:r=30:d=12", "-f", "lavfi", "-i", "sine=d=12",
           "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", d / "src.mp4")
    ffmpeg("-i", d / "src.mp4", *co.options_video(False), "-c:a", "copy", "-movflags", "+faststart", d / "bonne.mp4")
    return d


@pytest.fixture
def course(tmp_path, modeles, monkeypatch):
    monkeypatch.setattr(co, "nvenc_available", lambda ffmpeg, codec: False)
    shutil.copy(modeles / "src.mp4", tmp_path / "course_entiere.mp4")      # date de copie : maintenant
    ecrire(tmp_path, {"fichier": "courses/c/course_entiere.mp4"})
    return tmp_path


class Outils:
    ffmpeg, ffprobe = "ffmpeg", "ffprobe"

    def lancer(self, args):
        ffmpeg(*args)


def ecrire(d, seg):
    m = ce.manifeste([{"debut_s": 0.0, "fin_s": 12.0, **seg}], "Chase", "10", 2)
    (d / "course_entiere.json").write_text(json.dumps(m), encoding="utf-8")


def segment(d):
    return json.loads((d / "course_entiere.json").read_text(encoding="utf-8"))["segments"][0]


def compresser(d, outils=None, **k):
    return co.compresser_course(d, outils=outils or Outils(), say=lambda m: None, **k)


def tronquee(m, p):
    data = (m / "bonne.mp4").read_bytes()
    p.write_bytes(data[:len(data) // 2])


def fin_a_zero(m, p):
    data = (m / "bonne.mp4").read_bytes()
    p.write_bytes(data[:len(data) // 2] + bytes(len(data) - len(data) // 2))


def sans_son(m, p):
    ffmpeg("-i", m / "bonne.mp4", "-c", "copy", "-an", p)


def son_court(m, p):
    ffmpeg("-i", m / "bonne.mp4", "-t", "3", "-i", m / "bonne.mp4", "-map", "0:v", "-map", "1:a", "-c", "copy", p)


def image_courte(m, p):
    ffmpeg("-t", "3", "-i", m / "bonne.mp4", "-i", m / "bonne.mp4", "-map", "0:v", "-map", "1:a", "-c", "copy", p)


def vide(m, p):
    p.write_bytes(b"")


MAUVAISES = [tronquee, fin_a_zero, sans_son, son_court, image_courte, vide]


def test_bonne_copie_acceptee(modeles):
    assert co.defaut_copie(Outils(), modeles / "src.mp4", modeles / "bonne.mp4", lambda m: None) is None


@pytest.mark.parametrize("abimer", MAUVAISES)
def test_mauvaise_copie_deja_la_jamais_reprise(course, modeles, abimer):
    abimer(modeles, course / "course_entiere-hevc.mp4")
    assert compresser(course)
    assert segment(course)["fichier"].endswith("-hevc-2.mp4") and not (course / "course_entiere.mp4").exists()
    assert co.defaut_copie(Outils(), modeles / "src.mp4", course / "course_entiere-hevc-2.mp4", lambda m: None) is None


@pytest.mark.parametrize("abimer", MAUVAISES)
def test_compression_ratee_garde_l_originale(course, modeles, abimer):
    class Rate(Outils):
        def lancer(self, args):
            abimer(modeles, Path(args[-1]))

    with pytest.raises(RuntimeError, match="originale gardée"):
        compresser(course, Rate())
    assert sorted(p.name for p in course.iterdir()) == ["course_entiere.json", "course_entiere.mp4"]
    assert segment(course)["fichier"].endswith("course_entiere.mp4") and is_filmed(course)


@pytest.mark.parametrize("abimer", [*MAUVAISES, None])
def test_suppression_en_attente_relit_la_copie(course, modeles, abimer):
    """Note laissée par un passage précédent, copie abîmée ou disparue depuis."""
    if abimer:
        abimer(modeles, course / "course_entiere-hevc.mp4")
    ecrire(course, {"fichier": "courses/c/course_entiere-hevc.mp4", "compresse": True,
                    "original_to_delete": "courses/c/course_entiere.mp4"})

    class Panne(Outils):
        def lancer(self, args):
            raise RuntimeError("disque plein")

    with pytest.raises(RuntimeError):
        compresser(course, Panne())
    assert (course / "course_entiere.mp4").exists() and is_filmed(course)
    assert segment(course)["fichier"].endswith("course_entiere.mp4")
    assert compresser(course)
    s = segment(course)
    assert "original_to_delete" not in s and not (course / "course_entiere.mp4").exists()
    assert co.defaut_copie(Outils(), modeles / "src.mp4", course / s["fichier"].split("/")[-1], lambda m: None) is None


def test_copie_finie_avant_une_coupure_reprise_sous_n_importe_quel_nom(course, modeles):
    """Coupure entre la compression et le manifeste, avec une ancienne -hevc à côté."""
    (course / "course_entiere-hevc.mp4").write_bytes(b"ancienne")
    shutil.copy(modeles / "bonne.mp4", course / "course_entiere-hevc-2.mp4")
    assert compresser(course)
    assert segment(course)["fichier"].endswith("-hevc-2.mp4")
    assert not (course / "course_entiere-hevc-3.mp4").exists()


def test_provisoires_effaces(course, modeles):
    (course / "course_entiere-hevc.0a1b2c3d.part.mp4").write_bytes(b"x")
    (course / "course_entiere-hevc-2.part.mp4").write_bytes(b"x")             # nom d'avant
    assert compresser(course)
    assert sorted(p.name for p in course.iterdir()) == ["course_entiere-hevc.mp4", "course_entiere.json"]


def test_note_qui_designe_la_copie_elle_meme(course, modeles):
    shutil.copy(modeles / "bonne.mp4", course / "course_entiere-hevc.mp4")
    nom = "courses/c/course_entiere-hevc.mp4"
    ecrire(course, {"fichier": nom, "compresse": True, "original_to_delete": nom})
    assert compresser(course)
    assert (course / "course_entiere-hevc.mp4").exists() and "original_to_delete" not in segment(course)
