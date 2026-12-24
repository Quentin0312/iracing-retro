"""Tests de ce que la position dit du pilotage (iretro/perf/driving.py) : vitesse, début de freinage.

Une voiture simulée dont on connaît la vitesse et le freinage exacts, relevée comme dans une trace :
une image sur seize, instants arrondis au centième, avancement à cinq décimales.

Lancer : python -m pytest tests/test_driving.py
"""
import bisect

import pytest

from iretro.perf.driving import FRAMES_PER_S, brakings, frame_clock, speeds

LENGTH_M = 4000.0


def drive(phases, start_ms=50.0, phase=0.0, every=16):
    """(instants, distances en tours) d'une voiture qui enchaîne des (durée, accélération)."""
    t, d, x, v = [], [], 0.0, start_ms
    frames = [a for seconds, a in phases for _ in range(round(seconds * FRAMES_PER_S))]
    for k, a in enumerate(frames):
        if k % every == 0:
            t.append(round(100 + phase + k / FRAMES_PER_S, 2))
            d.append(round(x / LENGTH_M, 5))
        x += v / FRAMES_PER_S + a / FRAMES_PER_S ** 2 / 2
        v += a / FRAMES_PER_S
    return t, d


def test_instants_recales_sur_les_images():
    exact = [100.004 + 16 * k / FRAMES_PER_S for k in range(500)]
    found = frame_clock([round(x, 2) for x in exact])
    shift = found[0] - exact[0]
    assert abs(shift) < 0.001
    assert max(abs(a - b - shift) for a, b in zip(found, exact)) < 1e-9


@pytest.mark.parametrize("t", [[], [0.27 * k for k in range(500)]])
def test_instants_d_une_autre_cadence_laisses_tels_quels(t):
    assert frame_clock(t) is t


@pytest.mark.parametrize("phase", [0.0, 0.05, 0.1, 0.15, 0.2, 0.25])
def test_debut_de_freinage(phase):
    """Où que tombent les échantillons, le début est retrouvé à 3 m près."""
    before = 5.0 + phase                              # le freinage glisse entre deux échantillons
    t, d = drive([(before, 1.0), (2.0, -9.0), (4.0, 3.0)])
    (b,) = brakings(frame_clock(t), d, LENGTH_M)
    assert b.at_s == pytest.approx(100 + before, abs=0.06)
    assert b.distance * LENGTH_M == pytest.approx(50 * before + before ** 2 / 2, abs=3)
    assert b.drop == pytest.approx(18, abs=3)


@pytest.mark.parametrize("phases", [
    [(5, 1.0), (3, -2.5), (4, 3.0)],                  # lever de pied
    [(5, 1.0), (0.4, -9.0), (4, 3.0)],                # simple effleurement
    [(10, 0.0)],
])
def test_ce_qui_n_est_pas_un_freinage(phases):
    t, d = drive(phases)
    assert brakings(frame_clock(t), d, LENGTH_M) == []


def test_deux_freinages_et_un_trou():
    t, d = drive([(4, 0.0), (2, -8.0), (6, 4.0), (2, -8.0), (4, 2.0)])
    t = frame_clock(t)
    assert len(brakings(t, d, LENGTH_M)) == 2
    hole = [None if 13 < x - 100 < 17 else y for x, y in zip(t, d)]     # sur le second : pas de freinage inventé
    assert len(brakings(t, hole, LENGTH_M)) == 1


def test_un_releve_plus_serre_donne_le_meme_freinage():
    phases = [(5, 1.0), (2, -9.0), (4, 3.0)]
    fine, coarse = (brakings(frame_clock(t), d, LENGTH_M) for t, d in (drive(phases, every=4), drive(phases)))
    assert len(fine) == len(coarse) == 1 and fine[0].at_s == pytest.approx(coarse[0].at_s, abs=0.05)


def test_vitesse():
    t, d = drive([(10, 2.0)])
    when, v = speeds(frame_clock(t), d, LENGTH_M)
    k = bisect.bisect_left(when, 105.0)
    assert v[k] == pytest.approx(50 + 2 * (when[k] - 100), abs=0.3)
