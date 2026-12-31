"""Les pédales d'une voiture, lues dans son mouvement.

Une voiture qui accélère, ralentit ou se laisse aller le fait d'une façon que ses pédales expliquent presque entièrement, à vitesse,
rapport, virage et pente connus. Ce lien s'apprend sur mes tours, avec la même voiture sur le même circuit, dans les conditions où
on lira : mouvement tiré de la trajectoire, volant arrondi comme celui d'un autre, régime déduit du rapport et de la vitesse.

Le mouvement ne dit rien pendant un changement de rapport (l'embrayage est ouvert) ni au rupteur : la pédale y garde sa position.
Quand la voiture a des feux stop, ce sont eux qui disent quand elle freine, et le mouvement combien.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, replace

import numpy as np

from ..driven_lap import THROTTLE, phases
from ..other_driver.filters import runs
from ..other_driver.recording import ON_TRACK, RATE, Recording, wheel_of_others
from ..other_driver.track import Track
from .motion import GRAVITY, WINDOW, Motion, motion
from .path import Path

CENTRES, WIDTH, STIFF = 2500, 1.0, 0.1      # réseau à fonctions radiales : nombre de centres, étroitesse, amortissement
BLOCK = 8000
SEED = 1
AROUND, ROLLING = (-10, -6, -3, 0, 3, 6, 10), (-6, 0, 6)     # images d'avant et d'après qui disent le geste
CLOSE = (-12, -9, -6, -4, -2, 0, 2, 4, 6, 9, 12)            # de même, pour l'accélérateur seul
EDGE = max(CLOSE) + WINDOW // 2             # images : plus près du bout d'un film, il en manque pour dire le geste
DRAG, ROLL = 0.00065, 0.15                  # ce qui ralentit une voiture sans qu'elle freine, en gros : le réseau apprend le reste
EFFORT_RANGE = -60.0, 35.0
ENGINE_RANGE = -5.0, 30.0                   # ce qu'un moteur pousse : à part, sinon les freinages, trois fois plus forts, le noient
MIN_SPEED, FAR_M, WRONG_SPEED = 12.0, 9.0, 0.6      # m/s, m : au-delà, l'enregistrement n'apprend rien (arrêt, sortie, téléportation)
AROUND_BAD = 30                             # images autour d'un mauvais moment, écartées aussi
PARTIAL = 0.03, 0.97                        # une pédale entre les deux : les moments rares, tous gardés
PLAIN_SHARE, PLAIN_WEIGHT = 0.25, 2.0       # des autres, un sur quatre, qui compte double

FULL, OFF = 0.95, 0.10                      # pédale lue au-dessus : à fond ; en dessous : relâchée
BRAKING = 0.05                              # frein au-dessus : il freine
SHIFT, SHIFTS_TOGETHER = 9, 12              # images autour d'un changement de rapport où le mouvement ne dit rien
LIMITER_RPM = 40.0                          # à moins de tant du régime maximal : au rupteur
LIMITER_FRAMES = 12
LIGHT_BRAKE = 0.06                          # feux allumés : il freine au moins un peu
BRAKE_ON, BRAKE_OFF = 0.10, 0.065           # sans feux : c'est un freinage s'il atteint l'un, et tant qu'il dépasse l'autre
BRAKE_FRAMES, BRAKE_GAP = 6, 5
KNOWN_FULL = 0.85, 600                      # à fond de façon sûre, assez longtemps : ce que le lien donne alors vaut 1
FULL_RANGE = 0.93, 1.07


@dataclass(frozen=True)
class Gearbox:
    """Ce que le rapport engagé dit du régime."""
    rpm_per_ms: dict[int, float]            # rapport -> tr/min par m/s
    max_rpm: float

    def rpm(self, gear: np.ndarray, speed: np.ndarray) -> np.ndarray:
        known = np.array(sorted(self.rpm_per_ms))
        nearest = known[np.abs(gear[:, None] - known).argmin(1)]
        return np.array([self.rpm_per_ms[int(g)] for g in nearest]) * speed


class Network:
    """Régression à fonctions radiales, par moindres carrés."""

    def __init__(self, x: np.ndarray, y: np.ndarray, weight: np.ndarray):
        self._mean, self._spread = x.mean(0), x.std(0) + 1e-6
        z = (x - self._mean) / self._spread
        self._centres = z[np.random.default_rng(SEED).choice(len(z), min(CENTRES, len(z)), replace=False)]
        self._base = (weight[:, None] * y).sum(0) / weight.sum()
        size = len(self._centres)
        square, cross = np.zeros((size, size)), np.zeros((size, y.shape[1]))
        for a in range(0, len(z), BLOCK):
            near = self._near(z[a:a + BLOCK])
            weighted = near * weight[a:a + BLOCK, None]
            square += weighted.T @ near
            cross += weighted.T @ (y[a:a + BLOCK] - self._base)
        self._shares = np.linalg.solve(square + STIFF * self._near(self._centres) + 1e-3 * np.eye(size), cross)

    def _near(self, z: np.ndarray) -> np.ndarray:
        far = (z ** 2).sum(1)[:, None] + (self._centres ** 2).sum(1)[None] - 2 * z @ self._centres.T
        return np.exp(-WIDTH / z.shape[1] * np.maximum(far, 0))

    def __call__(self, x: np.ndarray) -> np.ndarray:
        z = (x - self._mean) / self._spread
        return self._base + np.concatenate([self._near(z[a:a + BLOCK]) @ self._shares for a in range(0, len(z), BLOCK)])


def _smooth(values: np.ndarray, width: int) -> np.ndarray:
    return np.convolve(np.pad(np.asarray(values, float), width // 2, mode="symmetric"), np.ones(width) / width, "valid")


def _median(values: np.ndarray, width: int = 5) -> np.ndarray:
    return np.median(np.lib.stride_tricks.sliding_window_view(np.pad(values, width // 2, mode="symmetric"), width), 1)


def held(gear: np.ndarray) -> np.ndarray:
    """Le rapport tenu : au point mort entre deux rapports, celui d'avant."""
    known = np.maximum.accumulate(np.where(gear > 0, np.arange(len(gear)), 0))
    return np.maximum(np.asarray(gear, int)[known], 1)


