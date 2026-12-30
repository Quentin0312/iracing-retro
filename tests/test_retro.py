"""Chaîne d'une course : images par seconde d'une vidéo, fin de la capture, replays qui ne sont pas filmés."""
import shutil

import pytest

from iretro import retro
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


def test_le_dernier_moment_est_filme_jusqu_au_bout():
    from iretro.course_entiere import RESERVE_FIN_S, marge_de_fin
    m = [{"start_s": 561.57, "end_s": 581.63}]                        # Red Bull Ring, 24/12 : il manquait 0,13 s
    assert marge_de_fin(577.15, m) == pytest.approx(4.48 + RESERVE_FIN_S)
    assert marge_de_fin(577.15, []) == 5 and marge_de_fin(700.0, m) == 5
    assert marge_de_fin(550.0, m) == 5                                # commencé après la fin de ma course
    assert marge_de_fin(None, m) == 5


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


def test_voiture_arretee_au_stand_pour_de_bon():
    from iretro import simulate, trace
    header, base = simulate.generate(simulate.demo_scenario())
    moi = trace.from_rows(header, base).player

    def fin(*arrets, absente_des=None, surface=trace.IN_PIT_STALL):
        """Immobile à la même place pendant chaque arrêt (début, fin)."""
        rows = [{k: list(v) if isinstance(v, list) else v for k, v in r.items()} for r in base]
        for a, b in arrets:
            place = next(r for r in rows if r["SessionTime"] >= a)
            for r in rows:
                if a <= r["SessionTime"] < b:
                    for cle in ("CarIdxLapDistPct", "CarIdxLap", "CarIdxLapCompleted"):
                        if cle in r:
                            r[cle][moi] = place[cle][moi]
                    r["CarIdxTrackSurface"][moi] = surface
                if absente_des is not None and r["SessionTime"] >= absente_des:
                    r["CarIdxTrackSurface"][moi] = trace.NOT_IN_WORLD
        return trace.from_rows(header, rows).retired_s(moi)

    jamais = 1e9
    assert fin((300.0, jamais)) == pytest.approx(300.0, abs=0.5)                       # abandon au stand
    assert fin((300.0, jamais), absente_des=500.0) == pytest.approx(300.0, abs=0.5)    # puis retour au garage
    assert fin((300.0, 480.0)) is None                                                 # longue réparation, il repart
    assert fin((200.0, 260.0), (400.0, jamais)) == pytest.approx(400.0, abs=0.5)       # un arrêt normal, puis l'abandon
    assert fin((300.0, jamais), surface=trace.ON_TRACK) is None                        # en panne sur la piste : on continue
    with pytest.raises(trace.SpectatorReplay):                                         # jamais partie du stand : rien à filmer
        fin((0.0, jamais))


def test_abandon_remorque_au_stand_meme_si_iracing_lui_compte_un_tour():
    """Red Bull Ring, 24/12 : remorquée à son stand, la voiture n'en bouge plus, mais iRacing lui compte un
    tour 2 min 30 plus tard. La capture s'arrête à son arrivée au stand, pas à ce tour."""
    from iretro import simulate, trace
    header, rows = simulate.generate(simulate.demo_scenario())
    moi = trace.from_rows(header, rows).player
    avant = next(r for r in rows if r["SessionTime"] >= 350.0)
    tours = avant["CarIdxLapCompleted"][moi]
    assert 0.3 < avant["CarIdxLapDistPct"][moi] < 0.9
    for r in rows:
        if r["SessionTime"] >= 350.0:
            compte = tours + (r["SessionTime"] >= 500.0)
            r["CarIdxLapDistPct"][moi], r["CarIdxTrackSurface"][moi] = 0.05, trace.IN_PIT_STALL
            r["CarIdxLapCompleted"][moi], r["CarIdxLap"][moi] = compte, compte + 1
            if r["SessionTime"] < 350.6:
                r["CarIdxTrackSurface"][moi] = trace.NOT_IN_WORLD
    t = trace.from_rows(header, rows)
    au_stand = [d for d, x in zip(t.dist[moi], t.t) if x > 351 and d is not None]
    assert max(au_stand) - min(au_stand) == pytest.approx(1.0, abs=0.01)          # le tour compté au stand
    assert t.retired_s(moi) == pytest.approx(350.6, abs=0.3)


