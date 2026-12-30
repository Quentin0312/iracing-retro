"""Les bords de la piste, d'après mes propres tours.

iRacing ne donne nulle part la place des bords. Mais ma télémétrie dit sur quel revêtement est le centre de ma voiture :
là où il passe de la route à la ligne blanche (ou au vibreur, ou à l'herbe), le bord est là, à 0,1 m près. Mesuré le
30/12/2026 : l'autre façon de le voir, un pneu qui touche le vibreur, tombe 0,2 m plus loin, partout.

Le bord ne se connaît donc que là où je l'ai touché. Ailleurs, on garde jusqu'où je roule d'habitude, et `*_line` dit de quel
genre est chaque point : la carte ne trace une ligne blanche que là où elle a été mesurée.
"""
from __future__ import annotations

import numpy as np

from ..track_frame import plane

STEP_M = 4.0
ROAD = (*range(1, 9),)      # irsdk_TrkSurf : asphalte 1 à 4, béton 5 et 6, terre d'un circuit en terre 7 et 8 ; au-delà, peinture, vibreur, herbe...
OFF_TRACK, ON_TRACK = 0, 3  # surfaces d'iRacing : la voiture roule, hors des stands
HALF_CAR_M = 0.9            # la route va au moins jusqu'à mes roues
MIN_SPEED_KMH = 30.0
FULL_LAP, CLEAN_LAP = 0.95, 0.95    # part du tour couverte, part sur la piste : les tours qui donnent la ligne médiane
FAR_M = 14.0                # plus loin de ma ligne médiane, je ne suis plus sur la route
USUAL = 0.95                # là où je vais 19 fois sur 20
BEYOND = 0.10               # une ligne au-delà de laquelle je roule souvent n'est pas un bord : grille de départ, ligne d'arrivée
JUMP_M = 0.8                # un bord mesuré s'aligne sur ses voisins à moins de ça
REACH = 2                   # points voisins où les chercher
SMOOTH_M = 10.0             # lissage du bord dessiné (écart type d'une cloche), et ce qu'y pèse un point mesuré face à un autre
MEASURED = 8.0


def _samples(ch: dict, length_m: float, origin: tuple[float, float]) -> np.ndarray:
    """Mes images qui comptent, une par ligne : avancement, est, nord, sur la route ou non, tour."""
    def column(name):
        return np.array([np.nan if v is None else v for v in ch[name]], float)

    x, speed, surface, pit = column("lap_pct") * length_m, column("speed_kmh"), column("track_surface"), column("on_pit_road")
    place = plane(column("lat"), column("lon"), origin)
    road = np.isin(column("surface_material"), ROAD) & (surface == ON_TRACK)
    kept = np.isfinite(x) & np.isfinite(place).all(1) & (speed >= MIN_SPEED_KMH) & (pit == 0) & np.isin(surface, (OFF_TRACK, ON_TRACK))
    return np.column_stack([x, place, road, column("lap")])[kept]


def _median_line(races: list[np.ndarray], grid: np.ndarray, length_m: float) -> np.ndarray | None:
    """Ma ligne médiane, de mes tours entiers restés sur la piste ; None sans aucun."""
    lines = []
    for s in races:
        for lap in np.unique(s[:, 4]):
            one = s[s[:, 4] == lap]
            x = np.unwrap(one[:, 0], period=length_m)       # le numéro du tour change parfois une image avant ou après l'avancement
            ahead = np.concatenate([[True], np.diff(np.maximum.accumulate(x)) > 0])
            x, one = x[ahead], one[ahead]
            if np.ptp(x) >= FULL_LAP * length_m and one[:, 3].mean() >= CLEAN_LAP:
                lines.append(np.column_stack([np.interp(grid, x, one[:, k], period=length_m) for k in (1, 2)]))
    return np.median(lines, axis=0) if lines else None


def _near(values: np.ndarray, reach: int) -> np.ndarray:
    """Les valeurs autour de chaque point du tour, une colonne par voisin."""
    return np.column_stack([np.roll(values, k) for k in range(-reach, reach + 1)])


