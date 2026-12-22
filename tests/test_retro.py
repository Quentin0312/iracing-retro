"""Chaîne d'une course : images par seconde d'une vidéo, fin de la capture."""
from iretro.montage import images_par_s


def test_images_par_s():
    assert images_par_s("60/1") == 60
    assert round(images_par_s("60000/1001"), 2) == 59.94
    assert images_par_s("0/0") is None
    assert images_par_s(None) is None


def test_fin_de_course():
    from iretro.course_entiere import fin_de_course, rien_a_filmer
    assert fin_de_course({"finish_s": 700.0, "checkered_s": 690.0}) == 700.0
    assert fin_de_course({"finish_s": None, "checkered_s": 690.0}) == 690.0   # je n'ai pas fini
    assert fin_de_course({"finish_s": None, "checkered_s": None}) is None     # inconnu : fin du replay
    assert fin_de_course(None) is None
    assert not rien_a_filmer(704.9, 700.0, 5, True) and rien_a_filmer(705.0, 700.0, 5, True)
    # course 8 du 21/12 : abandon, voiture au garage 1,6 s après le damier, le reste était noir
    assert rien_a_filmer(701.6, 700.0, 5, False)
    assert not rien_a_filmer(650.0, 700.0, 5, False)                           # course pas finie : on continue
    assert not rien_a_filmer(9999.0, None, 5, False)
