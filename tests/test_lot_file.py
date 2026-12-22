"""File d'attente du lot : place manquante, noms de replays réutilisés par iRacing, verrou."""
import os
import threading
import time
from datetime import datetime

import pytest

from iretro import batch_state, lot
from iretro.formats import REPLAY_ARCHIVE


@pytest.fixture()
def pc(tmp_path, monkeypatch):
    """Un dossier de replays et des sorties vides ; `traiter` archive et dit la course faite."""
    import iretro.ecran_capture as ec
    import iretro.fermeture as f
    rdir, root = tmp_path / "replay", tmp_path / "sorties"
    rdir.mkdir()
    (root / "lot").mkdir(parents=True)
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(rdir))
    monkeypatch.setattr(lot, "DATA_DIR", root)
    monkeypatch.setattr(lot, "attendre_sim_ferme", lambda s: True)
    monkeypatch.setattr(lot, "espace_libre_go", lambda: 1000.0)
    monkeypatch.setattr(lot, "rattraper_extractions", lambda *a: None)
    monkeypatch.setattr(f, "fermer_iracing", lambda *a, **k: [])
    monkeypatch.setattr(ec, "restaurer", lambda *a, **k: None)
    faits = []

    def traiter(nom, source, etat, a, sauver=None):
        lot.archiver(source, lot.dossier_archives(), lot.dossier_course(nom))
        faits.append((nom, source.read_bytes()))
        etat["replays"][nom] = {"statut": "fait", "essais": 1, "etapes": {}}
        return etat["replays"][nom]

    monkeypatch.setattr(lot, "traiter", traiter)
    return rdir, root, faits


T0 = datetime(2026, 12, 20, 20, 0).timestamp()
DEPUIS = ["--depuis", "2026-12-20"]


def replay(rdir, nom, contenu, apres_s=0.0):
    f = rdir / nom
    f.write_bytes(contenu)
    os.utime(f, (T0 + apres_s, T0 + apres_s))
    return f


def test_place_manquante_les_courses_restantes_seront_reprises(pc, monkeypatch):
    rdir, _, faits = pc
    for i, n in enumerate("abc"):
        replay(rdir, f"{n}.rpy", n.encode(), i)
    libre = iter([1000.0, 0.0])
    monkeypatch.setattr(lot, "espace_libre_go", lambda: next(libre))
    lot.main(DEPUIS)
    assert [n for n, _ in faits] == ["a.rpy"]
    monkeypatch.setattr(lot, "espace_libre_go", lambda: 1000.0)
    lot.main([])                                                    # reprises sans être « nouvelles »
    assert [n for n, _ in faits] == ["a.rpy", "b.rpy", "c.rpy"]


@pytest.mark.parametrize("nouveau", [b"autre course, autre taille", b"BBBB"])      # même taille ou non
def test_nom_de_replay_reutilise_est_une_nouvelle_course(pc, nouveau):
    rdir, root, faits = pc
    replay(rdir, "oulton.rpy", b"AAAA")
    lot.main(DEPUIS)
    f = replay(rdir, "oulton.rpy", nouveau, 86400)
    lot.main(DEPUIS)
    lot.main(DEPUIS)                                                    # reconnue ensuite : pas une troisième fois
    assert [c for _, c in faits] == [b"AAAA", nouveau]
    nom = faits[1][0]
    assert nom == batch_state.dated_name("oulton.rpy", f.stat().st_mtime) != "oulton.rpy"
    assert REPLAY_ARCHIVE.read(lot.dossier_course("oulton.rpy"))["sha256"] != REPLAY_ARCHIVE.read(lot.dossier_course(nom))["sha256"]
    os.utime(f, (T0 + 90000, T0 + 90000))                           # sa date change : toujours la même course
    lot.main(DEPUIS)
    assert len(faits) == 2
    lot.main(["--replay", nom])                                     # la page Analyses la relance par son nom de course
    lot.main(["--replay", "oulton"])                                # ou à la main, par son fichier
    assert [n for n, _ in faits[2:]] == [nom, nom]


