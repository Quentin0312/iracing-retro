"""Les pédales d'une voiture dont le replay ne montre que l'avancement, le volant et le rapport.

Tout s'apprend sur mes propres enregistrements, avec la même voiture et sur le même circuit, vus comme un replay les
montrerait (`Recording.as_seen`) :

  1. la courbure de la trajectoire selon le volant, la vitesse et le relief ;
  2. l'accélération de la voiture pied à fond et pied levé, par rapport et par vitesse (`Pace`) ;
  3. les pédales et la force latérale, d'après la place de l'accélération de la voiture entre ces deux allures.

Lire une voiture suit le même chemin. Sa trajectoire est lissée deux fois : la deuxième sait où le pied est à fond, et y
tient l'accélération que la voiture a alors toujours. L'endroit du tour n'est jamais donné à ce qui s'apprend, seulement
son relief : mes habitudes ne doivent pas être récitées à la place de ce que fait l'autre pilote.

Un seuil du moteur (frein à 5 %, accélérateur à 10, 85 et 95 %) est décidé à part de la valeur de la pédale : la valeur
moyenne attendue passe un seuil trop tôt ou trop tard, la question « l'a-t-elle passé ? » non.

La lecture vaut pour une voiture qui se comporte comme la mienne. `Drive.familiar` dit si c'est le cas, d'après sa poussée
pied à fond et ce que son volant fait tourner. Faussée par un choc, une voiture ne va droit que le volant tourné : cet écart
est retiré, comme sur la mienne, ou la voiture n'est plus lue s'il est trop grand.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..telemetrie.signals import Settings
from . import track as tracks
from .filters import polynomial, runs, shifted
from .recording import DT, ON_TRACK, RATE, Recording, Seen
from .regression import Regression
from .smoother import NOTHING, Path, smooth
from .track import Track

G = 9.80665
MIN_SPEED, MIN_LEARN_SPEED = 11.0, 14.0     # m/s : plus lent, une voiture n'est ni lue, ni apprise
ROUNDS = 2                                  # passes de chaque lissage
GEARS = range(1, 9)
SHIFT = (6, 12)                             # images où un changement de rapport trouble l'accélération, avant et après
# seuils que le moteur de techniques regarde (telemetrie/signals.py) : (voie, seuil)
_ENGINE = Settings()
LEVELS = (("brake", _ENGINE.brake_on), ("throttle", _ENGINE.off), ("throttle", _ENGINE.lift_below), ("throttle", _ENGINE.full))
BEND_UNITS, PEDAL_UNITS, PEDAL_DRAWS = 500, 1500, 3      # taille des deux régressions (regression.py)
LEARNT_FRAMES = 60_000                      # images retenues pour apprendre les pédales
CRUISING_SHARE = 0.3                        # part gardée des lignes droites pied à fond, qui se ressemblent toutes
# Une voiture reste connue jusqu'à ces écarts : la lecture de la mienne, moteur ou volant faussés d'autant, garde sa
# précision. Les 14 autres pilotes d'une même course restent en dessous : 0,08 m/s² et 6 % au plus.
ENGINE_GAP, WHEEL_GAP = 0.5, 0.08           # m/s² ; part de la courbure
TURNING = 3.0                               # m/s² vers l'intérieur : assez pour juger le volant
BENT_DEG, TOO_BENT_DEG = 1.2, 5.0           # volant d'une voiture faussée, en ligne droite ; écart retiré, essayé jusqu'à 4,6°
STRAIGHT_BEND, STRAIGHT_SPEED = 6e-4, 20.0  # ligne droite : rayon de plus de 1,6 km, en m/s
NEAR = 4                                    # lignes droites voisines, de chaque côté : une seule peut être agitée


@dataclass
class Drive:
    """Le pilotage lu, une valeur par image ; `read` : images où la voiture a pu l'être."""
    t: np.ndarray
    x: np.ndarray
    read: np.ndarray
    speed: np.ndarray           # m/s
    accel: np.ndarray           # m/s²
    lat_accel: np.ndarray       # m/s², tel que l'accéléromètre de la voiture l'aurait donné
    brake: np.ndarray           # 0 à 1
    throttle: np.ndarray
    place: np.ndarray           # mètres à gauche de ma ligne médiane, à 0,35 m près en virage : trop flou pour être montré ;
                                # NaN hors de `read`
    engine_gap: float           # m/s² : sa poussée pied à fond, moins celle de ma voiture ; NaN si elle n'a pas pu être jugée
    wheel_gap: float            # ce que la voiture tourne de plus que son volant ne le laissait attendre, en part

    @property
    def familiar(self) -> bool:
        """La voiture se comporte comme celle que j'ai apprise. Sinon (autre modèle, moteur abîmé), sa lecture ne vaut rien."""
        return abs(self.engine_gap) <= ENGINE_GAP and abs(self.wheel_gap) <= WHEEL_GAP


