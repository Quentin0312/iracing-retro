"""Reprise : des clips d'essai mal filmés ne font pas sauter la course."""
from pathlib import Path

from iretro.montage import capture_conforme, images_par_s
from iretro.retro import clips_mal_filmes


def test_images_par_s():
    assert images_par_s("60/1") == 60
    assert round(images_par_s("60000/1001"), 2) == 59.94
    assert images_par_s("0/0") is None
    assert images_par_s(None) is None


def test_capture_conforme():
    assert capture_conforme({"taille": (1920, 1080), "images_par_s": 60.0}, 60)
    assert capture_conforme({"taille": (1920, 1080), "images_par_s": 59.8}, 60)
    assert capture_conforme({"taille": (1280, 720), "images_par_s": 60.0}, 60)
    # essai du 19/12 : petite fenêtre d'iRacing, 30 i/s
    assert not capture_conforme({"taille": (920, 720), "images_par_s": 30.0}, 60)
    assert not capture_conforme({"taille": (1920, 1080), "images_par_s": 30.0}, 60)
    assert not capture_conforme({"taille": (920, 720), "images_par_s": 60.0}, 60)
    assert capture_conforme({"taille": (1920, 1080), "images_par_s": 30.0}, 30)
    assert not capture_conforme({"taille": (None, None), "images_par_s": None}, 60)


def test_clips_mal_filmes():
    infos = {"c01.mp4": {"taille": (1920, 1080), "images_par_s": 60.0},
             "c02.mp4": {"taille": (920, 720), "images_par_s": 30.0}}

    def sonder(p: Path):
        if p.name == "c03.mp4":
            raise RuntimeError("illisible")
        return infos[p.name]

    fichiers = {"c01": "c01.mp4", "c02": "c02.mp4", "c03": "c03.mp4"}
    assert clips_mal_filmes(Path("clips"), fichiers, sonder=sonder) == {"c02", "c03"}


def test_fin_de_capture():
    from iretro.course_entiere import fin_de_capture
    assert fin_de_capture({"finish_s": 700.0, "checkered_s": 690.0}, 15) == 715.0
    assert fin_de_capture({"finish_s": None, "checkered_s": 690.0}, 15) == 705.0   # je n'ai pas fini
    assert fin_de_capture({"finish_s": None, "checkered_s": None}, 15) is None     # inconnu : fin du replay
    assert fin_de_capture(None, 15) is None
