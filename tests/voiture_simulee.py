"""Voitures simulées dont on connaît la vérité : l'examen du moteur de techniques.

Un modèle de voiture simple mais complet pour ce qu'on juge (pneus à sommet, transferts de charge, appui, propulsion,
traction ou quatre roues motrices, ABS, relief, dévers) suit un circuit avec un pilote qui commet des fautes tirées au
sort. Il rend les mêmes voies qu'un telemetrie.json.gz et, à part, **l'état vrai des pneus** : c'est lui qui dit si un
essieu a dépassé son sommet, jamais le geste que le pilote devait faire.

Ce n'est pas iRacing : pas de température, ni d'usure, ni de vraie suspension. Bibliothèque standard seulement.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

G = 9.80665
DT, EVERY = 1 / 240, 4              # calcul à 240 Hz, voies à 60 Hz
STIFFER_REAR = 1.12                 # essieu arrière un peu plus raide : une voiture stable loin de la limite


@dataclass(frozen=True)
class Car:
    name: str
    mass: float
    wheelbase: float
    front: float                    # part du poids sur l'avant
    cg_h: float
    mu: tuple[float, float]         # adhérence avant, arrière
    peak: tuple[float, float]       # dérive au sommet du pneu, avant et arrière (degrés)
    ratio: float                    # degrés de volant pour 1° de roue
    power: float                    # W
    drive: float                    # part du couple moteur à l'arrière (1 : propulsion, 0 : traction)
    brakes: float = 0.62            # part du frein à l'avant
    downforce: float = 0.0          # N par (m/s)²
    drag: float = 0.6
    abs: bool = False
    shape: float = 1.35             # courbe du pneu après le sommet : plus haut, il lâche davantage
    slope: float = 2.4              # courbe du pneu avant le sommet : pente au départ (Ray et GR86 réelles : entre 1,9 et 3)
    aero_front: float | None = None     # part de l'appui sur l'avant ; None : comme le poids
    sag: tuple[float, float] = (20, 0.85)       # la caisse s'enfonce de tant de mm sous son poids ; 1 : en proportion, moins : butées


# voitures d'atelier : celles qui servent à choisir la règle commune
WORKSHOP = [
    Car("monoplace-ecole", 560, 2.40, .45, .32, (1.60, 1.76), (8.5, 9.5), 12, 85e3, 1.0, .60, 0.0, .45, False, 1.25, 2.6),
    Car("coupe-propulsion", 1330, 2.57, .53, .46, (1.42, 1.52), (5.0, 5.2), 13.5, 170e3, 1.0, .64, .25, .75, True, 1.40, 2.0),
    Car("compacte-traction", 1180, 2.55, .62, .50, (1.40, 1.50), (6.0, 6.2), 15, 150e3, 0.0, .70, .2, .75, False, 1.35, 2.3),
    Car("biplace-appui", 720, 2.70, .46, .30, (1.65, 1.78), (4.2, 4.6), 11, 210e3, 1.0, .58, 2.2, .95, False, 1.45, 2.2),
    Car("berline-souple", 1550, 2.80, .55, .54, (1.15, 1.26), (7.5, 8.2), 16, 210e3, 1.0, .64, .1, .8, False, 1.25, 2.8),
]
# premier examen (24/12/2026) : il a montré deux défauts de la règle, corrigés depuis ; ces voitures sont donc passées à l'atelier
FIRST_EXAM = [
    Car("gt3", 1330, 2.70, .47, .42, (1.62, 1.74), (5.2, 5.6), 13, 380e3, 1.0, .58, 2.6, 1.1, True, 1.40, 2.2),
    Car("monoplace-appui", 670, 2.85, .44, .28, (1.72, 1.86), (4.0, 4.4), 10, 190e3, 1.0, .57, 2.4, 1.0, False, 1.45, 2.0),
    Car("tourisme-traction", 1265, 2.65, .61, .44, (1.55, 1.66), (6.8, 6.8), 14, 260e3, 0.0, .72, .7, .9, False, 1.35, 2.5),
    Car("stock-car", 1480, 2.79, .50, .48, (1.38, 1.48), (7.5, 8.0), 12, 480e3, 1.0, .60, .5, 1.0, False, 1.30, 2.7),
    Car("moteur-arriere", 1260, 2.46, .40, .43, (1.56, 1.68), (6.2, 7.0), 14.5, 340e3, 1.0, .54, .8, .85, False, 1.35, 2.4),
    Car("prototype", 1050, 3.00, .48, .33, (1.68, 1.80), (4.6, 4.8), 11, 420e3, 0.75, .55, 3.6, 1.2, False, 1.45, 2.1),
]
# deuxième examen (24/12/2026) : survirages annoncés à tort trop souvent, d'où la lecture du poids de chaque roue
SECOND_EXAM = [
    Car("monoplace-legere", 480, 2.10, .42, .34, (1.35, 1.48), (9.0, 10.0), 13, 45e3, 1.0, .58, 0.0, .40, False, 1.25, 2.5),
    Car("gt4", 1430, 2.63, .51, .45, (1.52, 1.64), (5.8, 6.2), 14, 300e3, 1.0, .62, .9, .95, True, 1.38, 2.2),
    Car("integrale", 1240, 2.55, .56, .47, (1.45, 1.55), (6.6, 6.9), 13, 230e3, .55, .62, .6, .85, False, 1.33, 2.4),
    Car("ancienne", 1080, 2.45, .52, .50, (1.12, 1.24), (9.0, 10.2), 17, 160e3, 1.0, .62, 0.0, .75, False, 1.22, 2.7),
    Car("grande-monoplace", 760, 3.05, .45, .29, (1.76, 1.90), (4.4, 4.8), 11, 480e3, 1.0, .57, 4.4, 1.35, False, 1.45, 2.1),
    Car("citadine-traction", 1050, 2.50, .63, .50, (1.30, 1.40), (6.4, 6.6), 15, 105e3, 0.0, .72, .05, .70, True, 1.32, 2.4),
]
# troisième examen (24/12/2026), réussi ; à l'atelier depuis que la règle a de nouveau changé (appui lu sur la hauteur de caisse)
THIRD_EXAM = [
    Car("roadster", 1040, 2.33, .52, .44, (1.36, 1.46), (6.8, 7.4), 15, 120e3, 1.0, .60, .05, .65, False, 1.30, 2.4),
    Car("formule-moyenne", 610, 2.75, .46, .30, (1.66, 1.80), (5.0, 5.6), 12, 160e3, 1.0, .58, 1.6, .90, False, 1.40, 2.2),
    Car("lourde-americaine", 1610, 2.74, .54, .50, (1.40, 1.50), (6.6, 7.0), 15, 340e3, 1.0, .62, .6, 1.0, True, 1.33, 2.5),
    Car("sport-prototype", 900, 2.90, .45, .31, (1.70, 1.84), (4.8, 5.4), 12, 330e3, 1.0, .56, 3.0, 1.1, False, 1.42, 2.3),
    Car("traction-course", 1100, 2.56, .64, .46, (1.48, 1.60), (7.2, 7.4), 13, 190e3, 0.0, .73, .3, .80, False, 1.35, 2.2),
    Car("vieille-monoplace", 520, 2.35, .43, .36, (1.22, 1.36), (10.5, 11.5), 13, 110e3, 1.0, .58, 0.0, .55, False, 1.22, 2.7),
]
# quatrième examen (25/12/2026) : des voitures à appui, dont la répartition n'est pas celle du poids. Raté : volant illisible à très fort appui
FOURTH_EXAM = [
    Car("gt3-moteur-central", 1300, 2.66, .46, .41, (1.52, 1.62), (4.6, 4.4), 15, 400e3, 1.0, .56, 2.0, 1.1, True, 1.42, 2.3, .40, (24, .75)),
    Car("monoplace-ovale", 780, 3.05, .45, .28, (1.74, 1.88), (4.2, 3.6), 14, 500e3, 1.0, .57, 4.0, 1.3, False, 1.45, 2.1, .38, (10, .70)),
    Car("prototype-usine", 1030, 3.10, .50, .32, (1.72, 1.80), (4.4, 4.6), 12, 500e3, .70, .54, 4.4, 1.2, True, 1.44, 2.2, .46, (12, .80)),
    Car("monoplace-ailerons", 540, 2.60, .43, .31, (1.58, 1.72), (5.6, 6.0), 11, 135e3, 1.0, .59, 1.1, .75, False, 1.36, 2.4, .36, (16, .90)),
    Car("vieille-gt", 1210, 2.40, .48, .49, (1.24, 1.36), (7.8, 8.6), 16, 260e3, 1.0, .62, -.15, .80, False, 1.26, 2.6, .60, (45, .95)),
    Car("traction-diesel", 1390, 2.58, .61, .53, (1.26, 1.34), (7.6, 7.4), 17, 125e3, 0.0, .70, .1, .80, True, 1.28, 2.3, .20, (40, .90)),
]
# cinquième examen (25/12/2026) : réussi à un demi-point près ; à l'atelier depuis la relecture (voitures lourdes illisibles sur peu de tours)
FIFTH_EXAM = [
    Car("gt3-moteur-avant", 1340, 2.80, .52, .43, (1.48, 1.60), (5.4, 5.2), 14, 390e3, 1.0, .60, 1.7, 1.15, True, 1.38, 2.2, .44, (26, .80)),
    Car("grande-formule", 720, 3.20, .46, .27, (1.80, 1.92), (3.9, 4.1), 12, 620e3, 1.0, .56, 5.2, 1.5, False, 1.46, 2.0, .43, (8, .75)),
    Car("prototype-leger", 700, 2.55, .42, .32, (1.60, 1.76), (5.2, 5.8), 13, 200e3, 1.0, .57, 1.9, .90, False, 1.40, 2.4, .35, (18, .85)),
    Car("berline-course", 1290, 2.75, .54, .46, (1.44, 1.54), (6.4, 6.0), 16, 330e3, 1.0, .61, 1.0, 1.0, False, 1.34, 2.3, .42, (22, .90)),
    Car("petite-monoplace", 430, 2.05, .41, .35, (1.28, 1.42), (8.2, 9.4), 10, 38e3, 1.0, .59, -.05, .45, False, 1.24, 2.6, .70, (30, 1.0)),
    Car("traction-ailerons", 1210, 2.62, .62, .47, (1.46, 1.54), (6.0, 6.4), 14, 250e3, 0.0, .71, .9, .95, False, 1.36, 2.1, .35, (25, .85)),
]
# sixième examen (25/12/2026) : volant du prototype lu au double de sa démultiplication, blocages dits « début de blocage »
SIXTH_EXAM = [
    Car("gt-lourde", 1480, 2.90, .53, .45, (1.42, 1.54), (6.0, 5.8), 15, 420e3, 1.0, .61, 1.3, 1.1, True, 1.36, 2.4, .43, (28, .85)),
    Car("camionnette", 1700, 2.95, .58, .60, (1.10, 1.18), (8.0, 8.4), 18, 220e3, 1.0, .66, 0.0, 1.1, True, 1.24, 2.6, None, (50, .90)),
    Car("monoplace-turbo", 640, 2.80, .44, .30, (1.70, 1.82), (4.8, 5.2), 11, 260e3, 1.0, .57, 2.6, 1.05, False, 1.42, 2.1, .38, (14, .80)),
    Car("prototype-lourd", 1120, 3.15, .49, .33, (1.66, 1.76), (4.6, 5.0), 13, 510e3, .80, .55, 3.4, 1.15, True, 1.43, 2.3, .44, (15, .80)),
    Car("coupe-legere", 890, 2.35, .50, .44, (1.34, 1.44), (6.6, 7.2), 13, 130e3, 1.0, .61, .1, .65, False, 1.31, 2.5, .30, (32, .95)),
    Car("tourisme-integrale", 1310, 2.68, .57, .46, (1.50, 1.58), (6.2, 6.4), 14, 300e3, .50, .63, .8, .95, False, 1.36, 2.2, .40, (24, .90)),
]
# septième examen (25/12/2026) : jamais regardées pour régler
EXAM = [
    Car("gte", 1260, 2.72, .45, .40, (1.56, 1.66), (5.0, 5.3), 12, 370e3, 1.0, .57, 2.3, 1.1, False, 1.40, 2.2, .39, (20, .80)),
    Car("hypercar", 1040, 3.12, .48, .31, (1.74, 1.84), (4.3, 4.4), 14, 500e3, .72, .54, 4.0, 1.2, False, 1.44, 2.1, .43, (13, .75)),
    Car("formule-regionale", 660, 2.95, .45, .29, (1.68, 1.80), (4.6, 5.0), 13, 200e3, 1.0, .58, 2.2, .95, False, 1.42, 2.3, .40, (12, .85)),
    Car("traction-cup", 1080, 2.52, .63, .48, (1.42, 1.50), (6.2, 6.6), 15, 175e3, 0.0, .72, .3, .80, True, 1.34, 2.2, .40, (26, .90)),
    Car("vieille-berline", 1420, 2.78, .56, .55, (1.08, 1.18), (8.6, 9.0), 19, 240e3, 1.0, .64, -.1, .95, False, 1.24, 2.7, .65, (48, .95)),
    Car("monoplace-club", 510, 2.40, .43, .33, (1.42, 1.56), (7.8, 8.8), 11, 95e3, 1.0, .59, .05, .50, False, 1.27, 2.5, .50, (24, .95)),
]


# ---------------------------------------------------------------- circuit

class Track:
    """Courbure, pente, dévers et courbure verticale, mètre par mètre. `corners` : (longueur droite, rayon, angle)."""

    def __init__(self, corners: list[tuple[float, float, float]], seed: int):
        rnd = random.Random(seed)
        k = []
        self.corners = []           # (début, fin) en mètres
        for straight, radius, angle in corners:
            k += [0.0] * int(straight)
            a = len(k)
            k += [math.copysign(1 / radius, angle)] * int(radius * math.radians(abs(angle)))
            self.corners.append((a, len(k)))
        self.n = len(k)
        for _ in range(2):          # la courbure monte et descend progressivement
            k = self._smooth(k, 14)
        self.k = k
        waves = [(rnd.uniform(1, 5), n, rnd.uniform(0, 6.28)) for n in (1, 2, 3, 5)]
        height = [sum(h * math.sin(2 * math.pi * n * s / self.n + p) for h, n, p in waves) for s in range(self.n)]
        self.z = height
        self.slope = [(height[(s + 5) % self.n] - height[s - 5]) / 10 for s in range(self.n)]
        self.crest = [(self.slope[(s + 5) % self.n] - self.slope[s - 5]) / 10 for s in range(self.n)]
        bank = rnd.uniform(0.0, 0.04)
        self.bank = [bank * max(-1.0, min(1.0, x * 60)) for x in k]      # penchée vers l'intérieur

    def _smooth(self, xs, half):
        n, total, out = len(xs), sum(xs[-half:]) + sum(xs[:half + 1]), []
        for i in range(n):
            out.append(total / (2 * half + 1))
            total += xs[(i + half + 1) % n] - xs[i - half]
        return out


TRACKS = {
    "atelier-1": lambda: Track([(420, 45, 95), (180, 90, -70), (300, 30, 150), (260, 140, 60), (90, 60, -80), (380, 55, 110),
                                (120, 200, -45)], 1),
    "atelier-2": lambda: Track([(500, 35, -120), (220, 160, 50), (150, 70, 90), (330, 50, -100), (100, 40, 80), (280, 110, -75)], 2),
    "examen-1": lambda: Track([(460, 38, 105), (140, 75, -85), (360, 120, 80), (200, 28, -160), (300, 65, 90), (110, 180, -55),
                               (240, 50, 75)], 11),
    "examen-2": lambda: Track([(550, 60, 90), (120, 45, -95), (260, 150, -60), (340, 33, 130), (160, 85, 70), (290, 48, -110)], 12),
    "examen-4": lambda: Track([(430, 42, -110), (160, 100, 60), (340, 58, -80), (220, 30, 145), (120, 80, -65), (300, 130, 55)], 21),
    "examen-5": lambda: Track([(520, 36, 125), (200, 66, -90), (280, 170, 45), (150, 46, -105), (330, 88, 75)], 22),
    "examen-6": lambda: Track([(400, 48, 100), (210, 34, -140), (170, 120, 70), (360, 62, -95), (110, 74, 85), (260, 160, -50)], 31),
    "examen-7": lambda: Track([(480, 40, -115), (130, 90, 80), (320, 54, 100), (240, 200, -40), (190, 31, -150), (290, 80, 70)], 32),
    "examen-8": lambda: Track([(620, 65, 95), (140, 38, -130), (380, 190, 60), (210, 52, 105), (300, 95, -80), (120, 34, 110)], 41),
    "examen-9": lambda: Track([(350, 30, 165), (260, 140, -65), (480, 47, -100), (150, 72, 85), (330, 110, 70), (90, 41, -120), (240, 85, 55)], 42),
    "examen-10": lambda: Track([(450, 44, 135), (180, 78, -75), (300, 150, 50), (260, 36, -120), (140, 58, 95), (350, 105, -65)], 51),
    "examen-11": lambda: Track([(580, 52, -100), (120, 32, 140), (310, 88, 80), (230, 210, -45), (160, 47, -115), (280, 64, 90)], 52),
    "examen-12": lambda: Track([(500, 58, 110), (150, 35, -125), (270, 125, 65), (190, 48, -95), (370, 82, 85), (130, 170, -50)], 61),
    "examen-13": lambda: Track([(410, 33, -150), (240, 98, 70), (330, 45, 105), (110, 68, -80), (290, 145, -55), (200, 40, 120)], 62),
    "examen-14": lambda: Track([(470, 50, -115), (160, 88, 75), (350, 37, 130), (220, 135, -60), (130, 62, 85), (280, 45, -100)], 71),
    "examen-15": lambda: Track([(540, 31, 155), (190, 110, -65), (300, 56, -95), (100, 75, 80), (340, 180, 50), (230, 42, -120)], 72),
    "examen-3": lambda: Track([(390, 70, -100), (310, 32, -140), (130, 95, 65), (420, 42, 120), (170, 130, -50), (210, 55, 85)], 13),
}


# ---------------------------------------------------------------- pneu et vitesse possible

def _curve(x: float, car: Car, axle: int) -> float:
    """Force latérale (part du maximum) selon la dérive (part du sommet) : monte, sommet à 1, redescend un peu
    (formule magique de Pacejka, dont le facteur E est choisi pour mettre le sommet à 1)."""
    c = car.shape
    b = car.slope * STIFFER_REAR ** axle / c
    e = (b - math.tan(math.pi / (2 * c))) / (b - math.atan(b))
    return math.sin(c * math.atan(b * x - e * (b * x - math.atan(b * x))))


def _speeds(car: Car, track: Track, share: float) -> list[float]:
    """Vitesse visée à chaque mètre pour utiliser `share` de l'adhérence."""
    mu = min(car.mu) * share * 0.95
    top = (car.power / car.drag) ** (1 / 3) * 0.97

    def lateral(s):
        k = abs(track.k[s])
        den = car.mass * k - mu * car.downforce - mu * car.mass * max(-.004, min(.004, track.crest[s]))
        g = G * (mu + abs(track.bank[s]))
        return top if den <= 0 else min(top, math.sqrt(car.mass * g / den))

    v = [lateral(s) for s in range(track.n)]
    for _ in range(2):
        for s in range(track.n - 1, -1, -1):
            nxt = v[(s + 1) % track.n]
            grip = mu * (G + car.downforce * nxt * nxt / car.mass)
            left = math.sqrt(max(0.0, 1 - min(1.0, nxt * nxt * abs(track.k[s]) / grip) ** 2))
            v[s] = min(v[s], math.sqrt(nxt * nxt + 2 * 0.80 * grip * left))
    return v