def test_replay_d_une_seance_sans_course_a_son_code(monkeypatch):
    from iretro import trace

    def sans_course(argv):
        raise trace.NoRaceReplay("replay d'une séance sans course")
    monkeypatch.setattr(retro, "main", sans_course)
    with pytest.raises(SystemExit) as fin:
        retro.lancer([])
    assert fin.value.code == retro.CODE_SANS_COURSE


class Filmage(Exception):
    pass


@pytest.fixture
def iracing(tmp_path, monkeypatch):
    """La chaîne sans iRacing : ce qu'elle fait de lui (« ouvert », « filme », « ferme »), dans l'ordre. Filmer s'arrête là."""
    from iretro import course_entiere, ecran_capture, fenetres_ui, fermeture, launch_replay
    faits = []

    def filmer(*a, **k):
        faits.append("filme")
        raise Filmage
    monkeypatch.setattr(retro, "data_dir", lambda nom: tmp_path / nom)
    monkeypatch.setattr(retro, "videos_dir", lambda: tmp_path / "videos")
    monkeypatch.setattr(retro, "lower_priority", lambda: None)
    monkeypatch.setattr(retro, "arret_propre", lambda: None)
    monkeypatch.setattr(launch_replay, "resolve_replay", lambda r: r)
    monkeypatch.setattr(launch_replay, "process_running", lambda exe: False)
    monkeypatch.setattr(launch_replay, "open_replay", lambda *a, **k: faits.append("ouvert") or object())
    monkeypatch.setattr(ecran_capture, "preparer", lambda *a, **k: False)
    monkeypatch.setattr("iretro.son_capture.preparer", lambda *a, **k: None)
    monkeypatch.setattr(course_entiere, "filmer", filmer)
    monkeypatch.setattr(fermeture, "instantane", lambda: set())
    monkeypatch.setattr(fermeture, "fermer_iracing", lambda *a, **k: faits.append("ferme"))
    monkeypatch.setattr(fenetres_ui, "remettre_appli", lambda **k: None)
    return faits


def test_replay_de_spectateur_a_son_code_et_n_ouvre_pas_iracing_deux_fois(iracing, monkeypatch):
    """Lu une première fois : iRacing refermé, code à part. Repris : la trace suffit, iRacing reste fermé."""
    from iretro import scan_replay, trace

    def spectateur(chemin):
        assert chemin.exists()
        raise trace.SpectatorReplay("replay enregistré en spectateur")

    monkeypatch.setattr(scan_replay, "scan", lambda ir, out, say: out.write_bytes(b"x"))
    monkeypatch.setattr(trace, "load", spectateur)
    for _ in range(2):
        with pytest.raises(SystemExit) as fin:
            retro.lancer(["r.rpy", "--course", "r", "--reprendre"])
        assert fin.value.code == retro.CODE_SPECTATEUR
    assert iracing == ["ouvert", "ferme"]


def test_course_deja_filmee_depuis_un_autre_replay(iracing, tmp_path, monkeypatch):
    """Le lot ne la filme pas deux fois ; lancée à la main, la chaîne filme ce qu'on lui demande."""
    from iretro import scan_replay

    from .test_same_race import FINISH_S, film, read
    premier, _ = read(tmp_path, "premier", ends_s=FINISH_S + 10)
    film(premier, 1.5, FINISH_S + 9)
    entier, _ = read(tmp_path / "ailleurs", "entier")
    monkeypatch.setattr(scan_replay, "scan", lambda ir, out, say: shutil.copy(entier / "trace.jsonl.gz", out))
    with pytest.raises(SystemExit) as fin:
        retro.lancer(["r.rpy", "--course", "second", "--reprendre"])
    assert fin.value.code == retro.CODE_DEJA_FILMEE and iracing == ["ouvert", "ferme"]
    assert not list((tmp_path / "courses" / "second").iterdir())
    with pytest.raises(Filmage):
        retro.lancer(["r.rpy", "--course", "essai"])
    assert iracing[2:] == ["ouvert", "filme", "ferme"]