# ---------------------------------------------------------------- ce que l'on voit d'emblée

@dataclass
class _Rough:
    """Vitesse et accélération tirées du seul avancement, volant lissé."""
    speed: np.ndarray
    accel: np.ndarray
    wheel: np.ndarray
    usable: np.ndarray          # en piste, en route, et pas trop faussée


def _rough(track: Track, seen: Seen) -> _Rough:
    speed = polynomial(seen.x, 17, 2, 1, DT)
    on_road = (seen.surface == ON_TRACK) & ~seen.pit
    straight = on_road & (speed > STRAIGHT_SPEED) & (np.abs(track.at(seen.x, "road_bend")) < STRAIGHT_BEND)
    bent = _wheel_at_rest(seen.steering_deg, straight)
    usable = on_road & (speed > MIN_SPEED) & (np.abs(bent) <= TOO_BENT_DEG)
    return _Rough(speed, polynomial(speed, 17, 2, 1, DT), polynomial(seen.steering_deg - bent, 9, 2), usable)


def _wheel_at_rest(wheel: np.ndarray, straight: np.ndarray) -> np.ndarray:
    """L'angle qu'il faut tenir pour aller droit, à chaque image : 0, sauf pour une voiture faussée par un choc. Relevé ligne
    droite par ligne droite, comme sur ma voiture (`telemetrie.car.offsets`)."""
    blocks = runs(straight, RATE)
    if not blocks:
        return np.zeros(len(wheel))
    held = np.array([np.median(np.concatenate([wheel[a:b] for a, b in blocks[max(0, k - NEAR):k + NEAR + 1]])) for k in range(len(blocks))])
    middle = np.array([(a + b) / 2 for a, b in blocks])
    nearest = np.searchsorted((middle[1:] + middle[:-1]) / 2, np.arange(len(wheel)))
    return np.where(np.abs(held) > BENT_DEG, held, 0)[nearest]


def _shifting(gear: np.ndarray) -> np.ndarray:
    out = np.zeros(len(gear), bool)
    for k in np.flatnonzero(np.diff(gear)):
        out[max(0, k - SHIFT[0]):k + SHIFT[1] + 1] = True
    return out


def _bend_inputs(track: Track, seen: Seen, rough: _Rough) -> np.ndarray:
    """De quoi lire la courbure : le volant autour de l'instant, l'allure, et le relief, qui fait tourner plus ou moins
    pour un même volant."""
    v, wheel = np.maximum(rough.speed, 8), rough.wheel
    camber, crest, slope = (track.at(seen.x, n) for n in ("camber", "crest", "slope"))
    around = [shifted(wheel, k) for k in (-18, -9, -4, 0, 4, 9, 18)]
    slow = wheel / v ** 2 * 900
    return np.stack(around + [w / v * 30 for w in around] + [
        slow, wheel * v / 30, v, rough.accel, wheel * rough.accel / 10, slow * np.abs(wheel) / 50,
        camber, crest * v ** 2, slope, wheel * crest * v ** 2 / 10, shifted(rough.accel, 12), shifted(rough.accel, -12)], axis=1).astype(np.float32)


# ---------------------------------------------------------------- pied à fond, pied levé

