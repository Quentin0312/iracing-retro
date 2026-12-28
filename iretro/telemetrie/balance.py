"""L'équilibre de la voiture : blocages, sous-virage, survirage, glisse des quatre roues, rotation, tête-à-queue.

Rien ici n'est un chiffre propre à une voiture. La dérive d'un essieu se compte en **part de sa dérive complète**, celle où le
pneu ne tient plus davantage, mesurée sur la voiture elle-même (car.py) : 0 roue libre, 1 pneu qui ne donne plus rien.
Un geste se reconnaît à ce qui dépasse mon ordinaire sur la course, l'ordinaire et sa variation normale étant mesurés aussi.
Au-delà de 1, l'essieu glisse quoi que je fasse d'habitude : un défaut constant ne devient pas normal.
"""
from __future__ import annotations

import bisect
import math
import statistics

from ..values import rounded
from .car import WHEELBASE_M, slips
from .signals import Signals


def moment(kind: str, i: int, j: int, measures: dict) -> dict:
    return {"kind": kind, "i": i, "j": j, "measures": measures}


def _locks(s: Signals, drift: list[float]) -> list[dict]:
    """Roues qui ralentissent bien plus que la voiture, au frein."""
    c, out = s.cfg, []
    wheels = {name: col for name, col in s.wheels.items() if col}
    braking = [s.valid[i] and s.brake[i] >= c.brake_on and drift[i] <= c.lock_max_drift_deg for i in range(s.n)]
    # la roue tourne toujours un peu moins vite que la voiture au frein (davantage avec l'ABS) : ce retard-là est normal
    normal = {}
    for name, col in wheels.items():
        late = [1 - col[i] / s.speed[i] for i in range(s.n) if braking[i] and s.brake[i] >= 0.5]
        normal[name] = min(0.10, max(0.0, statistics.median(late))) if len(late) >= 30 else 0.0

    def slip(name, i):
        return 1 - wheels[name][i] / s.speed[i] - normal[name]

    for a, b in s.spans(lambda i: braking[i] and any(slip(w, i) >= c.lock_slip for w in wheels), c.lock_min_s, 0.05):
        worst = {name: max(slip(name, i) for i in range(a, b + 1)) for name in wheels}
        # bloquée ou non : sa vraie vitesse, sans en retirer le retard normal
        full = max(worst[name] + normal[name] for name in wheels) >= c.lock_full
        out.append(moment("wheel_lock" if full else "partial_wheel_lock", a, b, {
            "wheels": [name for name in wheels if worst[name] >= c.lock_slip],
            "max_slip_pct": rounded(-100 * max(worst.values()), 1)}))
    return out