def _lines(found: np.ndarray) -> np.ndarray:
    """Les bords mesurés, sans ceux que leurs voisins démentent ni ceux qui sont seuls."""
    around = _near(found, REACH)
    around[:, REACH] = np.nan
    known = np.isfinite(around).any(1) & np.isfinite(found)
    out = np.full(len(found), np.nan)
    with np.errstate(invalid="ignore"):
        middle = np.array([np.nanmean(row) if ok else np.nan for row, ok in zip(around, known)])
        out[known & (np.abs(found - middle) <= JUMP_M)] = found[known & (np.abs(found - middle) <= JUMP_M)]
    return out


def _side(cells: list[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray]:
    """(bord mesuré, jusqu'où je roule d'habitude) à chaque point, en mètres vers l'extérieur. `cells` : à chaque point, mes
    places en largeur, positives de ce côté, et si j'y étais sur la route."""
    line, usual = np.full(len(cells), np.nan), np.full(len(cells), np.nan)
    for i, (y, road) in enumerate(cells):
        if road.sum() < 3:
            continue
        on, middle = y[road], np.median(y[road])
        off = y[~road & (y > middle)]
        if len(off) and np.mean(on > off.min()) <= BEYOND:
            line[i] = off.min()
        usual[i] = np.quantile(on, USUAL) + HALF_CAR_M
    return _lines(line), usual


def _drawn(line: np.ndarray, usual: np.ndarray, step: float) -> np.ndarray:
    """Le bord à dessiner : la ligne où elle est mesurée, ailleurs jusqu'où je vais, d'une courbe douce."""
    n, seen = len(line), np.isfinite(line)
    raw = np.where(seen, line, usual)
    at = np.flatnonzero(np.isfinite(raw))
    raw = np.interp(np.arange(n), at, raw[at], period=n)
    reach = round(3 * SMOOTH_M / step)
    bell = np.exp(-0.5 * (np.arange(-reach, reach + 1) * step / SMOOTH_M) ** 2)
    weight = np.where(seen, MEASURED, 1.0)
    return _near(raw * weight, reach) @ bell / (_near(weight, reach) @ bell)


def measure_edges(races: list[dict], length_m: float, origin: tuple[float, float], step_m: float = STEP_M) -> dict | None:
    """Les deux bords, un point tous les `step_m` mètres d'avancement environ, des voies de mes courses sur ce circuit
    (telemetrie.json.gz, à partir de la 1.3). None sans tour entier."""
    seen = [_samples(ch, length_m, origin) for ch in races]
    n = round(length_m / step_m)
    step = length_m / n
    grid = np.arange(n) * step
    centre = _median_line(seen, grid, length_m)
    if centre is None:
        return None
    ahead = np.roll(centre, -1, 0) - np.roll(centre, 1, 0)
    left_of = np.column_stack([-ahead[:, 1], ahead[:, 0]]) / np.hypot(*ahead.T)[:, None]
    s = np.vstack(seen)
    along = lambda table: np.column_stack([np.interp(s[:, 0], grid, c, period=length_m) for c in table.T])    # noqa: E731
    y = ((s[:, 1:3] - along(centre)) * along(left_of)).sum(1)
    near = np.abs(y) <= FAR_M
    cell, y, road = (np.rint(s[near, 0] / step).astype(int) % n), y[near], s[near, 3] > 0
    order = np.argsort(cell, kind="stable")
    y, road = y[order], road[order]
    first = np.searchsorted(cell[order], np.arange(n + 1))
    out = {"step_m": step}
    for name, sign in (("left", 1), ("right", -1)):
        line, usual = _side([(sign * y[a:b], road[a:b]) for a, b in zip(first, first[1:])])
        place = centre + left_of * (sign * _drawn(line, usual, step))[:, None]
        out[name] = [[round(float(a), 2), round(float(b), 2)] for a, b in place]
        out[f"{name}_line"] = np.isfinite(line).tolist()
    return out
