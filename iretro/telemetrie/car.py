"""Les repères de la voiture, mesurés dans ma télémétrie : ce qui remplace tout réglage par voiture.

Un geste a la même définition sur toutes les voitures ; ce qui change, c'est combien un pneu glisse quand tout va bien
et jusqu'où il tient. Ce module le mesure sur mes propres tours, par la physique, sans rien savoir de la voiture :

1. **Voiture droite** (`offsets`). En ligne droite, une voiture va où elle pointe. Un choc peut la fausser : elle roule
   de travers et le volant n'est plus centré. L'écart est relevé ligne droite par ligne droite et retiré.
2. **Géométrie** (`geometry`). La feuille de réglages donne le poids de chaque roue, donc la place du centre. Loin de la
   limite, le travers de la voiture et l'angle du volant sont proportionnels à la courbe suivie et à la force latérale.
   Les vitesses différentes d'un virage à l'autre séparent les deux : on lit la démultiplication du volant et, sans
   feuille de réglages, la distance du centre à l'essieu arrière.
3. **Dérive de chaque essieu** (`slips`), en degrés, l'avant et l'arrière séparément.
4. **Courbe du pneu** (`tyre`). La force d'un essieu monte avec sa dérive puis plafonne. La dérive où elle ne monte plus
   (`full_deg`) est l'unité de mesure de tous les seuils : 0,5 veut dire la même chose sur une monoplace et sur une GT.
   La force est rapportée à la charge du moment : bosses et creux (accélération verticale) et appui aérodynamique
   (`aero`, mesuré par la même occasion).

La seule valeur supposée est l'empattement (2,6 m), qui ne joue que sur la répartition entre avant et arrière.

Théorie : docs/connaissances/dynamique-et-pneus.md ; mesures sur de vraies courses : docs/connaissances-appliquees.md.
Bibliothèque standard seulement.
"""
from __future__ import annotations

import bisect
import math
import statistics

from ..values import rounded

GRAVITY = 9.80665
WHEELBASE_M = 2.6           # une erreur de 10 % ici change la dérive de l'avant d'autant, pas celle de l'arrière
AXLES = ("front", "rear")
MIN_SAMPLES = 600           # 10 s de virage : en dessous, rien n'est mesuré
REAR_SHARE = (0.42, 0.62)   # du centre à l'essieu arrière, en part de l'empattement : toutes les voitures de course y tiennent
RATIO = (4, 40)             # degrés de volant pour 1° de roue : au-delà, la mesure n'a pas de sens
CALM_SAMPLES = 6000         # assez pour la géométrie ; au-delà, seulement plus long
FULL_REACH = 2.5            # la dérive complète se lit si j'ai approché la limite : au plus 2,5 fois la plus grande atteinte (78 % de l'adhérence)
AERO_STEPS = (0.0, 1e-4, 2e-4, 3e-4, 4.5e-4, 6e-4, 8e-4, 1.1e-3, 1.5e-3)       # appui : part du poids par (m/s)²
AERO_SPEEDS = 2.0           # l'appui se lit en comparant des virages lents et rapides : v² deux fois plus grand au moins
AERO_GAIN = 0.75            # de l'appui seulement s'il réduit l'écart d'un quart : sans appui, il varie de ± 15 % d'une course à l'autre