class Pace:
    """L'accélération d'une voiture dont le pied ne bouge pas : une parabole de la vitesse et un terme de virage, par rapport."""
    ENOUGH = 150                # images d'un rapport pour lui donner la sienne

    def __init__(self, push: np.ndarray, speed: np.ndarray, gear: np.ndarray, side: np.ndarray):
        inputs = self._inputs(speed, side)
        self.common = np.linalg.solve(inputs.T @ inputs + 1e-2 * np.eye(6), inputs.T @ push)
        self.by_gear = {}
        for g in np.unique(gear):
            m = gear == g
            if m.sum() > self.ENOUGH:       # rapprochée de la règle commune : un rapport peu utilisé ne part pas au hasard
                a = inputs[m]
                self.by_gear[int(g)] = self.common + np.linalg.solve(a.T @ a + 20 * np.eye(6), a.T @ (push[m] - a @ self.common))

    @staticmethod
    def _inputs(speed: np.ndarray, side: np.ndarray) -> np.ndarray:
        v, turn = speed / 50, (side / 10) ** 2
        return np.stack([np.ones(len(v)), v, v * v, turn, turn * turn, v * turn], axis=1)

    def at(self, speed: np.ndarray, gear: np.ndarray, side: np.ndarray) -> np.ndarray:
        inputs = self._inputs(speed, side)
        out = inputs @ self.common
        for g, law in self.by_gear.items():
            m = gear == g
            out[m] = inputs[m] @ law
        return out


@dataclass
class _Motion:
    """La trajectoire lissée et ce qu'elle dit de la poussée de la voiture, zéro là où elle n'est pas lue."""
    path: Path
    read: np.ndarray
    speed: np.ndarray
    push: np.ndarray            # accélération sans l'effet de la pente
    side: np.ndarray            # accélération vers l'intérieur du virage, signée
    full: np.ndarray            # ce qu'elle vaudrait pied à fond
    coast: np.ndarray           # et pied levé

    @property
    def share(self) -> np.ndarray:
        """0 : pied levé ; 1 : à fond ; négatif : frein."""
        return (self.push - self.coast) / np.maximum(self.full - self.coast, 0.3)


# ---------------------------------------------------------------- apprendre

@dataclass
class Model:
    """Ce que mes séances apprennent d'une voiture sur un circuit."""
    track: Track
    bend: Regression
    full: Pace
    coast: Pace
    pedals: Regression


def _flat_out(seen: Seen, m: _Motion) -> np.ndarray:
    """Les images où le pied est sûrement à fond."""
    out = np.zeros(len(seen.x), bool)
    for a, b in runs(polynomial(np.where(m.read, m.share, 0), 15, 1) > 0.75, 20):
        out[a + 6:b - 6] = True
    return out & m.read & ~_shifting(seen.gear)


def _motion(track: Track, full: Pace, coast: Pace, seen: Seen, rough: _Rough, bend: np.ndarray, before: _Motion | None = None) -> _Motion:
    """La trajectoire, lissée une fois ; `before` : le lissage précédent, qui dit où le pied est à fond."""
    slope = G * track.at(seen.x, "slope")
    known = {}
    if before is not None:
        sd = 0.2 * (1 + np.maximum(0, np.abs(before.side) - 6) / 8)         # moins sûr quand les pneus tournent fort
        known = {"hold": before.full - slope, "hold_var": np.where(_flat_out(seen, before), sd ** 2 * RATE / 2, NOTHING)}
    path = smooth(track, seen.x, bend, rough.usable, ROUNDS, **known)
    read = np.isfinite(path.accel)
    speed, push = np.where(read, path.speed, 0), np.where(read, path.accel + slope, 0)
    side = np.where(read, path.speed ** 2 * path.bend, 0)
    laws = (law.at(speed, np.where(read, seen.gear, 0), np.abs(side)) for law in (full, coast))
    return _Motion(path, read, speed, push, side, *laws)


