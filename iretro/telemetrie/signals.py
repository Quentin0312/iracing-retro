"""Les voies de la télémétrie prêtes à être lues : seuils du moteur (`Settings`), forces lissées, maxima de la course
et repères de la voiture (car.py). Partagé par techniques.py (frein, accélérateur) et balance.py (équilibre).
"""
from __future__ import annotations

import bisect
import copy
import math
import statistics
from dataclasses import dataclass

from . import car
from .car import quantile, smooth

WHOLE_LAP = 0.9     # part du tour à avoir parcourue pour mesurer un état de la piste : en deçà, pas tous les virages
QUIET_SHARE = 0.1   # en ligne droite : force latérale sous 10 % de mon maximum, loin du virage le plus doux, même mouillé


@dataclass(frozen=True)
class Settings:
    """Seuils du moteur, les mêmes pour toutes les voitures. Pédales : réglés sur mes courses 9 et 10 d'Oulton Park (Ray FF1600,
    21/12/2026). Équilibre : choisis le 24/12/2026 sur ces deux courses et des voitures simulées, puis jugés sur d'autres
    (docs/connaissances-appliquees.md). En changer un demande de repasser `python -m tests.examen_techniques`."""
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
    turn_in_share: float = 0.25         # il commence à 25 % de sa propre force maximale, la mienne au plus
    turn_after_s: float = 1.5           # le virage qui suit un freinage : jusqu'à 1,5 s après
    trail_min_s: float = 0.25           # frein gardé en tournant au moins ce temps
    trail_release: float = 0.80         # et en baisse : pression moyenne sous 80 % de la plus forte en tournant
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
    # équilibre : dérives en part de la dérive complète de l'essieu (car.py)
    balance_min_s: float = 0.20
    balance_gap_s: float = 0.12
    slide_floor: float = 0.60           # un essieu glisse : jamais en dessous de 60 % de la dérive complète...
    front_spread: float = 1.0           # ... ni, à l'avant, sous mon neuvième décile (1 : lui exactement)
    rear_spread: float = 1.6            # ... ni sous 1,6 fois cet écart à l'arrière, qui glisse plus rarement
    understeer_gap: float = 0.10        # sous-virage : l'avant glisse nettement plus que l'arrière
    nose_gap: float = 0.40              # l'avant glisse à ce point plus que l'arrière : la voiture sous-vire, quoi que fasse l'arrière
    counter_steer: float = 0.04         # volant à l'opposé du virage : 4 % de la dérive complète de l'avant
    counter_rear: float = 0.50          # ... pendant que l'arrière dépasse mon ordinaire, à mi-chemin de la glisse au moins
    settle_s: float = 0.50              # glisse ou rotation rattrapée au volant dans les 0,5 s : c'est un survirage
    drift_level: float = 0.35           # quatre roues : les deux essieux au tiers du chemin entre mon ordinaire et la glisse...
    drift_peak: float = 0.90            # ... et presque en glisse au plus fort
    drift_min_s: float = 0.95           # plus bref, c'est un survirage ou un sous-virage de passage
    rotation_max_steering: float = 0.60  # rotation : au plus 60 % du volant habituel pour cette courbe...
    rotation_min: float = 0.12          # ... et il en manque nettement au plus fort
    rotation_min_s: float = 0.40
    rotation_after_s: float = 0.30      # jusqu'à 0,3 s après la fin du frein
    rotation_rear: float = 1.5          # l'arrière aide à tourner, sans partir (0 : mon ordinaire, 1 : il glisse)
    lock_slip: float = 0.18             # début de blocage : roue 18 % plus lente que la voiture
    lock_full: float = 0.50             # blocage : 50 % plus lente
    lock_min_s: float = 0.10
    lock_max_drift_deg: float = 15.0    # voiture en travers : une roue ralentie n'est pas un blocage
    spin_deg: float = 45.0              # voiture à plus de 45° de sa trajectoire : tête-à-queue
    drift_min_ms: float = 5.0
    spin_after_s: float = 1.5           # atteint au plus tard 1,5 s après la fin du survirage