def features(m: Motion, gear: np.ndarray, rpm: np.ndarray, steering_deg: np.ndarray) -> np.ndarray:
    """Ce que le mouvement montre à chaque image, à gauche comme à droite. `gear` : tenu ; `steering_deg` : au pas des autres."""
    frames = np.arange(len(gear))

    def around(values, steps):
        return [values[np.clip(frames + k, 0, len(frames) - 1)] for k in steps]

    side = np.where(_smooth(m.aside, 9) < 0, -1.0, 1.0)
    push = m.ahead + GRAVITY * m.slope
    effort = np.clip((push + DRAG * m.speed ** 2 + ROLL) * m.speed / rpm * 1000, *EFFORT_RANGE)
    turning, wheel = np.abs(m.aside), steering_deg * side
    return np.stack([*around(np.clip(effort, *ENGINE_RANGE), CLOSE), *around(effort, AROUND), *around(push, ROLLING), rpm, gear, m.speed,
                     turning, wheel, wheel * turning, m.slope, m.camber * side, m.crest, np.gradient(_smooth(steering_deg, 5)) * side], 1)


def _shown(m: Motion, gear: np.ndarray, steering_deg: np.ndarray, gearbox: Gearbox) -> np.ndarray:
    gear = held(gear)
    return features(m, gear, np.maximum(gearbox.rpm(gear, m.speed), 1500), steering_deg)


