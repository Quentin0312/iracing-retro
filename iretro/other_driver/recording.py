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
ON_TRACK, PIT_SURFACES, NOWHERE = 3, (1, 2), -1     # surfaces d'iRacing
MISSED = 8                              # images manquées d'affilée : au-delà, ce que la voiture a fait ne se devine plus
PROGRESS_NOISE_M = 0.002
WHEEL_STEP_DEG, WHEEL_STEP_SHARE = 0.47, 0.024
WHEEL_DEG, WHEEL_STEP = 44.1637325, 0.0116715946    # le volant des autres, exactement : une valeur sur 8 bits (63 voitures, 30/12/2026)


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
    throttle: np.ndarray        # ma pédale, sans les coups de gaz que la voiture donne seule
    # ce que demande en plus un tour filmé (iretro/seen_laps) ; None si l'enregistrement ne l'a pas
    vert_accel: np.ndarray | None = None    # m/s², pesanteur comprise
    rpm: np.ndarray | None = None
    slip: np.ndarray | None = None          # de là où pointe la voiture à là où elle va, en radians, positif à gauche

    def as_seen(self, draw: int = 0) -> Seen:
        """Ce qu'un replay aurait montré de moi. `draw` : numéro du tirage du bruit."""
        s, n = self.seen, len(self.seen.x)
        wheel = s.steering_deg[np.arange(n) // 2 * 2]
        step = WHEEL_STEP_DEG + WHEEL_STEP_SHARE * np.abs(wheel)
        noise = np.random.default_rng(draw).normal(0, PROGRESS_NOISE_M, n)
        return Seen(s.t, s.x + noise, np.round(wheel / step) * step, s.gear, s.surface, s.pit, s.lap, s.length_m)


def wheel_of_others(steering_deg: np.ndarray) -> np.ndarray:
    """L'angle de mon volant, tel qu'un replay le donnerait si j'étais un autre pilote : 44,16° x tan(0,01167 x k)."""
    return WHEEL_DEG * np.tan(WHEEL_STEP * np.round(np.arctan(np.asarray(steering_deg, float) / WHEEL_DEG) / WHEEL_STEP))


class _Clock:
    """Les relevés sur des images qui se suivent toutes. Le numéro d'image fait foi : l'heure lue avec lui s'en décale par
    moments d'une à trois images, et la voiture semblerait sauter de 80 cm ou plus."""

    def __init__(self, frame: np.ndarray, time_s: np.ndarray):
        self._frame, self._first = np.unique(frame, return_index=True)
        self._grid = np.arange(self._frame[0], self._frame[-1] + 1)
        self._last = np.searchsorted(self._frame, self._grid, side="right") - 1
        self._read = self._frame[self._last] - self._grid[0]        # la dernière image relevée, à chaque image
        self.t = self._grid / RATE + np.median(time_s[self._first] - self._frame / RATE)

    def held(self, values) -> np.ndarray:
        """Une image manquée garde la valeur d'avant."""
        return np.asarray(values, float)[self._first][self._last]

    def between(self, values) -> np.ndarray:
        """Une image manquée est entre ses deux voisines."""
        return np.interp(self._grid, self._frame, np.asarray(values, float)[self._first])

    def surface(self, values) -> np.ndarray:
        """Où roule la voiture : nulle part dans un trou trop long, dont les passages ne doivent pas compter."""
        missed = np.diff(self._frame, append=self._frame[-1] + 1)[self._last] - 1
        inside = self._read < np.arange(len(self._grid))
        return np.where(inside & (missed > MISSED), NOWHERE, self.held(values))

    def lap(self, values, x: np.ndarray, length_m: float) -> np.ndarray:
        """Le numéro du tour. Dans un trou, il change là où la voiture passe la ligne."""
        lines = np.floor(x / length_m)
        return self.held(values) + lines - lines[self._read]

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
    """Une voiture du replay, à partir des valeurs relevées avec chaque image (`ReplayFrameNum`), dans n'importe quel ordre.
    Une image peut manquer ou revenir ; au-delà de `MISSED` d'affilée, la voiture n'est pas lue."""
    clock = _Clock(np.asarray(frame, int), np.asarray(t, float))
    x, surface = clock.progress(lap_pct, length_m), clock.surface(track_surface)
    return Seen(clock.t, x, clock.between(steering_deg), clock.held(gear), surface, np.isin(surface, PIT_SURFACES),
                clock.lap(lap, x, length_m), length_m)


MINE = ("SessionTime", "SessionTick", "LapDistPct", "Lap", "Speed", "ThrottleRaw", "Throttle", "Brake", "SteeringWheelAngle", "Gear",
        "LatAccel", "LongAccel", "Lat", "Lon", "Alt", "PlayerTrackSurface", "OnPitRoad", "VertAccel", "RPM", "VelocityX", "VelocityY")


def from_ibt(path: str | Path, session: int | None = None) -> Recording:
    """Un de mes enregistrements d'iRacing. Lu dans le .ibt lui-même : `telemetrie.json.gz` arrondit l'avancement à 4 cm,
    vingt fois plus que ce qu'un replay en montre. `session` : la séance à garder s'il en tient plusieurs, dont le temps repart
    chacune de zéro ; sans elle, la plus longue."""
    with Ibt(path) as f:
        raw = {name: np.array(values, float) for name, values in f.voies([n for n in (*MINE, "SessionNum") if f.a(n)]).items()}
        length_m = longueur_m(f.session)
    if len(number := raw.pop("SessionNum", np.empty(0))):
        each, count = np.unique(number, return_counts=True)
        raw = {name: values[number == (each[count.argmax()] if session is None else session)] for name, values in raw.items()}
    if not length_m or not len(raw["SessionTime"]):
        raise ValueError(f"{Path(path).name} : circuit ou données absents")
    frame = np.round(raw["SessionTick"] if "SessionTick" in raw else raw["SessionTime"] * RATE).astype(int)
    clock = _Clock(frame, raw["SessionTime"])
    x = clock.progress(raw["LapDistPct"], length_m)
    mine = Seen(clock.t, x, np.degrees(clock.between(raw["SteeringWheelAngle"])), clock.held(raw["Gear"]),
                clock.surface(raw["PlayerTrackSurface"]), clock.held(raw["OnPitRoad"]) > 0, clock.lap(raw["Lap"], x, length_m), length_m)
    ahead, left = (clock.between(raw[n]) if n in raw else None for n in ("VelocityX", "VelocityY"))
    pedal = "ThrottleRaw" if "ThrottleRaw" in raw else "Throttle"       # Throttle : ce que reçoit le moteur (telemetrie/extraction.py)
    return Recording(mine, *(clock.between(raw[n]) for n in ("Lat", "Lon", "Alt", "Speed", "LatAccel", "LongAccel", "Brake", pedal)),
                     *(clock.between(raw[n]) if n in raw else None for n in ("VertAccel", "RPM")),
                     None if ahead is None or left is None else np.arctan2(left, ahead))
