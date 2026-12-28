"""Une voiture image par image : telle qu'un replay la montre (`Seen`), et la mienne avec tout ce que je sais d'elle
(`Recording`, tirée d'un .ibt).

D'un autre pilote, un replay lu à vitesse réelle donne 60 fois par seconde son avancement sur le tour, l'angle de son
volant, son rapport et la surface où il roule. Rien d'autre : ni pédales, ni vitesse, ni place en largeur, et son régime
moteur y est figé. Mesuré le 23/12/2026 sur ma voiture, dont je connais la vérité :
  - l'avancement est juste à 2 mm près ;
  - le volant n'est redonné qu'une image sur deux, par pas de 0,47° plus 2,4 % de l'angle.
`Recording.as_seen` refait d'un de mes enregistrements ce qu'un replay en aurait montré : on apprend dans les conditions
où on lira.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..telemetrie.extraction import longueur_m
from ..telemetrie.ibt import Ibt

RATE = 60                               # images par seconde
DT = 1 / RATE
ON_TRACK, PIT_SURFACES = 3, (1, 2)      # surfaces d'iRacing
PROGRESS_NOISE_M = 0.002
WHEEL_STEP_DEG, WHEEL_STEP_SHARE = 0.47, 0.024


@dataclass
class Seen:
    """Ce qu'un replay montre d'une voiture : une valeur par image, à intervalles réguliers."""
    t: np.ndarray               # secondes de session
    x: np.ndarray               # avancement en mètres, continu d'un tour à l'autre
    steering_deg: np.ndarray    # positif à gauche
    gear: np.ndarray
    surface: np.ndarray
    pit: np.ndarray             # dans les stands
    lap: np.ndarray             # numéro du tour
    length_m: float


@dataclass
class Recording:
    """Un de mes enregistrements : la même chose, et la vérité."""
    seen: Seen                  # à la précision du .ibt
    lat: np.ndarray
    lon: np.ndarray
    alt: np.ndarray
    speed: np.ndarray           # m/s
    lat_accel: np.ndarray       # m/s², positif à gauche
    long_accel: np.ndarray
    brake: np.ndarray           # 0 à 1
    throttle: np.ndarray

    def as_seen(self, draw: int = 0) -> Seen:
        """Ce qu'un replay aurait montré de moi. `draw` : numéro du tirage du bruit."""
        s, n = self.seen, len(self.seen.x)
        wheel = s.steering_deg[np.arange(n) // 2 * 2]
        step = WHEEL_STEP_DEG + WHEEL_STEP_SHARE * np.abs(wheel)
        noise = np.random.default_rng(draw).normal(0, PROGRESS_NOISE_M, n)
        return Seen(s.t, s.x + noise, np.round(wheel / step) * step, s.gear, s.surface, s.pit, s.lap, s.length_m)


class _Clock:
    """Les relevés sur des images qui se suivent toutes. Le numéro d'image fait foi : l'heure lue avec lui en est parfois
    décalée d'une image ou deux, et la voiture semblerait sauter de 80 cm."""

    def __init__(self, frame: np.ndarray, time_s: np.ndarray):
        self._frame, self._first = np.unique(frame, return_index=True)
        self._grid = np.arange(self._frame[0], self._frame[-1] + 1)
        self._last = np.searchsorted(self._frame, self._grid, side="right") - 1
        self.t = self._grid / RATE + np.median(time_s[self._first] - self._frame / RATE)

    def held(self, values) -> np.ndarray:
        """Une image manquée garde la valeur d'avant."""
        return np.asarray(values, float)[self._first][self._last]

    def between(self, values) -> np.ndarray:
        """Une image manquée est entre ses deux voisines."""
        return np.interp(self._grid, self._frame, np.asarray(values, float)[self._first])

    def progress(self, lap_pct, length_m: float) -> np.ndarray:
        """L'avancement en mètres, sans retour à zéro sur la ligne, là même où la voiture n'a pas été vue."""
        pct = np.asarray(lap_pct, float)[self._first]
        known = (pct >= 0) & (pct <= 1.0001)
        if not known.any():
            raise ValueError("la voiture n'est nulle part sur le circuit")
        there = pct[known]
        step = np.diff(there, prepend=there[0])
        laps = np.cumsum((step < -0.5).astype(int) - (step > 0.5))
        return np.interp(self._grid, self._frame[known], there + laps) * length_m


def seen(frame, t, lap_pct, steering_deg, gear, track_surface, lap, length_m: float) -> Seen:
    """Une voiture du replay, à partir des valeurs relevées avec chaque image (`ReplayFrameNum`). Une image peut manquer."""
    clock = _Clock(np.asarray(frame, int), np.asarray(t, float))
    surface = clock.held(track_surface)
    return Seen(clock.t, clock.progress(lap_pct, length_m), clock.held(steering_deg), clock.held(gear), surface,
                np.isin(surface, PIT_SURFACES), clock.held(lap), length_m)


MINE = ("SessionTime", "SessionTick", "LapDistPct", "Lap", "Speed", "Throttle", "Brake", "SteeringWheelAngle", "Gear",
        "LatAccel", "LongAccel", "Lat", "Lon", "Alt", "PlayerTrackSurface", "OnPitRoad")


def from_ibt(path: str | Path) -> Recording:
    """Un de mes enregistrements d'iRacing. Lu dans le .ibt lui-même : `telemetrie.json.gz` arrondit l'avancement à 4 cm,
    vingt fois plus que ce qu'un replay en montre."""
    with Ibt(path) as f:
        raw = {name: np.array(values, float) for name, values in f.voies([n for n in MINE if f.a(n)]).items()}
        length_m = longueur_m(f.session)
    if not length_m or not len(raw["SessionTime"]):
        raise ValueError(f"{Path(path).name} : circuit ou données absents")
    frame = np.round(raw["SessionTick"] if "SessionTick" in raw else raw["SessionTime"] * RATE).astype(int)
    clock = _Clock(frame, raw["SessionTime"])
    mine = Seen(clock.t, clock.progress(raw["LapDistPct"], length_m), np.degrees(clock.between(raw["SteeringWheelAngle"])),
                clock.held(raw["Gear"]), clock.held(raw["PlayerTrackSurface"]), clock.held(raw["OnPitRoad"]) > 0,
                clock.held(raw["Lap"]), length_m)
    return Recording(mine, *(clock.between(raw[n]) for n in
                             ("Lat", "Lon", "Alt", "Speed", "LatAccel", "LongAccel", "Brake", "Throttle")))
