"""La trajectoire d'une voiture à partir de son avancement et de la courbure lue à son volant.

Un lisseur de Kalman étendu (aller, puis retour) estime ensemble, à chaque image, six grandeurs qui s'expliquent l'une par
l'autre : l'avancement, la place en largeur, le cap, l'erreur commise sur la courbure, la vitesse et l'accélération. La seule
mesure est l'avancement, à quelques millimètres ; ma ligne habituelle ne sert que d'attache très lâche.

L'accélération change peu en ligne droite et d'un coup quand une pédale bouge : l'ampleur de ses variations est réestimée
autour de chaque image, d'une passe à l'autre, pour lisser fort sans arrondir les gestes.

Le trajet est coupé en morceaux qui se recouvrent, calculés tous à la fois : c'est ce qui rend le calcul rapide avec numpy.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .filters import runs
from .recording import DT, RATE
from .track import Track

CORE, LEAD = 20 * RATE, 10 * RATE       # images gardées de chaque morceau, et images de mise en route de chaque côté
BATCH = 64                              # morceaux calculés à la fois
SHORTEST = 4 * RATE                     # plus court, un passage en piste n'est pas lu

PROGRESS_SD = 0.004                     # m
JERK = 2.0                              # variation ordinaire de l'accélération, (m/s²)² par seconde
JERK_AROUND = 3                         # images de part et d'autre pour la réestimer
BEND_SD, BEND_M = 0.08, 10.0            # erreur relative de la courbure lue au volant, et distance où elle s'oublie
HEADING_NOISE = 1.265e-4                # dérive du cap, radians par racine de seconde et par m/s
PRIOR_M = 100.0                         # ma ligne ne compte que pour une mesure tous les 100 m...
PRIOR_SPREAD, HEADING_SD = 1.5, 0.045   # ... à 1,5 fois mon propre étalement près, et 0,045 rad près
NOTHING = 1e9                           # variance d'une mesure absente

X, Y, HEADING, ERROR, SPEED, ACCEL = range(6)


@dataclass
class Path:
    """Une valeur par image, NaN là où la voiture n'est pas lue."""
    place: np.ndarray           # mètres à gauche de ma ligne médiane
    speed: np.ndarray           # m/s, le long de sa propre trajectoire
    accel: np.ndarray           # m/s²
    bend: np.ndarray            # courbure de sa trajectoire, 1/m, positive à gauche
    bend_gap: np.ndarray        # ce qu'elle tourne de plus que son volant ne le laissait attendre, en part
    place_sd: np.ndarray
    accel_sd: np.ndarray


def _pieces(usable: np.ndarray) -> list[tuple[int, int, int, int]]:
    """(début calculé, fin calculée, début gardé, fin gardée) de chaque morceau."""
    return [(max(a, k - LEAD), min(b, k + CORE + LEAD), k, min(b, k + CORE))
            for a, b in runs(usable, SHORTEST) for k in range(a, b, CORE)]


def _measure(m, p, k: int, seen, variance) -> None:
    """Corrige l'état par une mesure directe de sa grandeur `k`."""
    gain = p[:, :, k] / (p[:, k, k] + variance)[:, None]
    m += gain * (seen - m[:, k])[:, None]
    p -= gain[:, :, None] * p[:, k, :][:, None, :]


