"""Mes techniques de pilotage, détectées dans la télémétrie : le moteur de détection.

Lit ensemble frein, accélérateur, volant et mouvements de la voiture (voies de telemetrie.json.gz)
et rend des **moments datés** : du frein (freinage en ligne, trail braking...), de l'accélérateur
(reprise franche ou hésitante, lever de pied, roue libre) et de l'équilibre (sous-virage, survirage,
tête-à-queue, blocage de roue). Il nomme ce que je fais ; il ne juge pas si c'est bien, et n'affiche rien : les
pages et la vidéo lisent `techniques` de pilotage.json (docs/format-telemetrie.md).

Théorie et sources : https://claude.ai/artifact/Ld2sLuw6yZ2JzzH4ovvzKi

Deux principes :
- **Le virage réel, pas le tronçon.** Un tronçon de l'analyse contient parfois plusieurs virages (un
  gauche rapide puis une épingle). Le début du virage se lit dans la force latérale.
- **La voiture sert de référence à elle-même.** L'adhérence maximale, la glisse habituelle de
  l'arrière et le volant habituel pour une courbe donnée sont mesurés sur la course : pas de réglage
  par voiture. « Sous-virage » veut donc dire « plus que d'habitude sur cette course ».

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import bisect
import math
import statistics
from dataclasses import dataclass

from ..values import rounded

# types de moments, par famille (`track`) : une famille = une ligne à l'écran
BRAKE, THROTTLE, BALANCE = "brake", "throttle", "balance"

# chaque type : sa famille et son nom affiché, seule source des noms
KINDS = {
    "straight_braking": (BRAKE, "Freinage en ligne"),
    "trail_braking": (BRAKE, "Trail braking"),
    "corner_braking": (BRAKE, "Freinage en virage"),
    "light_braking": (BRAKE, "Petit freinage"),
    "clean_throttle": (THROTTLE, "Reprise franche"),
    "hesitant_throttle": (THROTTLE, "Reprise hésitante"),
    "lift": (THROTTLE, "Lever de pied"),
    "coasting": (THROTTLE, "Roue libre"),
    "understeer": (BALANCE, "Sous-virage"),
    "oversteer": (BALANCE, "Survirage"),
    "four_wheel_drift": (BALANCE, "Glisse des quatre roues"),
    "brake_release_rotation": (BALANCE, "Rotation au lâcher de frein"),
    "spin": (BALANCE, "Tête-à-queue"),
    "wheel_lock": (BALANCE, "Blocage de roue"),
    "partial_wheel_lock": (BALANCE, "Début de blocage"),
}


@dataclass(frozen=True)
class Settings:
    """Seuils, réglés sur mes courses 9 et 10 d'Oulton Park (Ray FF1600, 21/12/2026)."""
    smooth_s: float = 0.15              # lissage des forces (vibreurs, bosses)
    min_speed_kmh: float = 40.0         # en dessous (grille, tête-à-queue) : rien n'est nommé
    # frein
    brake_on: float = 0.05
    brake_gap_s: float = 0.10           # frein relâché moins longtemps : même freinage
    brake_min_s: float = 0.15
    brake_min_peak: float = 0.10
    light_peak: float = 0.35            # petit freinage : pression max sous 35 %...
    light_max_s: float = 1.0            # ... et bref
    turn_min_share: float = 0.40        # un virage : force latérale d'au moins 40 % de mon maximum
    turn_in_share: float = 0.25         # il commence à 25 % de sa propre force maximale
    turn_after_s: float = 1.5           # le virage qui suit un freinage : jusqu'à 1,5 s après
    trail_min_s: float = 0.25           # frein gardé en tournant au moins ce temps
    trail_release: float = 0.80         # et en baisse : pression moyenne sous 80 % de celle à l'entrée
    limit_share: float = 0.90           # freinage à la limite : 90 % de ma décélération maximale
    reapply: float = 0.08               # frein remis : pression qui remonte de 8 points
    # accélérateur
    full: float = 0.95
    off: float = 0.10
    lift_below: float = 0.85            # lever de pied : l'accélérateur passe sous 85 %
    lift_min_s: float = 0.15
    lift_brake_s: float = 0.40          # suivi du frein avant 0,4 s : c'est le début d'un freinage
    full_before_s: float = 0.30
    coast_min_s: float = 0.25
    throttle_drop: float = 0.15         # hésitation : l'accélérateur redescend de 15 points
    # équilibre
    balance_min_s: float = 0.20
    balance_gap_s: float = 0.12
    counter_steer_deg: float = 5.0      # volant à l'opposé du virage
    rear_slip_extra_deg: float = 2.5    # glisse de l'arrière au-dessus de mon habitude
    understeer_ratio: float = 1.5       # volant 50 % au-dessus de mon habitude pour la même courbe
    understeer_min_deg: float = 15.0
    settle_s: float = 0.50              # glisse ou rotation rattrapée au volant dans les 0,5 s : c'est un survirage
    drift_extra_deg: float = 1.0        # quatre roues : l'avant et l'arrière glissent 1° de plus que d'habitude...
    drift_peak_deg: float = 2.5         # ... et 2,5° au plus fort
    drift_min_s: float = 1.0            # plus bref, c'est un survirage ou un sous-virage de passage
    rotation_max_steering: float = 0.60  # rotation : au plus 60 % du volant habituel pour cette courbe...
    rotation_min_deg: float = 15.0      # ... et au moins 15° de moins au plus fort
    rotation_min_s: float = 0.40
    rotation_after_s: float = 0.30      # jusqu'à 0,3 s après la fin du frein
    rotation_rear_deg: tuple[float, float] = (1.0, 4.5)     # l'arrière aide à tourner, sans partir
    steering_ratio: float = 11.0        # degrés de volant pour 1° de roue (ordre de grandeur, effet faible)
    lock_slip: float = 0.18             # début de blocage : roue 18 % plus lente que la voiture
    lock_full: float = 0.50             # blocage : 50 % plus lente
    lock_min_s: float = 0.10
    lock_max_drift_deg: float = 15.0    # voiture en travers : une roue ralentie n'est pas un blocage
    spin_deg: float = 45.0              # voiture à plus de 45° de sa trajectoire : tête-à-queue
    drift_min_ms: float = 5.0
    spin_after_s: float = 1.5           # atteint au plus tard 1,5 s après la fin du survirage
    cg_to_rear_m: float = 1.1           # du centre de la voiture à l'essieu arrière (effet faible)