def balance(s: Signals, brakes: list[dict]) -> list[dict]:
    c = s.cfg
    # angle entre la voiture et sa trajectoire ; à l'arrêt ou presque, il ne veut rien dire
    drift = [0.0] * s.n
    if s.vx and s.vy:
        drift = [abs(math.degrees(math.atan2(y, x))) if math.hypot(x, y) > c.drift_min_ms else 0.0
                 for x, y in zip(s.vx, s.vy)]
    out = _locks(s, drift)
    if not (s.car and s.lat and s.curve and s.vy and s.max_lat):
        return out
    turning = [False] * s.n
    for i in s.cornering():
        turning[i] = True
    sign = [math.copysign(1.0, x) for x in s.lat]           # positif : virage à gauche, comme volant et rotation
    ratio = s.car["steering_ratio"]
    front_deg, rear_deg = slips(s, s.car["rear_axle_m"], ratio)
    front = [x / s.car["front"]["full_deg"] for x in front_deg]
    rear = [x / s.car["rear"]["full_deg"] for x in rear_deg]
    usual_f, usual_r = s.car["front"]["usual"], s.car["rear"]["usual"]
    usual_f_deg, usual_r_deg = usual_f * s.car["front"]["full_deg"], usual_r * s.car["rear"]["full_deg"]
    # à partir d'où un essieu glisse : au-delà de mon ordinaire, mais toujours quand il ne tient plus du tout
    level_f = min(1.0, max(c.slide_floor, usual_f + c.front_spread * (s.car["front"]["usual_p90"] - usual_f)))
    level_r = min(1.0, max(c.slide_floor, usual_r + c.rear_spread * (s.car["rear"]["usual_p90"] - usual_r)))

    def over(share, usual, level):
        """0 : mon ordinaire, 1 : l'essieu glisse. Un ordinaire déjà au-delà de la limite reste une glisse."""
        return (share - usual) / max(0.1, level - usual) if usual < level else 1 + share - level

    over_f = [over(front[i], usual_f, level_f) if turning[i] else -math.inf for i in range(s.n)]
    over_r = [over(rear[i], usual_r, level_r) if turning[i] else -math.inf for i in range(s.n)]

    def road(i):
        """Angle des roues avant (degrés), positif vers l'intérieur du virage."""
        return sign[i] * s.steer[i] / ratio

    def rear_needs(i):
        """Dérive que l'arrière doit prendre pour tenir la force du moment (courbe de son pneu, car.py)."""
        load = max(0.3, s.load[i] + s.car["rear"]["aero_per_ms2"] * s.vx[i] ** 2)
        return s.car["rear"]["full_deg"] * (1 - (1 - min(1.0, abs(s.lat[i]) / (s.car["rear"]["grip_g"] * load))) ** (1 / 3))

    def needed(i):
        """Angle des roues qu'il me faut d'habitude pour cette courbe."""
        return math.degrees(WHEELBASE_M * abs(s.curve[i])) + (usual_f_deg - usual_r_deg) * min(1.0, abs(s.lat[i]) / (0.7 * s.max_lat))

    def counter(i):
        return turning[i] and road(i) <= -c.counter_steer * s.car["front"]["full_deg"] and over_r[i] >= c.counter_rear

    def spins(a, b):
        return max(drift[a:bisect.bisect_right(s.t, s.t[b] + c.spin_after_s)]) >= c.spin_deg

    def rear_measures(a, b):
        return {"max_rear_slip_deg": rounded(max(rear_deg[a:b + 1]), 1), "usual_rear_slip_deg": rounded(usual_r_deg, 1)}

    def ploughs(i):
        """L'avant glisse, bien plus que l'arrière qui tient encore."""
        return over_f[i] >= 1 and rear[i] < 1 and front[i] - rear[i] >= c.nose_gap

    # les quatre roues : l'avant et l'arrière dépassent ensemble mon ordinaire
    both = [-math.inf if ploughs(i) else min(over_f[i], over_r[i]) for i in range(s.n)]
    drifting = [False] * s.n
    for a, b in s.spans(lambda i: both[i] >= c.drift_level, c.drift_min_s, c.balance_gap_s):
        settled = bisect.bisect_right(s.t, s.t[b] + c.settle_s)
        if max(both[a:b + 1]) < c.drift_peak or any(counter(i) for i in range(a, settled)) or spins(a, b):
            continue            # rattrapé au contre-braquage ou parti en tête-à-queue : c'est un survirage
        drifting[a:b + 1] = [True] * (b + 1 - a)
        out.append(moment("four_wheel_drift", a, b, {
            **rear_measures(a, b),
            "mean_throttle_pct": rounded(100 * statistics.fmean(s.throttle[a:b + 1]), 1) if s.pedals else None}))

    # la voiture pivote pendant que le frein se relâche, avec bien moins de volant que d'habitude pour cette courbe
    rotating = [False] * s.n

    def rotates(i):
        return (turning[i] and s.curve[i] * sign[i] > 0 and not drifting[i] and not rotating[i] and not counter(i)
                and road(i) <= c.rotation_max_steering * needed(i))

    for x in brakes:
        if x["kind"] != "trail_braking":
            continue
        end = bisect.bisect_right(s.t, s.t[x["j"]] + c.rotation_after_s) - 1
        for a, b in s.spans(rotates, c.rotation_min_s, 0.0, x["i"], end):
            settled = bisect.bisect_right(s.t, s.t[b] + c.settle_s)
            more = max(over_r[a:settled])
            helped = max(rear_deg[i] - rear_needs(i) for i in range(a, b + 1))      # l'arrière glisse plus qu'il ne doit
            missing = max(needed(i) - road(i) for i in range(a, b + 1))
            if (missing < c.rotation_min * s.car["front"]["full_deg"] or helped < 0 or more > c.rotation_rear
                    or any(counter(i) for i in range(a, settled)) or spins(a, b)):
                continue
            rotating[a:b + 1] = [True] * (b + 1 - a)
            out.append(moment("brake_release_rotation", a, b, {
                "max_missing_steering_deg": rounded(missing * ratio, 1),
                "max_yaw_rate_deg_s": rounded(max(abs(v) for v in s.yaw[a:b + 1]), 1), **rear_measures(a, b)}))

    def oversteer(i):
        return turning[i] and not drifting[i] and not rotating[i] and (
            counter(i) or over_r[i] >= 1 and not ploughs(i))

    for a, b in s.spans(oversteer, c.balance_min_s, c.balance_gap_s):
        out.append(moment("spin" if spins(a, b) else "oversteer", a, b, {
            **rear_measures(a, b), "counter_steer": any(counter(i) for i in range(a, b + 1))}))

    # l'avant dépasse mon ordinaire bien plus que l'arrière : je braque et la voiture ne tourne pas davantage
    def understeer(i):
        return (turning[i] and not drifting[i] and not rotating[i] and not oversteer(i) and over_f[i] >= 1
                and front[i] - rear[i] >= c.understeer_gap)

    for a, b in s.spans(understeer, c.balance_min_s, c.balance_gap_s):
        out.append(moment("understeer", a, b, {
            "max_extra_steering_deg": rounded(max(road(i) - needed(i) for i in range(a, b + 1)) * ratio, 1)}))
    return out