def _trajectory(model: Model, seen: Seen, rough: _Rough) -> tuple[np.ndarray, _Motion]:
    """(courbure lue au volant, trajectoire lissée deux fois)."""
    bend = model.bend.predict(_bend_inputs(model.track, seen, rough))[:, 0] / 1000
    parts = model.track, model.full, model.coast, seen, rough, bend
    return bend, _motion(*parts, before=_motion(*parts))


def _pedal_inputs(track: Track, seen: Seen, rough: _Rough, bend: np.ndarray, m: _Motion) -> np.ndarray:
    """De quoi lire les pédales : la poussée entre pied levé et pied à fond, une demi-seconde de part et d'autre."""
    slope, camber, crest, bend_rate = (track.at(seen.x, n) for n in ("slope", "camber", "crest", "bend_rate"))
    over_coast, over_full = (np.where(m.read, np.clip(m.push - law, -14, 6), 0) for law in (m.coast, m.full))
    share = np.clip(over_coast / np.maximum(m.full - m.coast, 0.3), -0.5, 1.5)
    columns = [shifted(c, k) for c in (over_coast, over_full, share) for k in (-30, -20, -14, -9, -6, -3, 0, 3, 6, 9, 14, 20, 30)]
    since, until = _shift_distance(seen.gear)
    pull = np.abs(m.side)
    columns += [pull, shifted(pull, 12) - shifted(pull, -12), m.speed, m.full - m.coast]
    columns += [np.exp(-since / 8), np.exp(-until / 8), since / 20] + [(seen.gear == g).astype(float) for g in GEARS]
    columns += [np.clip(rough.accel + G * slope - m.coast, -14, 6)] + [np.clip(shifted(rough.accel, k), -14, 6) for k in (-8, 8)]
    columns += [np.nan_to_num(m.path.accel_sd), np.nan_to_num(m.path.place_sd), bend_rate * m.speed ** 2]
    # pour la force latérale : l'accéléromètre lit aussi le dévers et les bosses
    columns += [shifted(m.side, k) for k in (-20, -12, -7, -3, 0, 3, 7, 12, 20)] + [shifted(rough.wheel, k) for k in (-12, -6, 0, 6, 12)]
    columns += [m.side + G * camber, G * camber, crest * m.speed ** 2, slope, np.where(m.read, bend, 0) * m.speed ** 2]
    return np.stack(columns, axis=1).astype(np.float32)