@dataclass(frozen=True)
class Pedals:
    """Le lien du mouvement aux pédales, pour une voiture sur un circuit."""
    network: Network
    gearbox: Gearbox
    wrong: float = 0.0          # part du temps où il se trompe de pédale sur une de mes séances qu'il n'avait pas apprise

    def raw(self, m: Motion, gear: np.ndarray, steering_deg: np.ndarray) -> np.ndarray:
        """(images, 2) : accélérateur et frein tels que le mouvement les donne, sans retouche. Aux deux bouts, là où il ne les dit pas
        encore ou plus, ils gardent leur position."""
        count = len(m.speed)
        edge = min(EDGE, (count - 1) // 2)
        return self.network(_shown(m, gear, steering_deg, self.gearbox))[np.clip(np.arange(count), edge, count - 1 - edge)]

    def read(self, raw: np.ndarray, m: Motion, gear: np.ndarray, lights: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
        """(accélérateur, frein), de 0 à 1, une fois `raw` nettoyé. `lights` : feux stop allumés, à chaque image ; None sans feux."""
        throttle, brake = raw.T
        braking = _braking(brake) if lights is None else lights
        throttle = throttle / _full(throttle, gear)
        rpm = self.gearbox.rpm(held(gear), m.speed)
        throttle = _over_shifts(_at_limiter(throttle, rpm > self.gearbox.max_rpm - LIMITER_RPM, braking), gear)
        throttle = np.clip(_median(throttle), 0, 1)
        throttle = _sharp(np.where(throttle > FULL, 1.0, np.where(throttle < OFF, 0.0, throttle)))
        return throttle, np.where(braking, np.maximum(np.clip(_median(brake), 0, 1), LIGHT_BRAKE), 0.0)


def _braking(brake: np.ndarray) -> np.ndarray:
    """Quand il freine, d'après le mouvement seul."""
    smooth, on = _median(brake), np.zeros(len(brake), bool)
    for a, b in runs(smooth > BRAKE_OFF, BRAKE_FRAMES):
        on[a:b] = smooth[a:b].max() > BRAKE_ON
    for a, b in runs(~on, 1):
        if 0 < a and b < len(on) and b - a < BRAKE_GAP:
            on[a:b] = True
    return on


def _full(throttle: np.ndarray, gear: np.ndarray) -> float:
    """Ce que le lien donne quand la pédale est à fond : l'essence et les réglages d'un autre décalent un peu tout le tour."""
    surely = (throttle > KNOWN_FULL[0]) & (gear >= 3)
    value = float(np.median(throttle[surely])) if surely.sum() > KNOWN_FULL[1] else 1.0
    return value if FULL_RANGE[0] < value < FULL_RANGE[1] else 1.0


def _at_limiter(throttle: np.ndarray, limited: np.ndarray, braking: np.ndarray) -> np.ndarray:
    """Au rupteur, le moteur coupe quoi que fasse le pied : la pédale garde sa position d'avant."""
    out = throttle.copy()
    for a, b in runs(_smooth(limited & ~braking, 7) > 1e-6, LIMITER_FRAMES):
        out[a:b] = np.maximum(throttle[a:b], np.median(throttle[max(0, a - 6):a + 1]))
    return out


def _over_shifts(throttle: np.ndarray, gear: np.ndarray) -> np.ndarray:
    """Pendant un changement de rapport, la pédale est au moins à la plus basse de ses positions d'avant et d'après."""
    out, changes, k = throttle.copy(), np.flatnonzero(np.diff(gear) != 0), 0
    while k < len(changes):
        first = last = changes[k]
        while k + 1 < len(changes) and changes[k + 1] - last <= SHIFTS_TOGETHER:
            k += 1
            last = changes[k]
        a, b = max(0, first - SHIFT), min(len(out) - 1, last + SHIFT)
        out[a:b + 1] = np.maximum(out[a:b + 1], min(np.median(out[max(0, a - 3):a + 1]), np.median(out[b:b + 4])))
        k += 1
    return out


def _sharp(throttle: np.ndarray, least: float = 0.3, quick: float = 0.035) -> np.ndarray:
    """Un pied levé ou enfoncé d'un coup est lu étalé : il devient la rampe que donne sa pente au milieu, d'un palier à l'autre."""
    out, count = throttle.copy(), len(throttle)
    rate = np.gradient(_smooth(out, 3))
    way = np.where(rate > quick, 1, np.where(rate < -quick, -1, 0))
    edges = np.flatnonzero(np.diff(np.concatenate([[0], way, [0]])) != 0)
    for a, b in zip(edges, edges[1:]):
        if way[a] == 0 or b - a < 2:
            continue
        i, j = a, b
        while i > 0 and (out[i] - out[i - 1]) * way[a] > 0.004 and a - i < 14:
            i -= 1
        while j < count - 1 and (out[j + 1] - out[j]) * way[a] > 0.004 and j - b < 14:
            j += 1
        before, after = float(np.median(out[max(0, i - 4):i + 1])), float(np.median(out[j:j + 5]))
        if abs(after - before) < least:
            continue
        frames = np.arange(i, j + 1)
        share = (out[i:j + 1] - before) / (after - before)
        at = []
        for level in (0.3, 0.7):
            passed = np.flatnonzero(share >= level)
            if len(passed):
                m = passed[0]
                at.append(i + m - 1 + (level - share[m - 1]) / max(share[m] - share[m - 1], 1e-6) if m > 0 else float(i))
        if len(at) < 2 or share[0] >= 0.3:
            continue
        lasts = max((at[1] - at[0]) / 0.4, 1.0)
        out[i:j + 1] = before + (after - before) * np.clip((frames - at[0]) / lasts + 0.3, 0, 1)
    return out


def _gearbox(recordings: list[Recording]) -> Gearbox:
    gear, speed, rpm, pushed = (np.concatenate(v) for v in zip(*[
        (np.round(r.seen.gear).astype(int), r.speed, r.rpm, r.throttle > 0.5) for r in recordings]))
    ratios = {}
    for g in range(1, gear.max() + 1):
        i = (gear == g) & (speed > MIN_SPEED) & pushed
        if i.sum() > 300:
            ratios[g] = float(np.median(rpm[i] / speed[i]))
    return Gearbox(ratios, float(np.quantile(rpm, 0.9999)))


@dataclass(frozen=True)
class _Session:
    """Un de mes enregistrements, tel qu'un replay le montrerait d'un autre, et mes vraies pédales."""
    motion: Motion
    gear: np.ndarray
    steering_deg: np.ndarray    # au pas des autres
    throttle: np.ndarray
    brake: np.ndarray
    good: np.ndarray            # les images qui apprennent quelque chose

    def __getitem__(self, part: slice) -> _Session:
        moved = replace(self.motion, **{f.name: getattr(self.motion, f.name)[part] for f in fields(self.motion)})
        return _Session(moved, *(getattr(self, f.name)[part] for f in fields(self)[1:]))


def _session(recording: Recording, track: Track) -> _Session:
    seen, y = recording.seen, track.place(recording)
    m = motion(Path(np.arange(len(y)), seen.x, y, np.zeros(len(y), bool)), track)
    good = (seen.surface == ON_TRACK) & (m.speed > MIN_SPEED) & (np.abs(y) < FAR_M) & (np.abs(m.speed - recording.speed) < WRONG_SPEED)
    good &= _smooth(~good, 2 * AROUND_BAD + 1) < 1e-6
    return _Session(m, np.round(seen.gear).astype(int), wheel_of_others(seen.steering_deg), recording.throttle, recording.brake, good)


def _link(sessions: list[_Session], gearbox: Gearbox) -> Pedals:
    shown = np.concatenate([_shown(s.motion, s.gear, s.steering_deg, gearbox)[s.good] for s in sessions])
    pedals = np.concatenate([np.stack([s.throttle, s.brake], 1)[s.good] for s in sessions])
    partial = ((pedals > PARTIAL[0]) & (pedals < PARTIAL[1])).any(1)
    kept = np.flatnonzero(partial | (np.random.default_rng(0).random(len(pedals)) < PLAIN_SHARE))
    return Pedals(Network(shown[kept], pedals[kept], np.where(partial[kept], 1.0, PLAIN_WEIGHT)), gearbox)


def _pressed(throttle: np.ndarray, brake: np.ndarray) -> np.ndarray:
    """À chaque image, comme la carte le montre : 2 il freine, 1 il accélère, 0 ni l'un ni l'autre."""
    out = np.zeros(len(throttle), int)
    for kind, first, last in phases((np.arange(len(throttle)) / RATE).tolist(), throttle.tolist(), []):
        out[first:last + 1] = kind == THROTTLE
    return np.where(brake > BRAKING, 2, out)


def learn(recordings: list[Recording], track: Track) -> Pedals:
    """Le lien du mouvement aux pédales, appris sur mes enregistrements avec cette voiture. Ce qu'il vaut se mesure sur l'un d'eux, relu
    par un lien appris sans lui : le plus court de ceux où j'ai assez roulé ; si les autres en disent moins que lui, sur sa seconde
    moitié, apprise avec sa première."""
    gearbox, sessions = _gearbox(recordings), [_session(r, track) for r in recordings]
    driven = [int(s.good.sum()) for s in sessions]
    k = min((k for k, count in enumerate(driven) if 4 * count >= max(driven)), key=driven.__getitem__)
    aside, others = sessions[k], sessions[:k] + sessions[k + 1:]
    if sum(driven) < 2 * driven[k]:
        half = int(np.flatnonzero(aside.good)[driven[k] // 2])
        others, aside = [*others, aside[:half]], aside[half:]
    trial = _link(others, gearbox)
    read = trial.read(trial.raw(aside.motion, aside.gear, aside.steering_deg), aside.motion, aside.gear)
    wrong = _pressed(*read) != _pressed(aside.throttle, aside.brake)
    return replace(_link(sessions, gearbox), wrong=float(wrong[aside.good].mean()))
