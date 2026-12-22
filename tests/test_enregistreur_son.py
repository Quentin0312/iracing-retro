"""Recalage du son : corrélation croisée (sans Windows)."""
import pytest

np = pytest.importorskip("numpy")

from iretro.enregistreur_son import decalage_par_correlation  # noqa: E402


@pytest.mark.parametrize("retard_s", [0.0, 0.25, -0.4, 1.3])
def test_decalage_retrouve(retard_s):
    taux = 8000
    rng = np.random.default_rng(1)
    ref = rng.standard_normal((taux * 4, 2)).astype("float32")
    d = int(round(retard_s * taux))
    autre = np.roll(ref, d, axis=0)
    assert decalage_par_correlation(ref, autre, taux) == pytest.approx(retard_s, abs=1 / taux)


def test_coupe_de_repere():
    from iretro.synchro import choisir_coupe, parse_scores, camera_repere
    texte = "".join(f"frame:{i} pts:{i} pts_time:{i/30:.4f}\nlavfi.scene_score={0.9 if i == 40 else 0.02}\n"
                    for i in range(90))
    scores = parse_scores(texte)
    assert len(scores) == 90
    assert choisir_coupe(scores) == pytest.approx(40 / 30, abs=1e-3)
    assert choisir_coupe([(i / 30, 0.03) for i in range(90)]) is None          # pas de coupe franche
    deux = [(i / 30, 0.6 if i in (20, 60) else 0.02) for i in range(90)]
    assert choisir_coupe(deux) is None                                         # ambigu
    assert camera_repere("Chase", ["Chase", "Cockpit", "Rear Chase", "Gyro"]) == "Rear Chase"
    assert camera_repere("Rear Chase", ["Chase", "Rear Chase"]) == "Chase"
    assert camera_repere("Chase", ["Chase", "TV1", "Scenic", "Cockpit"]) is None   # jamais interdite


def test_coupe_cherchee_dans_la_fenetre():
    from iretro.synchro import choisir_coupe
    # une coupe parasite (vue Scenic qui change de plan) hors fenêtre, la vraie dedans
    scores = [(i / 30, 0.34 if i == 128 else 0.17 if i == 44 else 0.02) for i in range(150)]
    assert choisir_coupe(scores, fenetre=(0.0, 1.6)) == pytest.approx(44 / 30, abs=1e-3)


def test_outils_jamais_attendus_sans_fin(tmp_path, monkeypatch):
    # ffprobe ou ffmpeg qui ne répond plus : l'étape continue (durée inconnue, coupe introuvable,
    # son non remis) au lieu d'attendre jusqu'à l'arrêt net du lot. Une durée inconnue n'est pas
    # « illisible » : la vidéo n'est jamais supprimée pour ça.
    import subprocess

    from iretro import enregistreur_son as es
    from iretro import synchro
    vus = []

    def bloque(args, **k):
        vus.append(k)
        raise subprocess.TimeoutExpired(args, k.get("timeout"))

    monkeypatch.setattr(subprocess, "run", bloque)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"v")
    with pytest.raises(es.DureeInconnue):
        es.duree_video(video)
    assert synchro.scores_de_coupe(video) == []
    prise = es.Prise(tmp_path / "s.wav", 0.0, 1.0)
    with pytest.raises(RuntimeError, match="n'a pas remis le son"):
        es.remettre_son(video, prise, 0.0, retard_s=0.0)
    assert video.read_bytes() == b"v" and not (tmp_path / "v.son-tmp.mp4").exists()
    assert all(k["timeout"] and k["stdin"] == subprocess.DEVNULL for k in vus) and len(vus) == 3