def _shift_distance(gear: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Images depuis le dernier changement de rapport et jusqu'au prochain, une seconde au plus."""
    frames, shifts = np.arange(len(gear)), np.flatnonzero(np.diff(gear))
    if not len(shifts):
        return np.full(len(gear), RATE), np.full(len(gear), RATE)
    after = np.searchsorted(shifts, frames, side="right")
    last, following = shifts[np.maximum(after - 1, 0)], shifts[np.minimum(np.searchsorted(shifts, frames), len(shifts) - 1)]
    since = np.where(after > 0, frames - last, RATE)
    until = np.where(following >= frames, following - frames, RATE)
    return np.minimum(since, RATE), np.minimum(until, RATE)


def _true_bend(recording: Recording, track: Track) -> np.ndarray:
    """La courbure de ma trajectoire, d'après mes positions GPS."""
    xy = tracks.plane(recording.lat, recording.lon, track.origin)
    (vx, vy), (ax, ay) = (polynomial(xy, 17, 3, d, DT).T for d in (1, 2))
    return (vx * ay - vy * ax) / np.maximum(np.hypot(vx, vy), 3) ** 3


def _paces(track: Track, recordings: list[Recording], usable: list[np.ndarray]) -> tuple[Pace, Pace]:
    """Mes deux allures : pied à fond, pied levé, sans changement de rapport."""
    rows = {"full": [], "coast": []}
    for r, ok in zip(recordings, usable):
        push = polynomial(r.speed, 13, 2, 1, DT) + G * track.at(r.seen.x, "slope")
        data = np.stack([push, r.speed, r.seen.gear, np.abs(polynomial(r.lat_accel, 9, 1))], axis=1)
        steady = ok & ~_shifting(r.seen.gear)
        for name, foot in (("full", r.throttle > 0.985), ("coast", (r.throttle < 0.01) & (r.brake < 0.005))):
            held = np.convolve(steady & foot, np.ones(11), "same") >= 11
            rows[name].append(data[held & steady & foot])
    return tuple(Pace(*np.concatenate(rows[name]).T) for name in ("full", "coast"))


def learn(recordings: list[Recording]) -> Model:
    """Apprend une voiture et un circuit sur mes enregistrements. `NotEnoughLaps` s'il n'y a pas assez de tours complets."""
    track = tracks.learn(recordings)
    seens = [r.as_seen(draw=i + 1) for i, r in enumerate(recordings)]
    roughs = [_rough(track, s) for s in seens]
    usable = [w.usable & (r.speed > MIN_LEARN_SPEED) for r, w in zip(recordings, roughs)]
    full, coast = _paces(track, recordings, usable)

    inputs = np.concatenate([_bend_inputs(track, s, w)[ok][::4] for s, w, ok in zip(seens, roughs, usable)])
    truth = np.concatenate([_true_bend(r, track)[ok][::4] * 1000 for r, ok in zip(recordings, usable)])
    model = Model(track, Regression(BEND_UNITS, 2.0, 1e-4, robust=True).fit(inputs, truth), full, coast, None)

    inputs, truth = [], []
    for r, s, w in zip(recordings, seens, roughs):
        bend, motion = _trajectory(model, s, w)
        inputs.append(_pedal_inputs(track, s, w, bend, motion)[motion.read])
        pedal = {"brake": r.brake, "throttle": r.throttle}
        truth.append(np.stack([r.brake, r.throttle, *((pedal[name] >= level).astype(float) for name, level in LEVELS), r.lat_accel / 10], axis=1)[motion.read])
    inputs, truth = np.concatenate(inputs), np.concatenate(truth)
    busy = (truth[:, 1] < 0.98) | (truth[:, 0] > 0) | (np.abs(truth[:, -1]) > 0.4)
    draw = np.random.default_rng(0)
    kept = np.flatnonzero(busy | (draw.random(len(busy)) < CRUISING_SHARE))
    kept = kept[draw.random(len(kept)) < min(1.0, LEARNT_FRAMES / len(kept))]
    model.pedals = Regression(PEDAL_UNITS, 1.0, 1e-4, draws=PEDAL_DRAWS).fit(inputs[kept], truth[kept], np.where(busy[kept], 1.0, 1 / CRUISING_SHARE))
    return model


# ---------------------------------------------------------------- lire

def _typical_gap(gap: np.ndarray, judged: np.ndarray) -> float:
    """L'écart médian sur les images où il se juge ; NaN s'il y en a moins d'une seconde."""
    return float(np.median(gap[judged])) if judged.sum() >= RATE else math.nan


def read(model: Model, seen: Seen) -> Drive:
    """Le pilotage d'une voiture vue par le replay, même modèle et même circuit que `model`."""
    rough = _rough(model.track, seen)
    bend, motion = _trajectory(model, seen, rough)
    ok = motion.read
    out = np.zeros((len(ok), 3 + len(LEVELS)))
    out[ok] = model.pedals.predict(_pedal_inputs(model.track, seen, rough, bend, motion)[ok])
    pedal = {"brake": np.clip(out[:, 0], 0, 1), "throttle": np.clip(out[:, 1], 0, 1)}
    for k, (name, level) in enumerate(LEVELS):
        passed = out[:, 2 + k] >= 0.5
        pedal[name] = np.where(passed, np.maximum(pedal[name], level), np.minimum(pedal[name], level - 1e-3))
    return Drive(seen.t, seen.x, ok, np.where(ok, motion.speed, rough.speed), np.where(ok, np.nan_to_num(motion.path.accel), rough.accel),
                 out[:, -1] * 10, pedal["brake"], pedal["throttle"], motion.path.place,
                 _typical_gap(motion.push - motion.full, _flat_out(seen, motion)),
                 _typical_gap(motion.path.bend_gap, ok & (np.abs(motion.side) > TURNING)))
