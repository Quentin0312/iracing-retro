"""Chaîne d'une course : images par seconde d'une vidéo, fin de la capture."""
from iretro.ffmpeg import images_par_s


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


def test_abandon_ma_course_finit_quand_ma_voiture_disparait():
    from iretro.course_entiere import fin_de_course
    assert fin_de_course({"finish_s": None, "checkered_s": 690.0}, 300.0) == 300.0
    assert fin_de_course({"finish_s": None, "checkered_s": None}, 300.0) == 300.0
    assert fin_de_course({"finish_s": None, "checkered_s": 690.0}, 700.0) == 690.0   # partie après le damier
    assert fin_de_course({"finish_s": 695.0, "checkered_s": 690.0}, 705.0) == 695.0  # arrivée, puis retour au garage


def test_voiture_partie_pour_de_bon():
    from iretro import simulate, trace
    header, rows = simulate.generate(simulate.demo_scenario())
    moi = trace.from_rows(header, rows).player
    fin = rows[-1]["SessionTime"]

    def absente(a, b):
        for r in rows:
            r["CarIdxTrackSurface"] = list(r["CarIdxTrackSurface"])
            if a <= r["SessionTime"] < b:
                r["CarIdxTrackSurface"][moi] = trace.NOT_IN_WORLD
        return trace.from_rows(header, rows).left_s(moi)

    assert trace.from_rows(header, rows).left_s(moi) is None
    assert absente(100.0, 160.0) is None                       # remorquée, revenue : la course continue
    assert abs(absente(200.0, fin + 1) - 200.0) < 0.5