def _smooth(xs: list[float], half: int) -> list[float]:
    """Moyenne glissante sur 2 × half + 1 valeurs."""
    if half < 1:
        return list(xs)
    total = [0.0]
    for x in xs:
        total.append(total[-1] + x)
    n = len(xs)
    out = []
    for i in range(n):
        a, b = max(0, i - half), min(n, i + half + 1)
        out.append((total[b] - total[a]) / (b - a))
    return out


def _quantile(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return s[min(len(s) - 1, int(q * len(s)))]


class Signals:
    """Les voies en listes sans trou, les forces lissées, et mes références sur la course."""

    def __init__(self, channels: dict, cfg: Settings):
        self.cfg, self.t = cfg, channels["t"]
        self.n = len(self.t)

        def column(name):
            col = channels.get(name)
            return None if col is None else [0.0 if x is None else float(x) for x in col]

        self.speed = column("speed_kmh") or [0.0] * self.n
        self.brake = column("brake") or [0.0] * self.n
        self.throttle = column("throttle") or [0.0] * self.n
        self.steer = column("steering_deg")
        self.steer_known = [x is not None for x in channels.get("steering_deg") or [None] * self.n]
        surface = channels.get("track_surface")
        pit = channels.get("on_pit_road")
        self.valid = [v >= cfg.min_speed_kmh and (surface is None or surface[i] == 3) and not (pit and pit[i])
                      for i, v in enumerate(self.speed)]
        steps = [b - a for a, b in zip(self.t, self.t[1:]) if b > a]
        self.step = statistics.median(steps) if steps else 1 / 60
        half = max(0, round(cfg.smooth_s / self.step / 2))

        def smoothed(name):
            col = column(name)
            return None if col is None else _smooth(col, half)

        self.lat, self.lon, self.yaw = smoothed("lat_accel_g"), smoothed("long_accel_g"), smoothed("yaw_rate_deg_s")
        self.vx, self.vy = smoothed("velocity_x_ms"), smoothed("velocity_y_ms")
        self.wheels = {w: column(f"{w}_speed_kmh") for w in ("lf", "rf", "lr", "rr")}
        moving = [i for i in range(self.n) if self.valid[i]]
        self.max_lat = _quantile([abs(self.lat[i]) for i in moving], 0.98) if self.lat and moving else None
        braking = [-self.lon[i] for i in moving if self.brake[i] >= 0.5] if self.lon else []
        self.max_decel = _quantile(braking, 0.95) if len(braking) >= 30 else None

    def spans(self, test, min_s: float, gap_s: float = 0.0, a: int = 0, b: int | None = None) -> list[tuple[int, int]]:
        """Suites d'échantillons [i, j] où test(i) est vrai, trous de moins de gap_s comblés, d'au moins min_s."""
        out: list[list[int]] = []
        for i in range(a, self.n if b is None else b):
            if not test(i):
                continue
            if out and (i == out[-1][1] + 1 or self.t[i] - self.t[out[-1][1]] <= gap_s + self.step):
                out[-1][1] = i
            else:
                out.append([i, i])
        return [(i, j) for i, j in out if self.t[j] - self.t[i] >= min_s]


# ---------------------------------------------------------------- frein

def _moment(kind: str, i: int, j: int, measures: dict) -> dict:
    return {"kind": kind, "i": i, "j": j, "measures": measures}


def _released(s: Signals, a: int, b: int) -> bool:
    """Le frein se relâche progressivement en tournant, de a (après le pic) à b : assez longtemps, et en
    baissant nettement.
    Gardé à fond puis lâché d'un coup, c'est un freinage en virage, pas du trail braking."""
    part = s.brake[a:b + 1]
    return s.t[b] - s.t[a] >= s.cfg.trail_min_s and sum(part) / len(part) <= s.cfg.trail_release * s.brake[a]


def _turn_around(s: Signals, k: int) -> tuple[int, int, int]:
    """(début, instant le plus chargé, fin) du virage en cours en k : même côté, sans se décharger."""
    sign, share = math.copysign(1.0, s.lat[k]), s.cfg.turn_in_share

    def bounds(level):
        i = j = k
        while i > 0 and s.lat[i - 1] * sign >= level:
            i -= 1
        while j + 1 < s.n and s.lat[j + 1] * sign >= level:
            j += 1
        return i, j

    i, j = bounds(share * abs(s.lat[k]))
    peak = max(range(i, j + 1), key=lambda x: s.lat[x] * sign)
    i, j = bounds(share * abs(s.lat[peak]))
    return i, peak, j


def _turn_of(s: Signals, a: int, b: int) -> tuple[int, int, int] | None:
    """Le virage pris pendant le freinage [a, b], None s'il est fait en ligne. Par ordre : celui où le
    frein se relâche, celui pris plus tôt pendant le freinage, celui qui suit et où le frein se prolonge."""
    c = s.cfg
    if not s.lat or not s.max_lat:
        return None
    after = max(b + 1, bisect.bisect_right(s.t, s.t[b] + c.turn_after_s))
    for k in (b, max(range(a, b + 1), key=lambda i: abs(s.lat[i])), max(range(b, after), key=lambda i: abs(s.lat[i]))):
        if abs(s.lat[k]) < c.turn_min_share * s.max_lat:
            continue
        start, peak, end = _turn_around(s, k)
        together = s.t[min(end, b)] - s.t[max(start, a)]
        if together >= c.trail_min_s or (start <= a and end >= b):
            return start, peak, end
    return None


def _brake(s: Signals) -> list[dict]:
    c, out = s.cfg, []
    for a, b in s.spans(lambda i: s.valid[i] and s.brake[i] >= c.brake_on, c.brake_min_s, c.brake_gap_s):
        peak = max(range(a, b + 1), key=lambda i: s.brake[i])
        if s.brake[peak] < c.brake_min_peak:
            continue
        # le pic : la première fois qu'on atteint (à 3 points près) la pression maximale
        peak = next(i for i in range(a, b + 1) if s.brake[i] >= s.brake[peak] - 0.03)
        # frein remis : il baisse, puis remonte (chaque fois de `reapply`)
        reapplied, falling, ref = 0, False, s.brake[peak]
        for x in s.brake[peak:b + 1]:
            if falling:
                ref = min(ref, x)
                if x >= ref + c.reapply:
                    reapplied, falling, ref = reapplied + 1, False, x
            else:
                ref = max(ref, x)
                if x <= ref - c.reapply:
                    falling, ref = True, x
        decel = _quantile([-s.lon[i] for i in range(a, b + 1)], 0.8) if s.lon else None
        common = {"peak_pct": rounded(100 * s.brake[peak], 1), "time_to_peak_s": rounded(s.t[peak] - s.t[a]),
                  "reapplied": reapplied, "decel_g": rounded(decel, 2),
                  "at_limit": None if decel is None or not s.max_decel else decel >= c.limit_share * s.max_decel}
        turn = _turn_of(s, a, b)
        if turn is None:
            light = s.brake[peak] < c.light_peak and s.t[b] - s.t[a] <= c.light_max_s
            out.append(_moment("light_braking" if light else "straight_braking", a, b, common))
            continue
        turn_in = max(turn[0], a)
        common["brake_at_turn_in_pct"] = rounded(100 * s.brake[turn_in], 1)
        # où finit le frein par rapport au moment le plus chargé du virage (négatif : avant)
        common["release_vs_max_load_s"] = rounded(s.t[b] - s.t[turn[1]])
        if s.t[turn_in] - s.t[a] >= c.brake_min_s:
            out.append(_moment("straight_braking", a, turn_in, common))
        else:
            turn_in = a         # déjà en virage au moment de freiner : tout le freinage se fait en tournant
        released = _released(s, max(turn_in, peak), b)
        out.append(_moment("trail_braking" if released else "corner_braking", turn_in, b, common))
    return out


# ---------------------------------------------------------------- accélérateur

def _pick_ups(s: Signals, a: int) -> list[dict]:
    """Les reprises d'accélérateur qui suivent un freinage fini en a, jusqu'à la pleine charge. Un
    accélérateur relâché pour de bon (roue libre) termine la reprise ; la suivante recommence après."""
    c, out, i = s.cfg, [], a + 1
    pause, hold = round(c.coast_min_s / s.step), round(c.full_before_s / s.step)
    if i < s.n and s.throttle[i] >= c.full:
        return out              # frein effleuré sans lâcher l'accélérateur : rien à reprendre
    while True:
        while i < s.n and s.valid[i] and s.brake[i] < c.brake_min_peak and s.throttle[i] < c.off:
            i += 1
        if i >= s.n or not s.valid[i] or s.brake[i] >= c.brake_min_peak:
            return out
        start, high, low, drops, off, full, first = i, s.throttle[i], None, 0, 0, 0, None
        while i < s.n and s.valid[i] and s.brake[i] < c.brake_min_peak and off < pause and full < hold:
            x = s.throttle[i]
            if low is None:                             # l'accélérateur monte
                high = max(high, x)
                if x <= high - c.throttle_drop:
                    drops, low = drops + 1, x
                    first = s.t[i] if first is None else first
            else:                                       # il est redescendu : attendre qu'il remonte
                low = min(low, x)
                if x >= low + c.throttle_drop:
                    high, low = x, None
            off = off + 1 if x < c.off else 0
            full = full + 1 if x >= c.full else 0       # tenue un moment, pas seulement touchée
            i += 1
        reached = full > 0
        end = max(start, i - (full if reached else 1 + off))
        if drops or reached:
            out.append(_moment("hesitant_throttle" if drops else "clean_throttle", start, end,
                               {"drops": drops, "first_drop_s": rounded(first), "full": reached}))
        if reached or off < pause:
            return out


def _throttle(s: Signals, brakes: list[dict]) -> list[dict]:
    c, out = s.cfg, []
    # une seule reprise par freinage : le freinage en ligne et le trail braking qui le suit n'en font qu'un
    ends = [x["j"] for k, x in enumerate(brakes) if k + 1 == len(brakes) or brakes[k + 1]["i"] > x["j"]]
    for j in ends:
        out += _pick_ups(s, j)
    taken = [(p["i"], p["j"]) for p in out]
    # lever de pied : depuis la pleine charge, sans frein
    i = 1
    while i < s.n:
        if not (s.valid[i] and s.throttle[i - 1] >= c.full > s.throttle[i]):
            i += 1
            continue
        j = i
        while j + 1 < s.n and s.throttle[j + 1] < c.full and s.brake[j + 1] < c.brake_on and s.valid[j + 1]:
            j += 1
        braked = j + 1 < s.n and s.brake[j + 1] >= c.brake_on
        low = min(s.throttle[i:j + 1])
        full_before = all(x >= c.full for x in s.throttle[max(0, i - round(c.full_before_s / s.step)):i])
        long = s.t[j] - s.t[i] >= (c.lift_brake_s if braked else c.lift_min_s)
        if low < c.lift_below and long and full_before and not any(a <= i <= b for a, b in taken):
            out.append(_moment("lift", i, j, {"min_throttle_pct": rounded(100 * low, 1)}))
            taken.append((i, j))
        i = j + 1
    # roue libre : ni frein ni accélérateur, hors d'un lever de pied déjà nommé
    lifts = [(x["i"], x["j"]) for x in out if x["kind"] == "lift"]
    for a, b in s.spans(lambda k: s.valid[k] and s.throttle[k] < c.off and s.brake[k] < c.brake_on, c.coast_min_s):
        if not any(x <= a <= y for x, y in lifts):
            out.append(_moment("coasting", a, b, {}))
    return out


# ---------------------------------------------------------------- équilibre

def _usual_steering(curve: list[float], steer: list[float]) -> list[tuple[float, float]]:
    """Mon volant habituel (médian) pour chaque courbure : points (courbure, volant), courbure croissante."""
    pairs = sorted(zip(curve, steer))
    size = max(60, len(pairs) // 12)
    out = []
    for k in range(0, len(pairs) - size + 1, size):
        part = pairs[k:k + size]
        out.append((statistics.median(p[0] for p in part), statistics.median(p[1] for p in part)))
    # plus la courbe est serrée, plus il faut de volant : un creux de mesure ne fait pas baisser l'habitude
    for k in range(1, len(out)):
        out[k] = (out[k][0], max(out[k][1], out[k - 1][1]))
    return out


def _interpolate(points: list[tuple[float, float]], x: float) -> float:
    if x <= points[0][0]:
        return points[0][1]
    for (xa, ya), (xb, yb) in zip(points, points[1:]):
        if x <= xb:
            return ya + (yb - ya) * (x - xa) / (xb - xa) if xb > xa else yb
    return points[-1][1] * x / points[-1][0]


def _balance(s: Signals, brakes: list[dict]) -> list[dict]:
    c, out = s.cfg, []
    # angle entre la voiture et sa trajectoire
    drift = [0.0] * s.n
    if s.vx and s.vy:                   # à l'arrêt ou presque, l'angle ne veut rien dire
        drift = [abs(math.degrees(math.atan2(y, x))) if math.hypot(x, y) > c.drift_min_ms else 0.0
                 for x, y in zip(s.vx, s.vy)]
    wheels = {name: col for name, col in s.wheels.items() if col}

    def locked(col, i):
        return col[i] <= (1 - c.lock_slip) * s.speed[i]

    def braking(i):
        return s.valid[i] and s.brake[i] >= c.brake_on and drift[i] <= c.lock_max_drift_deg

    for a, b in s.spans(lambda i: braking(i) and any(locked(w, i) for w in wheels.values()), c.lock_min_s, 0.05):
        slip = {name: min(col[i] / s.speed[i] - 1 for i in range(a, b + 1)) for name, col in wheels.items()}
        full = min(slip.values()) <= -c.lock_full
        out.append(_moment("wheel_lock" if full else "partial_wheel_lock", a, b, {
            "wheels": [name for name in wheels if slip[name] <= -c.lock_slip],
            "max_slip_pct": rounded(100 * min(slip.values()), 1)}))
    if not (s.lat and s.yaw and s.steer and s.vx and s.vy and s.max_lat):
        return out
    floor = c.turn_min_share * s.max_lat
    turning = [s.valid[i] and s.steer_known[i] and abs(s.lat[i]) >= floor and s.vx[i] > c.drift_min_ms for i in range(s.n)]
    idx = [i for i in range(s.n) if turning[i]]
    if len(idx) < 600:          # moins de 10 s de virage : pas de référence
        return out
    sign = [math.copysign(1.0, x) for x in s.lat]      # positif : virage à gauche, comme volant et rotation
    # glisse de l'essieu arrière (degrés, positive vers l'extérieur du virage)
    rear = [0.0] * s.n
    curve = [0.0] * s.n
    for i in idx:
        yaw = math.radians(s.yaw[i])
        rear[i] = -sign[i] * math.degrees(math.atan2(s.vy[i] - c.cg_to_rear_m * yaw, s.vx[i]))
        curve[i] = sign[i] * yaw / s.vx[i]
    usual_rear = statistics.median(rear[i] for i in idx)
    steady = [i for i in idx if curve[i] > 0]
    usual = _usual_steering([curve[i] for i in steady], [sign[i] * s.steer[i] for i in steady])

    def extra(i):
        """Volant en plus de mon habitude pour cette courbe."""
        return sign[i] * s.steer[i] - _interpolate(usual, max(0.0, curve[i])) if usual else 0.0

    def counter(i):
        return turning[i] and sign[i] * s.steer[i] <= -c.counter_steer_deg

    def spins(a, b):
        return max(drift[a:bisect.bisect_right(s.t, s.t[b] + c.spin_after_s)]) >= c.spin_deg

    # les quatre roues : à courbe égale, l'avant glisse de plus autant que l'arrière, plus ce que j'ajoute au volant
    both = [min(rear[i], rear[i] + extra(i) / c.steering_ratio) - usual_rear if turning[i] else -math.inf
            for i in range(s.n)]
    drifting = [False] * s.n
    for a, b in s.spans(lambda i: usual and both[i] >= c.drift_extra_deg, c.drift_min_s, c.balance_gap_s):
        settled = bisect.bisect_right(s.t, s.t[b] + c.settle_s)
        if max(both[a:b + 1]) < c.drift_peak_deg or any(counter(i) for i in range(a, settled)) or spins(a, b):
            continue            # rattrapé au contre-braquage ou parti en tête-à-queue : c'est un survirage
        drifting[a:b + 1] = [True] * (b + 1 - a)
        out.append(_moment("four_wheel_drift", a, b, {
            "max_rear_slip_deg": rounded(max(rear[a:b + 1]), 1), "usual_rear_slip_deg": rounded(usual_rear, 1),
            "mean_throttle_pct": rounded(100 * statistics.fmean(s.throttle[a:b + 1]), 1)}))

    # la voiture pivote pendant que le frein se relâche, avec bien moins de volant que d'habitude pour cette courbe
    rotating = [False] * s.n

    def rotates(i):
        return (usual and turning[i] and curve[i] > 0 and not drifting[i] and not rotating[i] and not counter(i)
                and sign[i] * s.steer[i] <= c.rotation_max_steering * _interpolate(usual, curve[i]))

    for x in brakes:
        if x["kind"] != "trail_braking":
            continue
        end = bisect.bisect_right(s.t, s.t[x["j"]] + c.rotation_after_s) - 1
        for a, b in s.spans(rotates, c.rotation_min_s, 0.0, x["i"], end):
            settled = bisect.bisect_right(s.t, s.t[b] + c.settle_s)
            more = max(rear[a:settled]) - usual_rear
            missing = max(-extra(i) for i in range(a, b + 1))
            if (missing < c.rotation_min_deg or not c.rotation_rear_deg[0] <= more <= c.rotation_rear_deg[1]
                    or any(counter(i) for i in range(a, settled)) or spins(a, b)):
                continue
            rotating[a:b + 1] = [True] * (b + 1 - a)
            out.append(_moment("brake_release_rotation", a, b, {
                "max_missing_steering_deg": rounded(missing, 1), "max_yaw_rate_deg_s": rounded(max(abs(v) for v in s.yaw[a:b + 1]), 1),
                "max_rear_slip_deg": rounded(max(rear[a:b + 1]), 1), "usual_rear_slip_deg": rounded(usual_rear, 1)}))

    def oversteer(i):
        return turning[i] and not drifting[i] and not rotating[i] and (counter(i) or rear[i] >= usual_rear + c.rear_slip_extra_deg)

    for a, b in s.spans(oversteer, c.balance_min_s, c.balance_gap_s):
        out.append(_moment("spin" if spins(a, b) else "oversteer", a, b, {
            "max_rear_slip_deg": rounded(max(rear[a:b + 1]), 1), "usual_rear_slip_deg": rounded(usual_rear, 1),
            "counter_steer": any(counter(i) for i in range(a, b + 1))}))

    def understeer(i):
        if not usual or not turning[i] or drifting[i] or rotating[i] or oversteer(i):
            return False
        ref = _interpolate(usual, max(0.0, curve[i]))
        return extra(i) >= max(c.understeer_min_deg, (c.understeer_ratio - 1) * ref)

    for a, b in s.spans(understeer, c.balance_min_s, c.balance_gap_s):
        out.append(_moment("understeer", a, b,
                           {"max_extra_steering_deg": rounded(max(extra(i) for i in range(a, b + 1)), 1)}))
    return out


# ---------------------------------------------------------------- tout ensemble

def detect(channels: dict, length_m: float, laps: list[dict], corners: list[dict],
           settings: Settings | None = None) -> list[dict]:
    """Mes techniques sur la course, dans l'ordre du temps. `laps` (`n`, `debut_s`, `fin_s`) et `corners`
    (`id`, `debut_pct`, `fin_pct`) : ceux des passages. Hors d'un tour, rien n'est gardé."""
    s = Signals(channels, settings or Settings())
    brakes = _brake(s)
    pct = channels.get("lap_pct") or [None] * s.n
    out = []
    for x in brakes + _throttle(s, brakes) + _balance(s, brakes):
        a, b = x["i"], x["j"]
        lap = next((lp["n"] for lp in laps if lp.get("debut_s") is not None and lp.get("fin_s") is not None
                    and lp["debut_s"] <= s.t[a] < lp["fin_s"]), None)
        p = pct[a]
        if lap is None or p is None:
            continue
        corner = next((v["id"] for v in corners if v["debut_pct"] <= p < v["fin_pct"]), corners[-1]["id"] if corners else None)
        out.append({"kind": x["kind"], "track": KINDS[x["kind"]][0], "lap": lap, "corner": corner,
                    "start_s": rounded(s.t[a]), "end_s": rounded(s.t[b]), "start_m": rounded(p * length_m, 1),
                    "measures": x["measures"]})
    out.sort(key=lambda e: (e["start_s"], e["track"], e["kind"]))
    return out