def test_replay_seulement_retouche_ou_non_archive_reste_la_meme_course(pc):
    rdir, root, faits = pc
    f = replay(rdir, "oulton.rpy", b"AAAA")
    (root / "courses" / "oulton").mkdir(parents=True)               # dossier sans replay.json
    etat = batch_state.empty_state()
    assert list(batch_state.identify([f], etat, root)) == ["oulton.rpy"]
    lot.main(DEPUIS)
    os.utime(f, (T0 + 60, T0 + 60))                                 # même contenu, date changée
    lot.main(DEPUIS)
    assert len(faits) == 1


def test_serveur_voit_la_course_au_nom_reutilise(pc):
    from iretro import server
    rdir, root, _ = pc
    replay(rdir, "oulton.rpy", b"AAAA")
    lot.main(DEPUIS)
    f = replay(rdir, "oulton.rpy", b"BBBBB", 60)
    assert server._replay_files(root) == [(batch_state.dated_name("oulton.rpy", f.stat().st_mtime), f.stat().st_mtime)]


def test_retro_a_la_main_travaille_dans_le_bon_dossier(pc, monkeypatch):
    from iretro import common, retro
    rdir, root, _ = pc
    monkeypatch.setattr(common, "DATA_DIR", root)
    replay(rdir, "oulton.rpy", b"AAAA")
    lot.main(DEPUIS)
    assert retro.nom_de_course("oulton.rpy") == "oulton"
    f = replay(rdir, "oulton.rpy", b"BBBBB", 60)
    assert retro.nom_de_course("oulton.rpy") + ".rpy" == batch_state.dated_name("oulton.rpy", f.stat().st_mtime)
    assert retro.nom_de_course("absent.rpy") == "absent"


def test_retro_range_la_course_sous_son_nom():
    cmd = lot.commande_retro("oulton-20261221-203000.rpy", True, "Chase", None, fichier="oulton.rpy")
    assert cmd[3:6] == ["oulton.rpy", "--course", "oulton-20261221-203000"]
    assert "--course" not in lot.commande_retro("oulton.rpy", True, "Chase", None, fichier="oulton.rpy")


def test_deux_lots_lances_ensemble_un_seul_passe(tmp_path, monkeypatch):
    lire = batch_state.read_lock

    def lire_lentement(where):
        vu = lire(where)
        time.sleep(0.1)            # le temps, pour l'autre, de lire aussi avant que le verrou soit posé
        return vu
    monkeypatch.setattr(batch_state, "read_lock", lire_lentement)
    depart, passes, refuses = threading.Barrier(4), [], []

    def lancer():
        depart.wait()
        try:
            batch_state.Lock(tmp_path).__enter__()
            passes.append(1)
        except SystemExit:
            refuses.append(1)
    fils = [threading.Thread(target=lancer) for _ in range(4)]
    for t in fils:
        t.start()
    for t in fils:
        t.join()
    assert (len(passes), len(refuses)) == (1, 3)


def test_debut_du_verrou_comparable_a_celui_d_une_course(tmp_path):
    with batch_state.Lock(tmp_path):        # la page Analyses compare les deux textes : même précision
        assert len(batch_state.read_lock(tmp_path)["started"]) == len("2026-12-20T20:00:00")


def test_un_lot_ne_retire_que_son_propre_verrou(tmp_path):
    vieux = batch_state.Lock(tmp_path).__enter__()
    perime = time.time() - batch_state.LOCK_STALE_S - 10  # noqa: TID251
    os.utime(vieux.f, (perime, perime))
    with batch_state.Lock(tmp_path):
        vieux.__exit__(None, None, None)
        assert batch_state.read_lock(tmp_path) is not None
    assert batch_state.read_lock(tmp_path) is None


def test_duree_d_un_lot_de_plus_d_un_jour():
    assert lot.duree_min(datetime(2026, 12, 20, 1), datetime(2026, 12, 21, 2)) == 25 * 60
