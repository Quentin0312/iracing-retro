"""Ce que la seule position dit du pilotage de n'importe quelle voiture : vitesse et début de freinage.

La trace donne l'avancement de toutes les voitures environ quatre fois par seconde (lecture en x16). C'est
peu, mais très précis, à condition de lire l'heure comme il faut : `frame_clock`. On en tire, à chaque tour
et sans relire le replay, la vitesse partout et l'endroit où chaque pilote commence à freiner.

Vérifié le 24/12/2026 en gardant une image sur seize d'enregistrements complets (docs/format-reference.md) :
début de freinage d'un autre pilote face à ses feux stop, 64 sur 66 retrouvés, aucun en trop, dispersion
médiane 0,03 s (1,1 m) ; le mien face à ma télémétrie, 102 sur 104, aucun en trop, même dispersion. Il est
vu 0,08 à 0,13 s après l'appui sur la pédale (le temps que la voiture ralentisse), pareil pour tous : on
compare deux pilotes entre eux, jamais cet instant à une télémétrie. La **fin** du freinage n'est pas sûre
(0,2 s de dispersion) : elle n'est pas donnée.
"""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass

from .donnees import TROU_MAX_S

FRAMES_PER_S = 60            # iRacing enregistre et rejoue 60 images par seconde
CLOCK_TOLERANCE = 0.4        # en images : un arrondi au centième décale au plus de 0,3 image
MIN_STEP_S = 0.2             # pas de mesure de l'accélération ; plus fin, le bruit l'emporte
BRAKE_DECEL = 4.0            # m/s² : au-delà, on freine (lever le pied ralentit moins, même à haute vitesse)
STILL_BRAKING_DECEL = 2.0    # m/s² : en deçà, ce n'est plus le même freinage
COAST_DECEL = 1.5            # m/s² : au plus, ce que la voiture perdait déjà avant de freiner
MIN_BRAKE_SPEED = 12.0       # m/s : pas les manœuvres ni l'arrivée au stand
MIN_DROP = 5.0               # m/s : un vrai freinage fait perdre au moins 18 km/h ; en deçà, un lever de pied
# L'avancement est gardé à 5 décimales de tour : 4 cm sur 4 km, 25 cm sur la Nordschleife. Au-delà de cette
# longueur, l'arrondi fait bouger un début de freinage de plus de 5 m : on ne le donne pas.
MAX_LENGTH_M = 10_000.0


@dataclass(frozen=True)
class Braking:
    at_s: float              # instant où la voiture commence à ralentir franchement
    distance: float          # où, en tours depuis le départ
    drop: float              # vitesse perdue pendant ce freinage, en m/s


def frame_clock(t: list[float]) -> list[float]:
    """Les mêmes instants, sans leur arrondi au centième : chacun tombe sur une image du replay, à 1/60 s
    près exactement. Rend l'instant d'un passage dix fois plus précis (0,3 ms au lieu de 2, médiane).
    Des instants qui ne suivent pas cette cadence sont rendus tels quels."""
    if not t:
        return t
    turn = 2 * math.pi
    c = sum(math.cos(turn * x * FRAMES_PER_S) for x in t)
    s = sum(math.sin(turn * x * FRAMES_PER_S) for x in t)
    phase = math.atan2(s, c) / turn                          # où tombent les images, en fraction d'image
    frames = [round(x * FRAMES_PER_S - phase) for x in t]
    off = sum(1 for x, k in zip(t, frames) if abs(x * FRAMES_PER_S - phase - k) > CLOCK_TOLERANCE)
    if off > len(t) // 100:
        return t
    return [(k + phase) / FRAMES_PER_S for k in frames]


def _stretches(t: list[float], d: list[float | None]) -> list[tuple[list[float], list[float]]]:
    """La course d'une voiture sans ses trous, un point toutes les MIN_STEP_S au moins."""
    out: list[tuple[list[float], list[float]]] = []
    for ti, di in zip(t, d):
        if di is None:
            continue
        if not out or ti - out[-1][0][-1] > TROU_MAX_S:
            out.append(([ti], [di]))
        elif ti - out[-1][0][-1] >= MIN_STEP_S:
            out[-1][0].append(ti)
            out[-1][1].append(di)
    return [s for s in out if len(s[0]) > 1]


def speeds(t: list[float], d: list[float | None], length_m: float) -> tuple[list[float], list[float]]:
    """Vitesse (m/s) au milieu de chaque intervalle : (instants, vitesses)."""
    when: list[float] = []
    speed: list[float] = []
    for ts, ds in _stretches(t, d):
        for i in range(len(ts) - 1):
            when.append((ts[i] + ts[i + 1]) / 2)
            speed.append((ds[i + 1] - ds[i]) * length_m / (ts[i + 1] - ts[i]))
    return when, speed


def brakings(t: list[float], d: list[float | None], length_m: float) -> list[Braking]:
    """Chaque freinage d'une voiture, dans l'ordre. Son début est l'instant où la vitesse d'avant,
    prolongée, croise celle de pleine décélération. Aucun sur un circuit de plus de MAX_LENGTH_M."""
    out: list[Braking] = []
    if length_m > MAX_LENGTH_M:
        return out
    for ts, ds in _stretches(t, d):
        tm = [(a + b) / 2 for a, b in zip(ts, ts[1:])]
        v = [(ds[i + 1] - ds[i]) * length_m / (ts[i + 1] - ts[i]) for i in range(len(tm))]
        a = [(v[i + 1] - v[i]) / (tm[i + 1] - tm[i]) for i in range(len(tm) - 1)]     # entre v[i] et v[i + 1]
        i = 2
        while i < len(a):
            if a[i] >= -BRAKE_DECEL or v[i] <= MIN_BRAKE_SPEED:
                i += 1
                continue
            first = i
            while first > 2 and a[first - 1] < -STILL_BRAKING_DECEL:
                first -= 1
            last = i
            while last + 1 < len(a) and a[last + 1] < -STILL_BRAKING_DECEL:
                last += 1
            before = first - 1                                    # dernier intervalle d'avant le freinage
            full = min(range(i, min(i + 2, last + 1)), key=a.__getitem__)
            i = last + 1
            drop = v[before] - v[last + 1]
            if drop < MIN_DROP:
                continue
            slope = max(a[before - 1], -COAST_DECEL)              # avant tout freinage, même partiel
            at = (v[full + 1] - a[full] * tm[full + 1] - v[before] + slope * tm[before]) / (slope - a[full])
            at = min(max(at, tm[before]), tm[full + 1])
            k = min(bisect.bisect_right(ts, at) - 1, len(ts) - 2)
            w = (at - ts[k]) / (ts[k + 1] - ts[k])
            out.append(Braking(at, ds[k] + w * (ds[k + 1] - ds[k]), drop))
    return out