class Signals:
    """Les voies en listes sans trou, les forces lissées, et mes références sur la course."""

    def __init__(self, channels: dict, front_weight: float | None = None, cfg: Settings | None = None):
        cfg = cfg or Settings()
        self.cfg, self.t, self.front_weight = cfg, channels["t"], front_weight
        self.n = len(self.t)
        self.lap_pct = channels.get("lap_pct") or [None] * self.n

        def column(name):
            col = channels.get(name)
            return None if col is None else [0.0 if x is None else float(x) for x in col]

        self.speed = column("speed_kmh") or [0.0] * self.n
        self.brake = column("brake") or [0.0] * self.n
        self.throttle = column("throttle") or [0.0] * self.n
        self.pedals = bool(channels.get("brake") and channels.get("throttle"))      # sans l'une, lâcher l'autre ne se juge pas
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
            return None if col is None else smooth(col, half)

        self.lat, self.lon, self.yaw = smoothed("lat_accel_g"), smoothed("long_accel_g"), smoothed("yaw_rate_deg_s")
        self.vx, self.vy = smoothed("velocity_x_ms"), smoothed("velocity_y_ms")
        self.load = smoothed("vert_accel_g") or [1.0] * self.n     # part du poids portée : 1 à plat (1.3)
        self.yaw_accel = self._slope(self.yaw)                      # rad/s²
        self.curve = [math.radians(r) / max(v, 3.0) for r, v in zip(self.yaw, self.vx)] if self.yaw and self.vx else None
        self.heights = self._heights(column)
        self.wheels = {w: column(f"{w}_speed_kmh") for w in ("lf", "rf", "lr", "rr")}
        self.max_lat = self._max_lat()
        self.skew = [0.0] * self.n
        self.bent_deg = car.straighten(self)
        # repères de la voiture ; None : la course ne suffit pas, l'équilibre n'est pas lu sans repères d'ailleurs (references.py)
        self.use_car(car.measure(self, front_weight))

    def measured_during(self, when: list[bool]) -> Signals:
        """Les mêmes voies, face à mes références de ces instants seulement : la pluie arrivée en pleine course, le pneu ne
        tient ni autant, ni au même angle. Moins d'un tour n'en donne pas : ni équilibre, ni freinage à la limite."""
        part = copy.copy(self)
        part.valid = [valid and now for valid, now in zip(self.valid, when)]
        seen = {int(100 * p) for p, valid in zip(self.lap_pct, part.valid) if valid and p is not None}
        if len(seen) >= 100 * WHOLE_LAP:
            part.max_lat = part._max_lat()
            part.use_car(car.measure(part, self.front_weight))
        else:
            part.car = part.max_braking = None
        part.valid = self.valid
        return part

    def quiet_from(self, t: float) -> float:
        """Le premier instant à partir de `t` où aucun geste n'est en cours : à fond, sans frein, en ligne droite. `t` avant
        mon premier relevé ; jamais (inf) s'il n'y en a plus jusqu'au dernier."""
        if t <= self.t[0]:
            return t
        for i in range(bisect.bisect_left(self.t, t), self.n):
            pedals = not self.pedals or self.throttle[i] >= self.cfg.full and self.brake[i] < self.cfg.brake_on
            if pedals and (not self.max_lat or abs(self.lat[i]) < QUIET_SHARE * self.max_lat):
                return self.t[i]
        return math.inf

    def _max_lat(self) -> float | None:
        moving = [abs(x) for x, valid in zip(self.lat or [], self.valid) if valid]
        return quantile(moving, 0.98) if moving else None

    def use_car(self, refs: dict | None) -> None:
        """Les repères de la voiture (car.py), et ce qui en dépend : le freinage rapporté à la charge, car avec de
        l'appui on freine bien plus fort à haute vitesse."""
        self.car = refs
        aero = refs["aero_per_ms2"] if refs else 0.0
        self.braking_g = [-x / max(0.3, 1 + aero * (v / 3.6) ** 2) for x, v in zip(self.lon, self.speed)] if self.lon else None
        hard = [x for x, brake, valid in zip(self.braking_g or [], self.brake, self.valid) if valid and brake >= 0.5]
        self.max_braking = quantile(hard, 0.95) if len(hard) >= 30 else None

    def cornering(self) -> list[int]:
        """Les instants en virage : ceux où l'équilibre de la voiture se lit."""
        floor = self.cfg.turn_min_share * self.max_lat
        return [i for i in range(self.n) if self.valid[i] and self.steer_known[i] and abs(self.lat[i]) >= floor
                and self.vx[i] > self.cfg.drift_min_ms]

    def _heights(self, column) -> dict[str, list[float]] | None:
        """Hauteur de caisse de chaque essieu (mm), moyenne de ses deux roues : le roulis s'annule (1.4)."""
        wheels = [column(f"{w}_height_mm") for w in ("lf", "rf", "lr", "rr")]
        if None in wheels:
            return None
        lf, rf, lr, rr = wheels
        return {"front": [(a + b) / 2 for a, b in zip(lf, rf)], "rear": [(a + b) / 2 for a, b in zip(lr, rr)]}

    def _slope(self, col: list[float] | None) -> list[float] | None:
        """Accélération de lacet (rad/s²) : pente de la rotation sur un dixième de seconde environ."""
        if col is None:
            return None
        k = max(1, round(0.05 / self.step))
        return [math.radians(col[min(self.n - 1, i + k)] - col[max(0, i - k)]) / ((min(self.n - 1, i + k) - max(0, i - k) or 1) * self.step)
                for i in range(self.n)]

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
