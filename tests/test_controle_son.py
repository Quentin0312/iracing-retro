"""Calage du son sur l'image, mesuré par le bruit du moteur : un faux moteur dont le retard est connu."""
import shutil
import subprocess
import wave

import pytest

np = pytest.importorskip("numpy")

from iretro import controle_son as cs  # noqa: E402
from iretro.formats import FULL_RACE, TELEMETRY  # noqa: E402

DUREE = 100.0


def regime(t):
    """Des montées en régime et des passages de rapport, jamais deux fois pareils."""
    phase = (t / 3.1 + 0.4 * np.sin(t / 7)) % 1
    return 4200 + 2600 * phase + 300 * np.sin(t / 2.3)


def moteur(retard_s, debut_s=0.0, duree=DUREE, bruit=0.3, trous=()):
    t = debut_s + np.arange(int(duree * cs.TAUX)) / cs.TAUX - retard_s
    for a, b in trous:                       # le jeu s'est figé : le bruit passe d'un régime à celui de b - a secondes plus tard
        t = np.where(t > a, t + b - a, t)
    tours = np.cumsum(regime(t) / 60) / cs.TAUX
    son = sum(a * np.sin(2 * np.pi * k * tours) for k, a in ((1, 0.1), (2, 0.3), (4, 0.15)))
    return son + np.random.default_rng(1).normal(0, bruit, len(t))


@pytest.mark.parametrize("retard", [0.0, 0.16, 1.25, -0.4])
def test_retard_retrouve_malgre_le_bruit(retard):
    t = np.arange(0, 60, 1 / 60)
    vu, nettete = cs.retard(moteur(retard, 20.0, 20.0), 20.0, t, regime(t))
    assert vu == pytest.approx(retard, abs=0.03) and nettete > cs.NETTETE_MIN


def test_rien_d_affirme_sans_moteur_ou_a_regime_constant():
    t = np.arange(0, 60, 1 / 60)
    bruit = np.random.default_rng(2).normal(0, 0.3, 20 * cs.TAUX)
    m = cs.retard(bruit, 20.0, t, regime(t))
    assert m is None or m[1] < cs.NETTETE_MIN
    assert cs.retard(moteur(0.0, 20.0, 20.0), 20.0, t, np.full(len(t), 5000.0)) is None
    assert cs.retard(moteur(0.0, 50.0, 20.0), 50.0, t, regime(t)) is None          # hors de la télémétrie


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg absent")
@pytest.mark.parametrize("retard, code, mot, trous", [(0.02, 0, "calé", []), (1.2, 1, "DÉCALÉ", []),
                                                     (0.02, 0, "calé", [(30.0, 32.0), (60.0, 61.5), (90.0, 92.0)])])
def test_course_filmee(tmp_path, capsys, retard, code, mot, trous):
    debut = 12.0
    with wave.open(str(tmp_path / "s.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(cs.TAUX)
        w.writeframes((np.clip(moteur(retard, debut, trous=trous), -1, 1) * 20000).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"color=size=64x36:rate=10:duration={DUREE}",
                    "-i", str(tmp_path / "s.wav"), "-c:a", "aac", str(tmp_path / "course_entiere.mp4")], check=True)
    seg = {"fichier": "courses/c/course_entiere.mp4", "debut_s": debut, "fin_s": debut + DUREE + sum(b - a for a, b in trous)}
    FULL_RACE.write(tmp_path, {**seg, "camera": "Chase", "car_number": "1", "session_num": 2, "complete": True,
                               "segments": [seg], "camera_changes": None, "sync_check": None,
                               "time_jumps": [{"from_s": a, "to_s": b} for a, b in trous]})
    t = np.arange(0, 130, 1 / 60)
    assert cs.main([str(tmp_path)]) == 2 and "pas mesurable" in capsys.readouterr().out     # pas de télémétrie
    TELEMETRY.write(tmp_path, {"channels": {"t": t.tolist(), "rpm": regime(t).tolist()}})
    assert cs.main([str(tmp_path)]) == code
    assert mot in capsys.readouterr().out
