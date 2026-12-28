"""Tracé du circuit reconstitué à partir du replay.

Le replay ne donne pas de coordonnées GPS. Il donne en revanche, pour la
voiture suivie par la caméra (calée sur ma voiture pendant le parcours), son
cap (`YawNorth`, en radians par rapport au nord) ; et pour toutes les
voitures leur avancement sur le tour (`CarIdxLapDistPct`). En avançant pas à
pas de la distance parcourue (avancement × longueur du circuit) dans la
direction du cap, on redessine le tour. Chaque tour propre est redessiné,
corrigé pour se refermer sur la ligne, puis tous sont moyennés.

Le résultat est une ligne de points (avancement sur le tour, x, y) en mètres,
x vers l'est et y vers le nord. Toute voiture se place ensuite sur la carte à
partir de son seul avancement : c'est ce qu'utilisera l'application.

Le sens de rotation de `YawNorth` est horaire (vérifié sur une vraie course
d'Oulton Park : le tracé tourne dans le sens des aiguilles d'une montre, comme
le circuit). S'il s'inversait, la carte sortirait en miroir : changer
HEADING_CLOCKWISE.
"""
from __future__ import annotations

import math
import statistics

from .formats import CIRCUIT

FORMAT, VERSION = CIRCUIT.name, CIRCUIT.version   # format décrit dans iretro.formats
POINTS = 500                 # points du tracé (un tous les 10 m sur un circuit de 5 km)
HEADING_CLOCKWISE = True     # YawNorth croît dans le sens horaire (cap de boussole)
MIN_LAPS = 1
MAX_CLOSURE = 0.01           # un tour non propre ne sert que s'il se referme à moins de 1 % de la longueur du circuit


def track_length_m(weekend: dict | None) -> float | None:
    """Longueur du circuit depuis WeekendInfo.TrackLength (« 4.01 km »)."""
    raw = str((weekend or {}).get("TrackLength") or "").strip()
    if not raw:
        return None
    try:
        value = float(raw.split()[0].replace(",", "."))
    except ValueError:
        return None
    unit = raw.split()[1].lower() if len(raw.split()) > 1 else "km"
    return value * (1609.344 if unit.startswith("mi") else 1000.0)


def _direction(heading: float) -> tuple[float, float]:
    """Vecteur unitaire (est, nord) du cap."""
    if HEADING_CLOCKWISE:
        return math.sin(heading), math.cos(heading)
    return -math.sin(heading), math.cos(heading)


def _mean_angle(a: float, b: float) -> float:
    return math.atan2(math.sin(a) + math.sin(b), math.cos(a) + math.cos(b))


def _interp(pts: list[tuple[float, float, float]], d: float) -> tuple[float, float] | None:
    for (d0, x0, y0), (d1, x1, y1) in zip(pts, pts[1:]):
        if d0 <= d <= d1:
            w = (d - d0) / (d1 - d0) if d1 > d0 else 0.0
            return x0 + (x1 - x0) * w, y0 + (y1 - y0) * w
    return None


def _lap_shape(samples: list[tuple[float, float]], length_m: float, lap_start: float
               ) -> tuple[list[tuple[float, float, float]], float] | None:
    """Redessine un tour. samples : (distance en tours, cap), qui débordent un peu
    du tour [lap_start, lap_start + 1]. Renvoie les points (avancement, x, y),
    partant de (0, 0) sur la ligne et refermés, et l'erreur de fermeture en m."""
    if len(samples) < 20:
        return None
    pts = [(samples[0][0], 0.0, 0.0)]
    x = y = 0.0
    for (d0, h0), (d1, h1) in zip(samples, samples[1:]):
        step = (d1 - d0) * length_m
        if step < 0 or step > 0.05 * length_m:  # recul ou trou : tour inexploitable
            return None
        ex, ny = _direction(_mean_angle(h0, h1))
        x += step * ex
        y += step * ny
        pts.append((d1, x, y))
    a, b = _interp(pts, lap_start), _interp(pts, lap_start + 1.0)
    if a is None or b is None:
        return None
    ex_err, ny_err = b[0] - a[0], b[1] - a[1]
    inner = [(d - lap_start, px - a[0], py - a[1]) for d, px, py in pts if lap_start < d < lap_start + 1.0]
    shape = [(0.0, 0.0, 0.0)] + inner + [(1.0, ex_err, ny_err)]
    # correction de fermeture, répartie le long du tour
    return [(f, px - ex_err * f, py - ny_err * f) for f, px, py in shape], math.hypot(ex_err, ny_err)