# ---------------------------------------------------------------- la course

FAULTS = ("fast", "power", "lift", "flick", "lock", "spin", "slide")


def race(car: Car, track: Track, laps: int, seed: int, faults: float = 0.35, bent: float = 0.0,
         slippery: tuple[int, float] | None = None, grip_share: float = 0.97) -> dict:
    """Une course. `faults` : part des virages où le pilote force. `bent` : degrés de travers en ligne droite à
    partir de la mi-course (voiture faussée par un choc). `slippery` : (virage, adhérence restante), une piste sale à un seul
    endroit. `grip_share` : part de l'adhérence que le pilote cherche. Rend {channels, truth, laps, corners, length_m, front_weight}."""
    rnd, shake = random.Random(seed), random.Random(seed + 1)       # `shake` à part : les courses déjà jugées restent les mêmes
    m, L = car.mass, car.wheelbase
    a, b = L * (1 - car.front), L * car.front
    inertia = m * a * b * 1.05
    base = _speeds(car, track, grip_share)
    peak = [math.radians(x) for x in car.peak]
    names = ("t", "lap_pct", "speed_kmh", "throttle", "brake", "steering_deg", "track_surface", "lat_accel_g", "long_accel_g",
             "vert_accel_g", "yaw_rate_deg_s", "velocity_x_ms", "velocity_y_ms", "lf_speed_kmh", "rf_speed_kmh",
             "lr_speed_kmh", "rr_speed_kmh", "alt_m", "abs_active", "lf_height_mm", "rf_height_mm", "lr_height_mm", "rr_height_mm")
    ch = {k: [] for k in names}
    # part du sommet de chaque essieu ; roue ralentie ; travers ; mètres parcourus et place en largeur (à gauche), sans arrondi
    truth = {k: [] for k in ("front", "rear", "lock", "beta", "travelled", "off")}

    def plan(lap):
        out = {}
        for c in range(len(track.corners)):
            kind = rnd.choice(FAULTS) if lap > 1 and rnd.random() < faults else None
            out[c] = (kind, rnd.uniform(0.6, 1.3), rnd.gauss(1.0, 0.012), rnd.uniform(-3, 3))
        return out

    s, off, head, vx, vy, r = 0.0, 0.0, 0.0, base[0] * .8, 0.0, 0.0
    steer = thr = brk = af = ar = ax = 0.0
    slip = [0.0, 0.0]                       # glissement en long des roues avant et arrière
    delay = [0.0] * round(0.12 / DT)        # ce que le pilote voit de la glisse arrière, avec son temps de réaction
    t, lap, lost, todo, lines = 0.0, 1, 0.0, plan(1), [0.0]
    i = 0
    while lap <= laps:
        pos = int(s) % track.n
        c = next((j for j, (_, e) in enumerate(track.corners) if pos <= e + 25), None)
        kind, force, pace, noise = todo.get(c, (None, 1.0, 1.0, 0.0)) if c is not None else (None, 1.0, 1.0, 0.0)
        ca, cb = track.corners[c] if c is not None else (0, 0)
        inside = c is not None and ca - 5 <= pos <= cb + 25
        depth = (pos - ca) / max(1, cb - ca) if inside else -1.0
        # --- pilote
        want = base[int(s + vx * 0.12) % track.n] * pace
        if kind == "fast":
            want *= 1 + 0.07 * force
        elif kind == "slide":
            want *= 1 + 0.045 * force
        err = want - vx
        t_brk = max(0.0, min(1.0, -err * 0.55 - 0.05)) if err < -0.15 else 0.0
        t_thr = max(0.0, min(1.0, 0.35 + err * 0.5)) if err > -0.4 else 0.0
        k_now = track.k[int(s + vx * 0.10) % track.n]
        sign = math.copysign(1.0, k_now)
        if inside:
            if kind == "power" and 0.45 < depth < 0.45 + 0.35 * force:
                t_thr, t_brk = 1.0, 0.0
            elif kind == "lift" and 0.35 < depth < 0.35 + 0.3 * force:
                t_thr, t_brk = 0.0, 0.18 * force
            elif kind == "spin" and depth > 0.4:
                t_thr, t_brk = 1.0, 0.0
        if kind == "lock" and t_brk > 0.35:
            t_brk = min(1.0, t_brk * (1.6 + 0.5 * force))
        thr += max(-9 * DT, min(5 * DT, t_thr - thr))
        brk += max(-5 * DT, min(9 * DT, t_brk - brk))
        if brk > 0.02:
            thr = 0.0
        delay.append(math.atan2(vy - b * r, max(vx, 4.0)))
        seen = delay.pop(0)
        ay_want = vx * vx * k_now
        under = (peak[0] / car.mu[0] - peak[1] / car.mu[1] / STIFFER_REAR) / car.slope / G
        preview = off + vx * 0.45 * math.sin(head) - 0.5 * noise * 0.05
        road = L * k_now + under * ay_want - 0.035 * preview - 0.30 * head
        catching = max(0.0, abs(seen) - 0.85 * peak[1]) if seen * sign < 0 else 0.0
        if kind != "spin" or depth < 0.4:
            road -= sign * 1.5 * catching
        if kind == "flick" and inside and depth < 0.10 + 0.12 * force:
            road += sign * 0.75 * peak[0] * force
        road = max(-0.6, min(0.6, road))
        steer += max(-6.0 / car.ratio * DT * 1.6, min(6.0 / car.ratio * DT * 1.6, road - steer))
        # --- charges
        slope, bank, crest = track.slope[pos], track.bank[pos], track.crest[pos]
        weight = m * max(0.3 * G, G + vx * vx * max(-.006, min(.006, crest))) + car.downforce * vx * vx
        shift = 0.0 if car.aero_front is None else (car.front - car.aero_front) * car.downforce * vx * vx       # appui déporté vers l'arrière
        fz_r = max(0.12 * weight, min(0.88 * weight, weight * (1 - car.front) + shift + m * ax * car.cg_h / L))
        fz = (weight - fz_r, fz_r)
        static = (m * G * car.front, m * G * (1 - car.front))
        dirt = slippery[1] if slippery and inside and c == slippery[0] else 1.0
        cap = [dirt * car.mu[j] * fz[j] * (1 - 0.10 * (fz[j] / static[j] - 1)) for j in (0, 1)]
        # --- en long
        tract = thr * min(car.power / max(vx, 12.0), m * G * 0.75)
        braking = brk * 1.25 * (car.mu[0] * m * G + car.mu[0] * car.downforce * vx * vx * .8)
        ask = [tract * (1 - car.drive) - braking * car.brakes, tract * car.drive - braking * (1 - car.brakes)]
        active, fx = False, [0.0, 0.0]
        for j in (0, 1):
            use = ask[j] / cap[j]
            if car.abs and use < -0.92:
                use, active = -0.92, True
            goal = 0.05 * use if abs(use) <= 1.0 else math.copysign(min(1.0, 0.08 + 1.6 * (abs(use) - 1.0)), use)
            slip[j] += (goal - slip[j]) * DT / (0.05 if abs(goal) > abs(slip[j]) else 0.07)
            fx[j] = cap[j] * max(-1.0, min(1.0, use)) * (0.88 if abs(slip[j]) > 0.15 else 1.0)
        # --- en large
        relax = max(vx, 5.0) * DT / 0.35
        slow = max(vx, 3.0)
        af += (steer - math.atan2(vy + a * r, slow) - af) * min(1.0, relax)
        ar += (-math.atan2(vy - b * r, slow) - ar) * min(1.0, relax)
        grow = [peak[j] * (1 + 0.12 * (fz[j] / static[j] - 1)) for j in (0, 1)]
        fy = []
        for j, al in ((0, af), (1, ar)):
            left = math.sqrt(max(0.05, 1 - (fx[j] / cap[j]) ** 2)) * (1 - 0.6 * min(1.0, max(0.0, abs(slip[j]) - 0.06)))
            fy.append(cap[j] * left * _curve(al / grow[j], car, j))
        # --- mouvement
        force_x = fx[0] * math.cos(steer) - fy[0] * math.sin(steer) + fx[1] - car.drag * vx * vx
        force_y = fy[0] * math.cos(steer) + fx[0] * math.sin(steer) + fy[1]
        ax, ay = force_x / m, force_y / m
        vx += (ax + vy * r - G * slope) * DT
        vy += (ay - vx * r + G * bank) * DT
        r += (a * (fy[0] * math.cos(steer) + fx[0] * math.sin(steer)) - b * fy[1]) / inertia * DT
        k = track.k[pos]
        ds = (vx * math.cos(head) - vy * math.sin(head)) / max(0.2, 1 - off * k)
        off += (vx * math.sin(head) + vy * math.cos(head)) * DT
        head += (r - k * ds) * DT
        s += max(0.0, ds) * DT
        out = abs(off) > 9.0
        beta = math.atan2(vy, max(vx, 0.1))
        # --- voies
        if i % EVERY == 0:
            wheel = [vx * (1 + slip[0]) * 3.6, vx * (1 + slip[1]) * 3.6]
            other = [vx * (1 + 0.35 * slip[0]) * 3.6, vx * (1 + 0.35 * slip[1]) * 3.6]       # l'autre roue de l'essieu ralentit moins
            wrong = math.radians(bent) if lap > laps / 2 else 0.0
            q = rnd.gauss
            # la caisse s'enfonce sous son poids et l'appui, un peu moins vite quand la charge monte (butées), et prend du roulis
            sunk = [60 - car.sag[0] * (fz[j] / static[j]) ** car.sag[1] for j in (0, 1)]
            lean = 6 * ay / G
            height = [x + side * lean + shake.gauss(0, .8) for x in sunk for side in (1, -1)]
            row = (t, (s % track.n) / track.n, math.hypot(vx, vy) * 3.6, thr, brk,
                   math.degrees(steer) * car.ratio + wrong * 57.3 * car.ratio * .4 + q(0, .3),
                   0 if out else 3, ay / G + q(0, .02), ax / G + q(0, .015), (weight - car.downforce * vx * vx) / m / G + q(0, .03),
                   math.degrees(r) + q(0, .15), vx, vy + wrong * vx + q(0, .01),
                   wheel[0] - r * 2.7, other[0] + r * 2.7, wheel[1] - r * 2.7, other[1] + r * 2.7, track.z[pos], int(active), *height)
            for name, value in zip(names, row):
                ch[name].append(round(value, 4))
            truth["front"].append(abs(af) / grow[0])
            truth["rear"].append(abs(ar) / grow[1])
            truth["lock"].append(-min(slip) if brk > .05 else 0.0)
            truth["beta"].append(math.degrees(abs(beta)))
            truth["travelled"].append((lap - 1) * track.n + s)
            truth["off"].append(off)
        i += 1
        t += DT
        if s >= track.n:
            s -= track.n
            lap += 1
            todo = plan(lap)
            lines.append(t)
        # sortie ou tête-à-queue : la voiture finit de glisser, puis repart au milieu de la piste
        lost = lost + DT if out or abs(beta) > 1.0 or vx < 6 else 0.0
        if lost > 1.2:
            off = head = vy = r = steer = af = ar = ax = 0.0
            vx, lost, slip = max(14.0, base[int(s) % track.n] * .6), 0.0, [0.0, 0.0]
    limits = [{"n": n + 1, "debut_s": x, "fin_s": y} for n, (x, y) in enumerate(zip(lines, lines[1:]))]
    edges = [0.0] + [(track.corners[j][1] + track.corners[j + 1][0]) / 2 / track.n for j in range(len(track.corners) - 1)] + [1.0]
    corners = [{"id": f"V{j + 1}", "debut_pct": x, "fin_pct": y} for j, (x, y) in enumerate(zip(edges, edges[1:]))]
    return {"channels": ch, "truth": truth, "laps": limits, "corners": corners, "length_m": float(track.n),
            "front_weight": car.front}
