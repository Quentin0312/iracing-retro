"""Lire le pilotage d'un autre pilote dans le replay (iretro/other_driver), sur des voitures simulées dont on sait tout.

Ce n'est pas l'examen : la précision se mesure sur mes vraies séances (docs/connaissances-appliquees.md). Ici, le calcul
retrouve la vérité d'une voiture simple, sur un circuit inventé, à partir de ce que le replay montrerait d'elle.
"""
import copy
import math
from dataclasses import replace

import numpy as np
import pytest

from iretro.other_driver import NotEnoughLaps, drive_channels, from_ibt, learn, my_channels, pedals, read, seen, usual_marks
from iretro.other_driver.filters import polynomial, runs, shifted
from iretro.other_driver.recording import DT, RATE
from iretro.other_driver.regression import Regression
from iretro.other_driver.smoother import smooth
from iretro.other_driver.track import plane
from iretro.telemetrie.synthetique import ecrire_ibt
from tests.voiture_simulee import WORKSHOP, G, Track, race

CAR = WORKSHOP[1]
# deux moitiés identiques : le circuit se referme. Rayons choisis pour que chaque virage fasse un nombre entier de mètres
CIRCUIT = Track([(330, 60.01 * 2 / math.pi, 90), (190, 100.01 * 2 / math.pi, 90)] * 2, seed=3)
KNOT_M = 20                     # la ligne d'iRacing : des arcs bout à bout, dont la courbure saute à chaque nœud
FINE = 4                        # points par mètre
YAML = "WeekendInfo:\n TrackID: 9999\n TrackLength: {km:.4f} km\n"
ORIGIN = (45.0, 5.0)


def _curve(bend, step):
    """Points et caps d'une ligne dont on donne la courbure."""
    heading = np.concatenate([[0], np.cumsum(bend * step)])
    middle = (heading[1:] + heading[:-1]) / 2
    return np.concatenate([[[0, 0]], np.cumsum(np.stack([np.cos(middle), np.sin(middle)], axis=1) * step, axis=0)]), heading


REFERENCE_BEND = np.repeat(np.array(CIRCUIT.k).reshape(-1, KNOT_M).mean(1), KNOT_M * FINE)
REFERENCE, REFERENCE_HEADING = _curve(REFERENCE_BEND, 1 / FINE)


def _at(table, x, step):
    return np.stack([np.interp(x, np.arange(len(table)) * step, c) for c in np.reshape(table, (len(table), -1)).T], axis=1)


def _positions(travelled, off):
    """Où est la voiture (mètres vers l'est, le nord) et son avancement selon iRacing : sa projection sur la ligne de référence."""
    line, heading = _curve(np.array(CIRCUIT.k), 1.0)
    lap, u = np.divmod(np.asarray(travelled), CIRCUIT.n)
    angle = _at(heading, u, 1.0)[:, 0]
    xy = _at(line, u, 1.0) + off[:, None] * np.stack([-np.sin(angle), np.cos(angle)], axis=1)
    x = u.copy()
    for _ in range(12):
        angle, bend = _at(REFERENCE_HEADING, x, 1 / FINE)[:, 0], REFERENCE_BEND[np.clip((x * FINE).astype(int), 0, len(REFERENCE_BEND) - 1)]
        gap = xy - _at(REFERENCE, x, 1 / FINE)
        left = gap[:, 1] * np.cos(angle) - gap[:, 0] * np.sin(angle)
        x = x + (gap[:, 0] * np.cos(angle) + gap[:, 1] * np.sin(angle)) / (1 - bend * left)
    return xy, lap * CIRCUIT.n + x