def quantile(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return s[min(len(s) - 1, int(q * len(s)))]


# ---------------------------------------------------------------- 1. voiture droite

def offsets(s) -> tuple[list[float], list[float]]:
    """(travers en radians, volant en degrés) de la voiture en ligne droite, à chaque instant."""
    blocks, run = [], []
    limit = 0.06 * s.max_lat + 0.02
    for i in range(s.n + 1):
        straight = (i < s.n and s.valid[i] and s.speed[i] >= 72 and abs(s.lat[i]) < limit and abs(s.yaw[i]) < 3
                    and s.brake[i] < 0.02 and s.steer_known[i])
        if straight:
            run.append(i)
        elif run:
            if s.t[run[-1]] - s.t[run[0]] >= 0.3:
                blocks.append((s.t[run[len(run) // 2]], statistics.median(s.vy[k] / s.vx[k] for k in run),
                               statistics.median(s.steer[k] for k in run)))
            run = []
    if len(blocks) < 5:
        return [0.0] * s.n, [0.0] * s.n
    times = [b[0] for b in blocks]
    # médiane de neuf lignes droites voisines : insensible à une ligne agitée, mais garde net le moment d'un choc
    drift, wheel = ([statistics.median(b[c] for b in blocks[max(0, k - 4):k + 5]) for k in range(len(blocks))] for c in (1, 2))
    middle = [(a + b) / 2 for a, b in zip(times, times[1:])]
    nearest = [bisect.bisect_left(middle, t) for t in s.t]
    return [drift[k] for k in nearest], [wheel[k] for k in nearest]


# ---------------------------------------------------------------- 2. géométrie

def _solve(m: list[list[float]], y: list[float]) -> list[float]:
    """Système linéaire symétrique (élimination de Gauss) ; m et y sont modifiés."""
    n = len(y)
    for k in range(n):
        pivot = max(range(k, n), key=lambda r: abs(m[r][k]))
        m[k], m[pivot], y[k], y[pivot] = m[pivot], m[k], y[pivot], y[k]
        for r in range(k + 1, n):
            f = m[r][k] / m[k][k]
            y[r] -= f * y[k]
            m[r] = [x - f * z for x, z in zip(m[r], m[k])]
    out = [0.0] * n
    for k in range(n - 1, -1, -1):
        out[k] = (y[k] - sum(m[k][c] * out[c] for c in range(k + 1, n))) / m[k][k]
    return out


def _robust_fit(rows: list[tuple[float, ...]], ys: list[float]) -> list[float] | None:
    """Coefficients de y = somme des c x, sans se laisser tirer par les moments où la voiture glisse (poids de Tukey)."""
    n = len(rows[0])
    scale = [math.sqrt(statistics.fmean(r[k] * r[k] for r in rows)) for k in range(n)]
    if min(scale) <= 0:
        return None
    rows = [tuple(x / z for x, z in zip(r, scale)) for r in rows]
    weights, found = [1.0] * len(rows), [0.0] * n
    for _ in range(25):
        m, y = [[0.0] * n for _ in range(n)], [0.0] * n
        for w, r, target in zip(weights, rows, ys):
            if w:
                for i in range(n):
                    wx = w * r[i]
                    y[i] += wx * target
                    for j in range(i, n):
                        m[i][j] += wx * r[j]
        for i in range(n):
            m[i][i] += 1e-9 * len(rows)     # deux voies qui bougent toujours ensemble : pas de division par zéro
            for j in range(i):
                m[i][j] = m[j][i]
        before, found = found, _solve(m, y)
        errors = [abs(target - sum(c * x for c, x in zip(found, r))) for r, target in zip(rows, ys)]
        width = 4.5 * statistics.median(errors) or 1e-9
        weights = [(1 - (e / width) ** 2) ** 2 if e < width else 0.0 for e in errors]
        if max(abs(a - b) for a, b in zip(found, before)) <= 1e-3 * max(abs(a) for a in found):
            break
    return [c / z for c, z in zip(found, scale)]


def _held(s, idx: list[int]) -> list[int]:
    """Les moments où la voiture est tenue : rien à moins d'une seconde d'une grande glisse (plus de 14° de travers)."""
    lost, out, k = [s.t[i] for i in idx if abs(s.vy[i]) > 0.25 * s.vx[i]], [], 0
    for i in idx:
        while k < len(lost) and lost[k] < s.t[i] - 1.0:
            k += 1
        if k == len(lost) or lost[k] > s.t[i] + 1.0:
            out.append(i)
    return out


def _calm(s, held: list[int]) -> list[int]:
    """Les moments sans frein ni forte accélération, loin de la limite. Une voiture qu'on malmène sans cesse en a peu :
    on accepte alors un peu plus de force, sans jamais prendre ceux où le pneu glisse déjà."""
    for lat, lon in ((0.70, 0.25), (0.75, 0.40), (0.80, 0.60)):
        calm = [i for i in held if s.brake[i] < 0.02 and abs(s.lat[i]) < lat * s.max_lat and abs(s.lon[i]) < lon * s.max_lat]
        if len(calm) >= MIN_SAMPLES:
            break
    return calm[::max(1, len(calm) // CALM_SAMPLES)] if len(calm) >= MIN_SAMPLES // 3 else []


def geometry(s, calm: list[int], aero: float) -> tuple[float, float] | None:
    """(distance du centre à l'essieu arrière en m, degrés de volant pour 1° de roue) ; None si illisible.
    La mise en rotation et l'accélération comptent à part : sans elles, une voiture qui entre en virage ou une traction
    qui en sort fausserait la démultiplication."""
    rows = []
    for i in calm:
        lat = s.lat[i] / max(0.3, s.load[i] + aero * s.vx[i] ** 2)
        rows.append((s.curve[i], lat, s.yaw_accel[i], lat * s.lon[i]))
    rear = _robust_fit(rows, [s.vy[i] / s.vx[i] for i in calm])
    wheel = _robust_fit(rows, [s.steer[i] for i in calm])
    if not rear or not wheel:
        return None
    return rear[0], wheel[0] / math.degrees(WHEELBASE_M)


# ---------------------------------------------------------------- 3. dérives

def slips(s, rear_m: float, ratio: float) -> tuple[list[float], list[float]]:
    """Dérive de l'essieu avant et de l'essieu arrière (degrés, positive vers l'extérieur du virage)."""
    front, rear = [0.0] * s.n, [0.0] * s.n
    for i in range(s.n):
        if s.vx[i] > 3:
            side = 1.0 if s.lat[i] >= 0 else -1.0
            yaw = math.radians(s.yaw[i])
            rear[i] = -side * math.degrees(math.atan2(s.vy[i] - rear_m * yaw, s.vx[i]))
            front[i] = rear[i] + side * (s.steer[i] / ratio - math.degrees(WHEELBASE_M * s.curve[i]))
    return front, rear


# ---------------------------------------------------------------- 4. courbe du pneu

def saturation(x: float) -> float:
    """Part de la force maximale pour une dérive de x fois la dérive complète (pneu brosse de Fiala)."""
    return 1 - (1 - min(1.0, max(0.0, x))) ** 3


def _fit(points: list[tuple[float, float, float]]) -> tuple[float, float, float]:
    """(écart, dérive complète, adhérence) du pneu qui passe au mieux par les points (dérive, force, poids)."""
    best = (math.inf, 0.0, 0.0)
    full = 1.5
    while full <= 25:
        shape = [saturation(a / full) for a, _, _ in points]
        # adhérence : médiane pondérée des rapports, puis l'écart moyen
        ratios = sorted((f / c, w * c) for (_, f, w), c in zip(points, shape) if c > 0.05)
        half, seen, grip = sum(w for _, w in ratios) / 2, 0.0, 0.0
        for ratio, w in ratios:
            seen += w
            if seen >= half:
                grip = ratio
                break
        error = sum(w * abs(f - grip * c) for (_, f, w), c in zip(points, shape)) / sum(w for _, _, w in points)
        best = min(best, (error, full, grip))
        full *= 1.03
    return best


def tyre(slip: list[float], force: list[float]) -> tuple[float, float, float] | None:
    """Courbe d'un essieu : (écart, dérive complète en degrés, adhérence en g), d'après les médianes par tranche."""
    pairs = sorted((a, f) for a, f in zip(slip, force) if a > 0)
    if len(pairs) < MIN_SAMPLES // 3:
        return None
    step = max(0.1, pairs[int(0.95 * len(pairs))][0] / 16)
    cells: dict[int, list[float]] = {}
    for a, f in pairs:
        cells.setdefault(int(a / step), []).append(f)
    points = [((k + 0.5) * step, statistics.median(fs), math.sqrt(len(fs))) for k, fs in sorted(cells.items()) if len(fs) >= 10]
    found = _fit(points) if len(points) >= 6 else None
    return found if found and found[1] <= FULL_REACH * points[-1][0] else None     # sans plafond en vue, elle serait inventée


def _axle_forces(s, idx, rear_m: float, aero: float) -> dict[str, list[float]]:
    """Force latérale de chaque essieu, en part de la charge du moment. L'accélération au droit de l'essieu
    (celle du centre, plus ou moins la mise en rotation) est la force qu'il fournit par kilo porté."""
    out: dict[str, list[float]] = {"front": [], "rear": []}
    front_m = WHEELBASE_M - rear_m
    for i in idx:
        side, load = (1.0 if s.lat[i] >= 0 else -1.0), s.load[i] + aero * s.vx[i] ** 2
        out["front"].append(side * (s.lat[i] + front_m * s.yaw_accel[i] / GRAVITY) / load)
        out["rear"].append(side * (s.lat[i] - rear_m * s.yaw_accel[i] / GRAVITY) / load)
    return out


# ---------------------------------------------------------------- 5. mon ordinaire

def _usual(s, slip: list[float], full_deg: float) -> dict | None:
    """Ce que fait l'essieu dans mes virages de tous les jours : médiane et neuvième décile, en part de la dérive complète."""
    xs = [slip[i] / full_deg for i in s.cornering()]
    if len(xs) < MIN_SAMPLES:
        return None
    return {"usual": rounded(statistics.median(xs), 3), "usual_p90": rounded(quantile(xs, 0.90), 3)}


def straighten(s) -> float | None:
    """Retire de `s` le défaut d'alignement de la voiture (travers et volant) ; rend le plus grand travers relevé, en degrés."""
    if not (s.lat and s.yaw and s.steer and s.vx and s.vy and s.max_lat):
        return None
    drift, wheel = offsets(s)
    s.vy = [y - d * x for y, d, x in zip(s.vy, drift, s.vx)]
    s.steer = [x - w for x, w in zip(s.steer, wheel)]
    return max(abs(math.degrees(x)) for x in drift)


def measure(s, front_weight: float | None = None) -> dict | None:
    """Les repères de la voiture sur ces voies, déjà redressées. None si elles ne suffisent pas (moins de 10 s de virage,
    voie absente, volant ou pneu illisible). `front_weight` : part du poids sur l'avant, quand la feuille de réglages la
    donne ; elle place le centre de la voiture, que la télémétrie seule situe mal."""
    if not (s.lat and s.lon and s.yaw and s.steer and s.vx and s.vy and s.max_lat):
        return None
    idx = [i for i in range(s.n) if s.valid[i] and s.steer_known[i] and s.vx[i] > 5 and abs(s.lat[i]) > 0.05 * s.max_lat]
    if len(idx) < MIN_SAMPLES:
        return None
    held = _held(s, idx)
    calm = _calm(s, held)
    if not calm:
        return None
    # le pneu ne travaille qu'en large : ni freinage, ni forte accélération, ni voiture délestée
    pure = [i for i in held if abs(s.lon[i]) < 0.25 * s.max_lat and s.load[i] > 0.6][::2]
    speeds = [s.vx[i] ** 2 for i in pure if abs(s.lat[i]) > 0.5 * s.max_lat]
    varied = len(speeds) >= MIN_SAMPLES // 6 and quantile(speeds, 0.9) >= AERO_SPEEDS * quantile(speeds, 0.1)
    best = plain = None
    for aero in AERO_STEPS if varied else AERO_STEPS[:1]:
        shape = geometry(s, calm, aero)
        if not shape or not RATIO[0] <= shape[1] <= RATIO[1]:
            continue
        if best and not front_weight and shape[0] > REAR_SHARE[1] * WHEELBASE_M:
            break                       # tant d'appui supposé mettrait le centre de la voiture hors d'elle
        share = front_weight or min(REAR_SHARE[1], max(REAR_SHARE[0], shape[0] / WHEELBASE_M))
        shape = share * WHEELBASE_M, shape[1]
        front, rear = slips(s, *shape)
        forces = _axle_forces(s, pure, shape[0], aero)
        fits = [tyre([side[i] for i in pure], forces[name]) for name, side in (("front", front), ("rear", rear))]
        if None in fits:
            continue
        # l'écart se compare en part de l'adhérence : elle baisse mécaniquement quand on suppose plus d'appui
        error = sum(e / g for e, _, g in fits)
        if best is None:
            best = plain = (error, aero, fits, shape)
        elif error < min(best[0], AERO_GAIN * plain[0]):
            best = (error, aero, fits, shape)
    if best is None:
        return None
    _, aero, fits, shape = best
    out = {"rear_axle_m": rounded(shape[0], 2), "steering_ratio": rounded(shape[1], 1), "aero_per_ms2": aero, "samples": len(idx)}
    for name, slip, (_, full, grip) in zip(AXLES, slips(s, *shape), fits):
        usual = _usual(s, slip, full)
        if not usual:
            return None
        out[name] = {"full_deg": rounded(full, 2), "grip_g": rounded(grip, 2), **usual}
    return out
