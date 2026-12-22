"""Vidéo de contrôle des techniques (iretro/telemetrie/controle.py) : le bandeau dessiné."""
import argparse
import re

import pytest

from iretro.telemetrie import controle


def _donnees():
    t = [i / 60 for i in range(60 * 30)]
    telem = {"channels": {"t": t, "brake": [0.5] * len(t), "throttle": [None] * len(t), "steering_deg": [90.0] * len(t)}}
    moments = [{"kind": "trail_braking", "track": "brake", "start_s": 12.0, "end_s": 12.3},
               {"kind": "coasting", "track": "throttle", "start_s": 12.3, "end_s": 14.0},
               {"kind": "hesitant_throttle", "track": "throttle", "start_s": 14.0, "end_s": 17.0,
                "measures": {"first_drop_s": 15.0}}]
    return telem, {"techniques": moments, "passes": [{"lap": 3, "corner": "V1", "start_s": 8, "end_s": 40, "time_s": 32}]}


def _evenements(ass):
    def s(x):
        h, m, sec = x.split(":")
        return int(h) * 3600 + int(m) * 60 + float(sec)
    return [(s(a), s(b), txt) for a, b, txt in re.findall(r"Dialogue: \d+,([\d:.]+),([\d:.]+),D,,0,0,0,,(.*)", ass)]


def test_bandeau():
    ev = _evenements(controle.Dessin(*_donnees(), 10.0, 20.0).ass())
    assert all(0 <= a < b <= 10 for a, b, _ in ev), "tout tient dans l'extrait"
    noms = {txt.rsplit("}", 1)[1]: (a, b) for a, b, txt in ev if "\\b1" in txt}
    assert noms["Tour 3, V1"] == (0, 10)
    assert noms["Trail braking"] == pytest.approx((2.0, 2.0 + controle.TENUE_S)), "un moment bref reste lisible"
    assert noms["Roue libre"] == (2.3, 4.0)
    assert noms["Reprise"] == (4.0, 5.0) and noms["Reprise hésitante"] == (5.0, 7.0), "nommée une fois reconnue"
    # la barre entre à droite à l'instant du moment et sort à gauche une fenêtre après sa fin
    barre = next((a, b, txt) for a, b, txt in ev if "\\move" in txt and controle._c(controle.AMBRE) in txt and "\\p1" in txt and "\\bord" not in txt)
    assert barre[:2] == pytest.approx((2.0, 2.3 + controle.FENETRE_S))
    assert float(re.search(r"\\move\(([\d.]+)", barre[2])[1]) == controle.BX + controle.BL


def test_volant_tourne_a_gauche_quand_l_angle_est_positif():
    x, y = map(float, controle._tourner("m 0 -10", 90).split()[1:])
    assert (x, y) == pytest.approx((-10, 0))


def test_extrait():
    assert controle._extrait("347.5-399") == (347.5, 399.0)
    with pytest.raises(argparse.ArgumentTypeError):
        controle._extrait("399-347")