def _ibt(path, laps, seed, **driver):
    """Une course simulée, écrite comme iRacing l'enregistre."""
    run = race(CAR, CIRCUIT, laps, seed, **driver)
    ch, truth = run["channels"], run["truth"]
    xy, progress = _positions(truth["travelled"], np.array(truth["off"]))
    degree = plane(np.array([ORIGIN[0], ORIGIN[0] + 1]), np.array([ORIGIN[1] + 1, ORIGIN[1]]), ORIGIN)
    speed = np.array(ch["speed_kmh"]) / 3.6
    wheel = np.radians(polynomial(np.array(ch["steering_deg"]), 15, 1))         # le volant d'iRacing ne tremble pas
    ecrire_ibt(path, [
        ("SessionTime", 5, "s", ch["t"]), ("LapDistPct", 4, "%", (progress / CIRCUIT.n % 1.0).tolist()),
        ("Lap", 2, "", (progress // CIRCUIT.n + 1).astype(int).tolist()), ("Speed", 4, "m/s", speed.tolist()),
        ("Throttle", 4, "%", ch["throttle"]), ("Brake", 4, "%", ch["brake"]),
        ("SteeringWheelAngle", 4, "rad", wheel.tolist()), ("Gear", 2, "", [3] * len(speed)),
        ("LatAccel", 4, "m/s^2", [x * G for x in ch["lat_accel_g"]]), ("LongAccel", 4, "m/s^2", [x * G for x in ch["long_accel_g"]]),
        ("Lat", 5, "deg", (ORIGIN[0] + xy[:, 1] / degree[1, 1]).tolist()), ("Lon", 5, "deg", (ORIGIN[1] + xy[:, 0] / degree[0, 0]).tolist()),
        ("Alt", 4, "m", ch["alt_m"]), ("PlayerTrackSurface", 2, "", ch["track_surface"]), ("OnPitRoad", 1, "", [False] * len(speed)),
    ], YAML.format(km=CIRCUIT.n / 1000))
    return path


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """Mes deux séances, ce qu'elles apprennent, et un pilote plus lent que moi : il freine ailleurs."""
    here = tmp_path_factory.mktemp("ibt")
    small = pytest.MonkeyPatch()
    small.setattr(pedals, "BEND_UNITS", 120)
    small.setattr(pedals, "PEDAL_UNITS", 250)
    small.setattr(pedals, "PEDAL_DRAWS", 1)
    model = learn([from_ibt(_ibt(here / f"moi{k}.ibt", 5, k)) for k in (1, 2)])
    small.undo()
    turns = [(a / CIRCUIT.n, b / CIRCUIT.n) for a, b in CIRCUIT.corners]
    edges = [0.0, *((b + c) / 2 for (_, b), (c, _) in zip(turns, turns[1:])), 1.0]
    corners = [{"id": f"V{i + 1}", "debut_pct": edges[i], "fin_pct": edges[i + 1], "apex_pct": (a + b) / 2} for i, (a, b) in enumerate(turns)]
    return {"model": model, "corners": corners, "me": from_ibt(here / "moi1.ibt"),
            "other": from_ibt(_ibt(here / "autre.ibt", 6, 7, grip_share=0.88))}


def _compared(world):
    """(ce que je lis de lui, sa vérité), en voies de télémétrie."""
    other = world["other"].as_seen(draw=5)
    drive = read(world["model"], other)
    return drive, drive_channels(other, drive), my_channels(world["other"])


# ---------------------------------------------------------------- bout en bout

def test_ses_gestes_se_lisent_la_ou_ils_different_des_miens(world):
    drive, his, truth = _compared(world)
    assert drive.read.mean() > 0.95
    read_marks, true_marks, mine = (usual_marks(ch, world["corners"], CIRCUIT.n) for ch in (his, truth, my_channels(world["me"])))
    for corner, real in true_marks.items():
        got = read_marks[corner]
        assert got["passes"] == real["passes"] >= 4
        assert abs(real["brake_m"] - mine[corner]["brake_m"]) > 5           # il freine ailleurs : réciter mes habitudes échouerait
        assert got["brake_m"] == pytest.approx(real["brake_m"], abs=2), corner
        assert got["release_m"] == pytest.approx(real["release_m"], abs=5), corner
        assert got["turn_in_m"] == pytest.approx(real["turn_in_m"], abs=8), corner
        assert got["brake_at_turn_in_pct"] == pytest.approx(real["brake_at_turn_in_pct"], abs=12), corner


def test_ses_pedales_sa_vitesse_et_sa_place(world):
    drive, _, _ = _compared(world)
    r, ok = world["other"], drive.read
    assert np.median(np.abs(drive.speed - r.speed)[ok]) < 0.1
    assert np.mean(np.abs(drive.brake - r.brake)[ok]) < 0.02
    assert np.corrcoef(drive.lat_accel[ok], r.lat_accel[ok])[0, 1] > 0.95
    assert np.median(np.abs(drive.place - world["model"].track.place(r))[ok]) < 0.6


def test_une_voiture_qui_n_est_pas_la_mienne_se_signale(world):
    """Un moteur plus faible, un volant tourné deux fois moins, une voiture jamais en route : la lecture se dit sans valeur."""
    model, other = world["model"], world["me"].as_seen(draw=5)
    drive = read(model, other)
    assert drive.familiar and abs(drive.engine_gap) < 0.1 and abs(drive.wheel_gap) < 0.03
    stronger = replace(model, full=copy.deepcopy(model.full))
    for law in (stronger.full.common, *stronger.full.by_gear.values()):
        law[0] += 1.0                                                       # ma voiture poussait plus fort que la sienne
    weak, heavy = read(stronger, other), read(model, replace(other, steering_deg=other.steering_deg / 2))
    assert weak.engine_gap < -0.6 and not weak.familiar
    assert heavy.wheel_gap > 0.1 and not heavy.familiar
    parked = read(model, replace(other, surface=np.full(len(other.x), 1.0)))
    assert not parked.read.any() and math.isnan(parked.engine_gap) and not parked.familiar


def test_une_voiture_faussee_par_un_choc(world):
    """Elle ne va droit que le volant tourné. L'écart est retiré ; trop grand, la voiture n'est plus lue et ses passages ne comptent plus."""
    model, other = world["model"], world["other"].as_seen(draw=5)
    whole, n = read(model, other), len(other.x)
    hit = np.arange(n) > n / 2
    slightly = replace(other, steering_deg=other.steering_deg + 4 * hit)
    drive = read(model, slightly)
    assert drive.read.sum() == whole.read.sum() and np.median(np.abs(drive.place - whole.place)[whole.read & hit]) < 0.1
    badly = replace(other, steering_deg=other.steering_deg + 12 * hit)
    drive = read(model, badly)
    assert drive.read[:n * 2 // 5].mean() > 0.9 and not drive.read[n * 3 // 5:].any()
    before, after = (usual_marks(drive_channels(s, d), world["corners"], CIRCUIT.n)["V3"] for s, d in ((other, whole), (badly, drive)))
    assert after is None or after["passes"] < before["passes"]


def test_un_releve_troue(world):
    """Quelques images manquées ne déplacent rien. Un long trou retire son passage, sans fausser les autres."""
    model, other = world["model"], world["other"].as_seen(draw=5)
    n = np.arange(len(other.x))

    def marks(kept):
        s = seen(5000 + n[kept], other.t[kept], (other.x / CIRCUIT.n % 1.0)[kept], other.steering_deg[kept], other.gear[kept],
                 other.surface[kept], other.lap[kept], CIRCUIT.n)
        return usual_marks(drive_channels(s, read(model, s)), world["corners"], CIRCUIT.n)

    whole, holed = marks(n >= 0), marks(n % (5 * RATE) > 3)
    for corner, there in whole.items():
        assert holed[corner]["passes"] == there["passes"]
        assert [holed[corner][k] for k in ("brake_m", "turn_in_m", "release_m")] == pytest.approx([there[k] for k in ("brake_m", "turn_in_m", "release_m")], abs=1)
    braking = int(np.searchsorted(other.x, (2 + world["corners"][2]["apex_pct"]) * CIRCUIT.n - 40))
    without = marks((n < braking) | (n > braking + 30))
    assert without["V3"]["passes"] == whole["V3"]["passes"] - 1
    assert without["V3"]["release_m"] == pytest.approx(whole["V3"]["release_m"], abs=3)


def test_trop_peu_de_mes_tours(world):
    short = replace(world["me"], speed=np.zeros_like(world["me"].speed))
    with pytest.raises(NotEnoughLaps):
        learn([short])


# ---------------------------------------------------------------- le repère de la piste

def test_le_repere_retrouve_la_ligne_d_iracing(world):
    """Sa courbure, avec ses sauts, et ma place : jamais données, tirées de mes seules positions."""
    track = world["model"].track
    middle = np.arange(KNOT_M / 2, CIRCUIT.n, KNOT_M)           # loin des nœuds
    assert track.at(middle, "bend") == pytest.approx(REFERENCE_BEND[(middle * FINE).astype(int)], abs=1.5e-3)
    r = world["me"]
    xy = plane(r.lat, r.lon, track.origin)
    a, b = (np.flatnonzero(np.floor(r.seen.x / CIRCUIT.n) == n) for n in (1, 2))
    x = np.arange(50.0, CIRCUIT.n - 50, 5)                      # deux passages au même avancement : leur distance est l'écart de place
    apart = [np.interp(x, r.seen.x[i] % CIRCUIT.n, v[i]) for v in (track.place(r), xy[:, 0], xy[:, 1]) for i in (a, b)]
    assert np.abs(apart[1] - apart[0]) == pytest.approx(np.hypot(apart[3] - apart[2], apart[5] - apart[4]), abs=0.02)


# ---------------------------------------------------------------- ce que le replay donne

def test_images_manquees_et_ligne_franchie():
    frames = np.array([700, 701, 702, 705, 706, 707])
    late = np.array([0, 0, 1, 1, 0, 0]) / RATE                  # l'heure lue avec l'image a parfois une image de retard
    s = seen(frames, 100 + (frames - 700) / RATE - late, [0.996, 0.998, 0.0, 0.006, -1, 0.010], [10, 10, 20, 30, 30, 30], [2, 2, 3, 3, 3, 3],
             [3, 3, 3, 3, 1, 3], [4, 4, 5, 5, 5, 5], 1000.0)
    assert s.t == pytest.approx(100 + np.arange(8) / RATE)
    assert s.x == pytest.approx([996, 998, 1000, 1002, 1004, 1006, 1008, 1010])      # comblé, et sans retour à zéro
    assert s.steering_deg == pytest.approx([10, 10, 20, 70 / 3, 80 / 3, 30, 30, 30]) and s.lap.tolist() == [4, 4, 5, 5, 5, 5, 5, 5]
    assert s.pit.tolist() == [False] * 6 + [True, False]
    with pytest.raises(ValueError):
        seen(frames, frames / RATE, [-1.0] * 6, [0] * 6, [0] * 6, [-1] * 6, [0] * 6, 1000.0)


def test_trou_sur_la_ligne_et_prises_qui_se_chevauchent():
    """Un trou court se devine, tour compris ; à une image de plus, la voiture n'est pas vue. L'ordre des images ne compte pas."""
    def crossing(frames):
        lap = np.where(frames < 105, 4, 5)                                  # la ligne est franchie à l'image 105
        return seen(frames, frames / RATE, (0.9791 + frames * 2e-4) % 1, frames / 10, [3] * len(frames), [3] * len(frames), lap, 1000.0)

    whole = crossing(np.arange(200))
    short, long = (crossing(np.r_[np.arange(100), np.arange(100 + missed, 200)]) for missed in (8, 9))
    for s in (short, long, crossing(np.r_[np.arange(90, 200), np.arange(110)])):        # la dernière : deux prises, la suite d'abord
        assert s.x == pytest.approx(whole.x) and s.steering_deg == pytest.approx(whole.steering_deg)
        assert s.lap.tolist() == whole.lap.tolist() == [4] * 105 + [5] * 95
    assert (short.surface == 3).all()
    assert long.surface.tolist() == [3] * 100 + [-1] * 9 + [3] * 91


def test_vu_comme_un_replay(world):
    r = world["me"]
    s = r.as_seen(draw=1)
    assert np.std(s.x - r.seen.x) == pytest.approx(0.002, rel=0.05)
    even = len(s.x) // 2 * 2
    assert (s.steering_deg[:even:2] == s.steering_deg[1:even:2]).all()                       # une image sur deux
    assert np.abs(s.steering_deg[::2] - r.seen.steering_deg[::2]).max() < 0.47 + 0.024 * np.abs(r.seen.steering_deg).max()
    assert (r.as_seen(draw=1).x == s.x).all() and (r.as_seen(draw=2).x != s.x).any()


# ---------------------------------------------------------------- les outils

def test_polynome_glissant():
    t = np.arange(50) * 0.1
    assert polynomial(t ** 2, 7, 2, 1, 0.1)[5:-5] == pytest.approx(2 * t[5:-5])
    assert polynomial(3 * t, 7, 1) == pytest.approx(3 * t)                  # la pente est gardée au bord
    ring = np.sin(np.arange(60) * 2 * math.pi / 60)
    assert polynomial(ring, 5, 2, 1, 2 * math.pi / 60, loop=True) == pytest.approx(np.cos(np.arange(60) * 2 * math.pi / 60), abs=0.01)
    assert shifted(np.arange(5), 2).tolist() == [2, 3, 4, 4, 4]
    assert runs(np.array([0, 1, 1, 0, 1, 1, 1], bool), 3) == [(4, 7)]


def test_regression_toujours_la_meme_et_sans_entree_morte():
    draw = np.random.default_rng(1)
    x = draw.normal(size=(4000, 3)).astype(np.float32)
    x[:, 2] = 7                                                             # jamais vue bouger
    y = np.tanh(x[:, 0]) * x[:, 1]
    fitted = Regression(200, 1.5, 1e-4, draws=2, robust=True).fit(x[:3000], y[:3000])
    guess = fitted.predict(x[3000:])[:, 0]
    assert np.std(guess - y[3000:]) < 0.1
    assert (Regression(200, 1.5, 1e-4, draws=2, robust=True).fit(x[:3000], y[:3000]).predict(x[3000:])[:, 0] == guess).all()
    moved = x[3000:].copy()
    moved[:, 2] = 8
    assert (fitted.predict(moved)[:, 0] == guess).all()


def test_lisseur_un_freinage_franc(world):
    """Une ligne droite, 50 m/s, puis un freinage net de 8 m/s² : retrouvé à l'image près, sans déborder."""
    track = world["model"].track
    accel = np.where(np.arange(6 * RATE) < 3 * RATE, 0.0, -8.0)
    speed = 50 + np.cumsum(accel) * DT
    x = 5.0 + np.cumsum(speed) * DT + np.random.default_rng(0).normal(0, 0.002, len(speed))
    straight = replace(track, tables={k: np.zeros_like(v) if k in ("bend", "drift") else np.ones_like(v) for k, v in track.tables.items()})
    path = smooth(straight, x, np.zeros(len(x)), np.ones(len(x), bool), rounds=2)
    assert np.abs(path.speed - speed).max() < 0.25
    crossed = int(np.argmax(path.accel < -4))
    assert abs(crossed - 3 * RATE) <= 2 and np.abs(path.accel[:3 * RATE - 12]).max() < 0.5
