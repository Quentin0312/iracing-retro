"""Un circuit inventé, et mes séances simulées (tests/voiture_simulee.py) dessus, écrites comme iRacing les enregistre : l'avancement y
est la projection de la voiture sur une ligne de référence dont la courbure saute, comme dans le jeu."""
import math

import numpy as np

from iretro.other_driver.filters import polynomial
from iretro.telemetrie.synthetique import ecrire_ibt
from iretro.track_frame import plane
from tests.voiture_simulee import G, Track, race

# deux moitiés identiques : le circuit se referme. Rayons choisis pour que chaque virage fasse un nombre entier de mètres
CIRCUIT = Track([(330, 60.01 * 2 / math.pi, 90), (190, 100.01 * 2 / math.pi, 90)] * 2, seed=3)
KNOT_M = 20                     # la ligne d'iRacing : des arcs bout à bout, dont la courbure saute à chaque nœud
FINE = 4                        # points par mètre
YAML = "WeekendInfo:\n TrackID: 9999\n TrackLength: {km:.4f} km\n"
ORIGIN = (45.0, 5.0)
RPM_PER_MS = 150.0


def _curve(bend, step):
    """Points et caps d'une ligne dont on donne la courbure."""
    heading = np.concatenate([[0], np.cumsum(bend * step)])
    middle = (heading[1:] + heading[:-1]) / 2
    return np.concatenate([[[0, 0]], np.cumsum(np.stack([np.cos(middle), np.sin(middle)], axis=1) * step, axis=0)]), heading


REFERENCE_BEND = np.repeat(np.array(CIRCUIT.k).reshape(-1, KNOT_M).mean(1), KNOT_M * FINE)
REFERENCE, REFERENCE_HEADING = _curve(REFERENCE_BEND, 1 / FINE)


def _at(table, x, step):
    return np.stack([np.interp(x, np.arange(len(table)) * step, c) for c in np.reshape(table, (len(table), -1)).T], axis=1)


def positions(travelled, off):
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


def write_ibt(path, car, laps, seed, qualifying_s=0.0, **driver):
    """Une course simulée, écrite comme iRacing l'enregistre. `qualifying_s` : ses premières secondes sont une autre séance.
    Le moteur y reçoit des coups de gaz que ma pédale n'a pas donnés, comme quand la voiture rétrograde seule."""
    run = race(car, CIRCUIT, laps, seed, **driver)
    ch, truth = run["channels"], run["truth"]
    xy, progress = positions(truth["travelled"], np.array(truth["off"]))
    degree = plane(np.array([ORIGIN[0], ORIGIN[0] + 1]), np.array([ORIGIN[1] + 1, ORIGIN[1]]), ORIGIN)
    speed = np.array(ch["speed_kmh"]) / 3.6
    wheel = np.radians(polynomial(np.array(ch["steering_deg"]), 15, 1))         # le volant d'iRacing ne tremble pas
    engine = [0.75 if brake > 0.3 and k % 30 < 6 else pedal for k, (pedal, brake) in enumerate(zip(ch["throttle"], ch["brake"]))]
    ecrire_ibt(path, [
        ("SessionTime", 5, "s", ch["t"]), ("SessionNum", 2, "", [1 if t < qualifying_s else 2 for t in ch["t"]]), ("LapDistPct", 4, "%", (progress / CIRCUIT.n % 1.0).tolist()),
        ("Lap", 2, "", (progress // CIRCUIT.n + 1).astype(int).tolist()), ("Speed", 4, "m/s", speed.tolist()),
        ("Throttle", 4, "%", engine), ("ThrottleRaw", 4, "%", ch["throttle"]), ("Brake", 4, "%", ch["brake"]),
        ("SteeringWheelAngle", 4, "rad", wheel.tolist()), ("Gear", 2, "", [3] * len(speed)), ("RPM", 4, "revs/min", (speed * RPM_PER_MS).tolist()),
        *((name, 4, "m/s^2", [x * G for x in ch[key]]) for name, key in
          (("LatAccel", "lat_accel_g"), ("LongAccel", "long_accel_g"), ("VertAccel", "vert_accel_g"))),
        ("VelocityX", 4, "m/s", ch["velocity_x_ms"]), ("VelocityY", 4, "m/s", ch["velocity_y_ms"]),
        ("Lat", 5, "deg", (ORIGIN[0] + xy[:, 1] / degree[1, 1]).tolist()), ("Lon", 5, "deg", (ORIGIN[1] + xy[:, 0] / degree[0, 0]).tolist()),
        ("Alt", 4, "m", ch["alt_m"]), ("PlayerTrackSurface", 2, "", ch["track_surface"]), ("OnPitRoad", 1, "", [False] * len(speed)),
    ], YAML.format(km=CIRCUIT.n / 1000))
    return path