def _resample(shape: list[tuple[float, float, float]], n: int) -> list[tuple[float, float]]:
    out = []
    j = 0
    for i in range(n):
        f = i / n
        while j + 1 < len(shape) - 1 and shape[j + 1][0] < f:
            j += 1
        (f0, x0, y0), (f1, x1, y1) = shape[j], shape[j + 1]
        w = (f - f0) / (f1 - f0) if f1 > f0 else 0.0
        out.append((x0 + (x1 - x0) * w, y0 + (y1 - y0) * w))
    return out


def reconstruct(times: list[float], dist: list[float | None], heading: list[float | None],
                laps: list[tuple[int, float, float]], length_m: float | None,
                followed: list[int | None] | None = None, player: int | None = None) -> dict | None:
    """Tracé moyen sur les tours donnés.

    times, dist, heading : échantillons de ma voiture (distance en tours depuis
    le départ, cap YawNorth). laps : tours à redessiner (numéro, début, fin).
    followed : CamCarIdx de chaque échantillon ; seuls ceux où la caméra suit
    bien ma voiture sont utilisés. Renvoie None si les données manquent.
    """
    if not length_m or not laps:
        return None
    shapes, closures = [], []
    for n, t0, t1 in laps:
        smp = []
        for k, tk in enumerate(times):
            if tk < t0 - 1 or tk > t1 + 1:
                continue
            if dist[k] is None or heading[k] is None:
                continue
            if followed is not None and player is not None and followed[k] not in (None, player):
                continue
            smp.append((dist[k], heading[k]))
        # on garde exactement le tour n-1 → n en distance
        lo, hi = n - 1.0, float(n)
        smp = [s for s in smp if lo - 0.01 <= s[0] <= hi + 0.01]
        drawn = _lap_shape(smp, length_m, lo)
        if drawn is None:
            continue
        shapes.append(_resample(drawn[0], POINTS))
        closures.append(drawn[1])  # erreur de fermeture avant correction : qualité du tracé
    if len(shapes) < MIN_LAPS:
        return None
    pts = [(statistics.fmean(s[i][0] for s in shapes), statistics.fmean(s[i][1] for s in shapes))
           for i in range(POINTS)]
    drawn = sum(math.dist(pts[i], pts[(i + 1) % POINTS]) for i in range(POINTS))
    return {
        "format": FORMAT, "version": VERSION,
        "source": "cap YawNorth + avancement sur le tour",
        "sens_cap": "horaire" if HEADING_CLOCKWISE else "trigonométrique",
        "tours_utilises": len(shapes),
        "longueur_officielle_m": round(length_m, 1),
        "longueur_tracee_m": round(drawn, 1),
        "fermeture_moyenne_m": round(statistics.fmean(closures), 1),
        "points": [[round(i / POINTS, 4), round(x, 1), round(y, 1)] for i, (x, y) in enumerate(pts)],
    }


def position_on_map(circuit: dict, pct: float) -> tuple[float, float]:
    """Coordonnées (x, y) d'une voiture à l'avancement pct (0 à 1) sur le tour."""
    pts = circuit["points"]
    n = len(pts)
    f = (pct % 1.0) * n
    i = int(f) % n
    j = (i + 1) % n
    w = f - int(f)
    return pts[i][1] + (pts[j][1] - pts[i][1]) * w, pts[i][2] + (pts[j][2] - pts[i][2]) * w


def turning(circuit: dict) -> list[float]:
    """De combien la piste tourne à chaque point du tracé, en degrés : positif à droite, négatif à gauche."""
    pts = [(x, y) for _, x, y in circuit["points"]]
    headings = [math.degrees(math.atan2(x1 - x0, y1 - y0)) for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1])]
    return [(b - a + 180.0) % 360.0 - 180.0 for a, b in zip(headings[-1:] + headings, headings)]