def _smooth(x, dt, bend, jerk, hold, hold_var, road, prior, start_speed):
    """Aller et retour sur des morceaux de même longueur, (images, morceaux). Rend les états, leurs variances, et la variation
    de l'accélération d'une image à l'autre qu'ils laissent attendre."""
    steps, n = x.shape
    scale, curve, drift = road
    place, place_var, heading = prior
    states, before = np.zeros((2, steps, n, 6))
    spreads, before_p = np.zeros((2, steps, n, 6, 6))
    moves = np.zeros((steps, n, 6, 6))
    moves[:] = np.eye(6)
    m = np.zeros((n, 6))
    m[:, X], m[:, Y], m[:, HEADING], m[:, SPEED] = x[0], place[0], heading[0], start_speed
    p = np.zeros((n, 6, 6))
    p[:, range(6), range(6)] = np.stack([np.full(n, PROGRESS_SD ** 2), place_var[0], np.full(n, HEADING_SD ** 2),
                                         np.full(n, BEND_SD ** 2), np.ones(n), np.full(n, 25.0)], axis=1)
    for i in range(steps):
        if i:
            h, k, c, wheel, d = scale[i - 1], curve[i - 1], drift[i - 1], bend[i - 1], dt[i]
            y, angle, error, v, a = m[:, Y], m[:, HEADING], m[:, ERROR], np.maximum(m[:, SPEED], 0.5), m[:, ACCEL]
            gap, cos, sin = h - k * y, np.cos(angle), np.sin(angle)
            turn, ahead, kept = wheel * (1 + error), v * cos / gap, np.exp(-v * d / BEND_M)
            by_y, by_angle, by_v = ahead * k / gap, -v * sin / gap, cos / gap
            f = moves[i]
            f[:, X, Y], f[:, X, HEADING], f[:, X, SPEED], f[:, X, ACCEL] = d * by_y, d * by_angle, d * by_v, d * d / 2 * by_v
            f[:, Y, Y], f[:, Y, HEADING], f[:, Y, SPEED] = 1 - d * c * by_y, d * (v * cos - c * by_angle), d * (sin - c * by_v)
            f[:, HEADING, Y], f[:, HEADING, HEADING] = -d * k * by_y, 1 - d * k * by_angle
            f[:, HEADING, ERROR], f[:, HEADING, SPEED] = d * v * wheel, d * (turn - k * by_v)
            f[:, ERROR, ERROR], f[:, SPEED, ACCEL] = kept, d
            m = np.stack([m[:, X] + d * ahead + d * d / 2 * a * by_v, y + d * (v * sin - c * ahead),
                          angle + d * (v * turn - k * ahead), kept * error, m[:, SPEED] + d * a, a], axis=1)
            p = f @ p @ f.transpose(0, 2, 1)
            q = jerk[i - 1]
            p[:, ACCEL, ACCEL] += q * d
            p[:, SPEED, SPEED] += q * d ** 3 / 3
            p[:, SPEED, ACCEL] += q * d ** 2 / 2
            p[:, ACCEL, SPEED] += q * d ** 2 / 2
            p[:, ERROR, ERROR] += BEND_SD ** 2 * (1 - kept ** 2)
            p[:, HEADING, HEADING] += (HEADING_NOISE * v) ** 2 * d
            p[:, Y, Y] += 1e-8 * (d > 0)
        before[i], before_p[i] = m, p
        m, p = m.copy(), p.copy()
        live = (dt[i] > 0) if i else np.ones(n, bool)
        _measure(m, p, X, x[i], np.where(live, PROGRESS_SD ** 2, NOTHING))
        _measure(m, p, ACCEL, hold[i], np.where(live, hold_var[i], NOTHING))
        loose = np.where(live, PRIOR_M / (np.maximum(m[:, SPEED], 3.0) * DT), NOTHING)
        _measure(m, p, Y, place[i], place_var[i] * loose)
        _measure(m, p, HEADING, heading[i], HEADING_SD ** 2 * loose)
        states[i], spreads[i] = m, p
    change = np.zeros((steps, n))
    for i in range(steps - 2, -1, -1):
        gain = np.linalg.solve(before_p[i + 1], moves[i + 1] @ spreads[i]).transpose(0, 2, 1)
        states[i] += (gain @ (states[i + 1] - before[i + 1])[:, :, None])[:, :, 0]
        spreads[i] += gain @ (spreads[i + 1] - before_p[i + 1]) @ gain.transpose(0, 2, 1)
        together = (spreads[i + 1][:, ACCEL] * gain[:, ACCEL]).sum(1)
        change[i] = np.maximum((states[i + 1][:, ACCEL] - states[i][:, ACCEL]) ** 2
                               + spreads[i + 1][:, ACCEL, ACCEL] + spreads[i][:, ACCEL, ACCEL] - 2 * together, 0) / DT
    return states, spreads, change


def smooth(track: Track, x: np.ndarray, bend: np.ndarray, usable: np.ndarray, rounds: int,
           hold: np.ndarray | None = None, hold_var: np.ndarray | None = None) -> Path:
    """`x` : avancement continu ; `bend` : courbure lue au volant ; `usable` : images où la voiture est en piste et en route.
    `hold`, `hold_var` : accélération déjà connue par ailleurs, et sa variance (celle du pied à fond)."""
    road = [track.between(x, name) for name in ("scale", "bend", "drift")]
    place_var = (PRIOR_SPREAD * track.at(x, "spread")) ** 2
    heading = np.arctan2(track.at(x, "drift"), track.at(x, "scale"))
    hold = np.zeros(len(x)) if hold is None else hold
    hold_var = np.full(len(x), NOTHING) if hold_var is None else hold_var
    out = np.full((6, len(x)), np.nan)
    pieces = _pieces(usable)
    for first in range(0, len(pieces), BATCH):
        batch = pieces[first:first + BATCH]
        a, b = (np.array([p[k] for p in batch]) for k in (0, 1))
        rows = np.arange((b - a).max())[:, None]
        at = np.minimum(a + rows, b - 1)
        dt = np.where(a + rows < b, DT, 0.0)            # après la fin d'un morceau, plus rien ne bouge
        speed = np.maximum(5.0, (x[a + 12] - x[a]) / (12 * DT))
        jerk = np.full(at.shape, JERK)
        for _ in range(rounds):
            states, spreads, change = _smooth(x[at] - x[a], dt, bend[at], jerk, hold[at], hold_var[at], [r[at] for r in road],
                                              (np.zeros(at.shape), place_var[at], heading[at]), speed)
            around = np.pad(change, ((JERK_AROUND + 1, JERK_AROUND), (0, 0)), mode="edge").cumsum(0)
            jerk = (JERK + (around[2 * JERK_AROUND + 1:] - around[:-2 * JERK_AROUND - 1]) / (2 * JERK_AROUND + 1)) / 2
        for w, (start, _, keep_a, keep_b) in enumerate(batch):
            i, k = slice(keep_a - start, keep_b - start), slice(keep_a, keep_b)
            out[:4, k] = states[i, w][:, [Y, SPEED, ACCEL, ERROR]].T
            out[4:, k] = np.sqrt(np.maximum(spreads[i, w][:, [Y, ACCEL], [Y, ACCEL]], 0)).T
    return Path(out[0], out[1], out[2], bend * (1 + out[3]), out[3], out[4], out[5])
