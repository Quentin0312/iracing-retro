"""Lecture d'une trace de course et calculs de base (distance, vitesse, tours).

Une trace est un fichier .jsonl ou .jsonl.gz au format de l'enregistreur
(voir docs/format-trace.md, lu par iretro.formats.trace) : une ligne d'en-tête, puis une ligne par
échantillon avec les tableaux CarIdx* de toutes les voitures. Le parcours du
replay en accéléré produira le même format.

Toute la suite travaille sur la « distance parcourue » de chaque voiture, en
tours depuis la ligne franchie au départ (2,25 = quart du troisième tour ; négative avant, y compris
pendant le tour de formation d'un départ lancé). Elle est
reconstruite à partir de CarIdxLapDistPct, plus fiable que CarIdxLap, qui
change parfois avec un léger retard sur le passage de la ligne.
"""
from __future__ import annotations

import bisect
import math
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from . import compat
from .circuit import track_length_m
from .formats.trace import read_raw  # noqa: F401  (lecture du fichier : iretro.formats)
from .track_state import TrackState

# Valeurs de CarIdxTrackSurface (irsdk_TrkLoc)
NOT_IN_WORLD, OFF_TRACK, IN_PIT_STALL, APPROACHING_PITS, ON_TRACK = -1, 0, 1, 2, 3
# Valeurs de SessionState
STATE_RACING, STATE_CHECKERED, STATE_COOLDOWN = 4, 5, 6

PROFILE_BINS = 100
USUAL_LAPS = 3          # au-dessous, la médiane des tours d'une voiture à un endroit peut être son accident
WET_CORNER = 3          # un virage ne perd pas plus que le cube de ce que perd le tour (au pire de nos circuits, par le calcul) :
                        # sans cette borne, un carambolage au premier virage mouillé passait pour l'effet de la pluie
MAX_BLINK_S = 5.0       # absence brève (déconnexion d'un instant) : la voiture a continué de rouler…
BLINK_SPEED = 2.0       # … si elle n'a pas avancé plus de deux fois plus vite qu'avant, sinon elle a été remorquée

GRID_PCT = 0.9          # une voiture vue pour la première fois après le départ est sur la grille au-delà, dans son premier tour avant
STANDING_GAP_S = 10.0   # trou du replay comblé au classement (vu jusqu'à 9,9 s au Red Bull Ring, course 4)
STEADY_S = 3.0          # une place reperdue ou reprise plus vite que cela n'a pas changé (`steady`)
TAPE_END_S = 1.0        # au bout du replay, la recherche d'incidents d'iRacing se pose sur la dernière image : pas un incident
IMAGES_PER_S = 60       # images du replay
JUMP_S = 0.1            # au-delà, un trou du replay ; en deçà, le jeu date parfois une image à 0,08 s près (15 courses)
JUMP_SEEN = 5           # relevés d'après le trou qui le confirment


class Reach:
    """Instant où une voiture a atteint chaque distance (distance maximale atteinte, interpolée) :
    la base de l'écart « au chrono » (`events.gaps.chrono_gap`). Seule implémentation du projet,
    pour la trace comme pour positions.json."""

    def __init__(self, t: list[float], dist: list[float | None]):
        self.t, self.d, best = [], [], float("-inf")
        for tk, dk in zip(t, dist):
            if dk is not None and dk > best:
                best = dk
                self.t.append(tk)
                self.d.append(dk)

    def time_at(self, target: float) -> float | None:
        """Dernier instant (interpolé) où la voiture a atteint la distance target ; None hors de ce
        qu'elle a parcouru."""
        i = bisect.bisect_left(self.d, target)
        if i == 0 or i >= len(self.d):
            return self.t[0] if i == 0 and self.d and self.d[0] == target else None
        d0, d1 = self.d[i - 1], self.d[i]
        return self.t[i - 1] + (self.t[i] - self.t[i - 1]) * (target - d0) / (d1 - d0)


def waiting_in_pits(t: list[float], dist: dict[int, list[float | None]], pit: dict[int, list], start_s: float) -> dict[int, float]:
    """Les voitures encore dans la voie des stands au feu vert, et l'instant où chacune en sort (infini si
    elle n'en sort jamais). Au Red Bull Ring, leur stand est après la ligne : sans cela, elles
    compteraient devant tout le peloton lancé jusqu'à ce qu'il passe à leur hauteur."""
    green = next((k for k, x in enumerate(t) if x >= start_s), None)
    if green is None:
        return {}
    out = {}
    for c, d in dist.items():
        p = pit.get(c) or []
        if green < min(len(p), len(d)) and p[green] and d[green] is not None:
            out[c] = next((t[k] for k in range(green, min(len(p), len(d))) if d[k] is not None and not p[k]), float("inf"))
    return out


def without_blinks(t: list[float], dist: list[float | None]) -> list[float | None]:
    """La distance d'une voiture, ses courtes absences comblées en ligne droite : le replay la perd de vue
    quelques secondes, puis elle réapparaît plus loin. Figée entre-temps, elle se ferait « doubler » par
    ceux qui la suivent. Une voiture remorquée, qui recule ou avance bien plus vite qu'elle ne roulait,
    garde son trou."""
    out, last = list(dist), None
    for k, x in enumerate(dist):
        if x is None:
            continue
        if last is not None and k - last > 1:
            before = next((j for j in range(last - 1, -1, -1) if dist[j] is not None and t[last] - t[j] >= 0.5), None)
            dt = t[k] - t[last]
            if before is not None and dt <= STANDING_GAP_S:
                speed = (dist[last] - dist[before]) / (t[last] - t[before])
                if 0 <= x - dist[last] <= BLINK_SPEED * speed * dt:
                    for j in range(last + 1, k):
                        out[j] = dist[last] + (x - dist[last]) * (t[j] - t[last]) / dt
        last = k
    return out


def _first_past(t: list[float], dist: list[float | None], line: float, after: int) -> float | None:
    """Instant où une voiture passe `line` après l'échantillon `after` : interpolé, ou sa réapparition si elle était absente."""
    k = next((k for k in range(after + 1, len(dist)) if dist[k] is not None and dist[k] >= line), None)
    if k is None or dist[k - 1] is None:
        return None if k is None else t[k]
    return t[k - 1] + (t[k] - t[k - 1]) * (line - dist[k - 1]) / (dist[k] - dist[k - 1])


class Standing:
    """Classement en course à chaque échantillon : seule définition de la place du projet, pour la
    trace comme pour positions.json.

    Une voiture qui a pris le damier (`finish_s`) garde sa distance à la ligne et son heure de
    passage : ni son tour de rentrée ni sa sortie de la session ne changent plus la place de
    personne. À distance égale à la ligne, la première passée est devant ; une voiture à un tour
    reste derrière même si elle est passée avant. Une voiture qui disparaît sans avoir fini
    (abandon, déconnexion) garde la dernière distance relevée : on ne gagne sa place qu'en la
    dépassant, comme au classement d'iRacing. Une voiture absente quand elle passe le damier est arrivée dès
    qu'elle reparaît après la ligne : son tour de rentrée la mettrait devant tout le monde. Une voiture qui part
    des stands (`waiting` : `waiting_in_pits`) est derrière toutes les autres, et voisine de personne, jusqu'à sa
    sortie. Les courtes absences d'une voiture qui roule sont comblées (`without_blinks`)."""

    def __init__(self, t: list[float], dist: dict[int, list[float | None]], finish_s: dict[int, float],
                 waiting: dict[int, float] | None = None):
        dist = {c: without_blinks(t, d) for c, d in dist.items()}
        self.t, self.dist, self.waiting = t, dist, waiting or {}
        self.finish_s: dict[int, float] = {}
        self._line: dict[int, float] = {}                  # distance (tours entiers) à l'arrivée
        self._held: dict[int, list[float | None]] = {}     # dernière distance relevée
        won_s = min(finish_s.values(), default=None)        # arrivée du premier
        won = -1 if won_s is None else bisect.bisect_right(t, won_s) - 1
        for c, d in dist.items():
            last, held = None, []
            for x in d:
                last = x if x is not None else last
                held.append(last)
            self._held[c] = held
            end = finish_s.get(c)
            if end is None and won >= 0 and held[won] is not None:   # passage du damier pas vu
                line = math.floor(held[won]) + 1.0
                passed = _first_past(t, d, line, won)
                if passed is not None and passed < won_s:   # passée juste avant le premier : encore un tour
                    line += 1.0
                    passed = _first_past(t, d, line, won)
                if passed is not None:
                    self.finish_s[c], self._line[c] = passed, line
                continue
            near = min((k for k in range(len(d)) if d[k] is not None), key=lambda k: abs(t[k] - end), default=None) \
                if end is not None else None
            if near is not None:
                self.finish_s[c], self._line[c] = end, float(round(d[near]))

    def finished(self, car: int, k: int) -> bool:
        return car in self.finish_s and self.t[k] >= self.finish_s[car]

    def distance(self, car: int, k: int) -> float | None:
        """Distance qui compte pour le classement ; None si la voiture n'a pas encore été vue."""
        if self.finished(car, k):
            return self._line[car]
        return self._held[car][k] if k < len(self._held[car]) else None

    def clock(self, car: int, k: int) -> float:
        """Instant auquel la voiture était à `distance` : son arrivée une fois le damier pris."""
        return self.finish_s[car] if self.finished(car, k) else self.t[k]

    def lap(self, car: int, k: int) -> int | None:
        """Tour en cours ; une fois arrivée, le dernier tour bouclé."""
        d = self.distance(car, k)
        if d is None:
            return None
        return int(d) if self.finished(car, k) else int(d) + 1 if d >= 0 else 1

    def _waits(self, car: int, k: int) -> bool:
        return self.t[k] < self.waiting.get(car, float("-inf"))

    def _key(self, car: int, k: int) -> tuple[bool, float, float] | None:
        d = self.distance(car, k)
        return None if d is None else (not self._waits(car, k), d, -self.finish_s[car] if self.finished(car, k) else float("-inf"))

    def _present(self, car: int, k: int) -> bool:
        return self.finished(car, k) or (k < len(self.dist[car]) and self.dist[car][k] is not None)

    def position(self, car: int, k: int) -> int | None:
        """Place de la voiture ; None si elle est absente sans avoir fini."""
        mine = self._key(car, k)
        if mine is None or not self._present(car, k):
            return None
        return 1 + sum(1 for c in self.dist if c != car and (self._key(c, k) or mine) > mine)

    def neighbours(self, car: int, k: int) -> tuple[int | None, int | None]:
        """Voitures juste devant et juste derrière au classement, sans celles qui ont quitté la course."""
        mine = self._key(car, k)
        if mine is None or self._waits(car, k):
            return None, None
        keys = {c: self._key(c, k) for c in self.dist if c != car and self._present(c, k) and not self._waits(c, k)}
        return (min((c for c, x in keys.items() if x > mine), key=keys.get, default=None),
                max((c for c, x in keys.items() if x < mine), key=keys.get, default=None))


def steady(t: list[float], places: list[int | None]) -> list[int]:
    """L'instant dont la place se montre, pour chaque instant : le dernier dont la place n'est pas défaite en moins de
    `STEADY_S`. Deux voitures collées s'échangent la place d'une image à l'autre : perdue puis reprise (ou gagnée puis
    reperdue) dans ce délai, elle n'a pas changé. Une place qui continue de descendre ou de monter se montre aussitôt."""
    out: list[int] = []
    shown = None
    for k, place in enumerate(places):
        if place is not None:
            before = place if shown is None else places[shown]
            soon = places[k:bisect.bisect_left(t, t[k] + STEADY_S, k)] if place != before else []
            if not any(p is not None and (p <= before if place > before else p >= before) for p in soon):
                shown = k
        out.append(k if place is None else shown)
    return out


@dataclass
class Trace:
    t: list[float]
    player: int
    cars: list[int]
    dist: dict[int, list[float | None]]
    surface: dict[int, list[int | None]]
    pit: dict[int, list[bool]]
    state: list[int | None]
    drivers: dict[int, dict] = field(default_factory=dict)
    cameras: list[dict] = field(default_factory=list)
    markers: list[tuple[float, int | None]] = field(default_factory=list)
    incident_count: list[int | None] = field(default_factory=list)
    session_num: int | None = None
    results: dict[int, dict] = field(default_factory=dict)  # ResultsPositions officiels de la course, par voiture
    qualifying: dict[int, int] = field(default_factory=dict)  # place en qualification, par voiture ; vide si inconnue
    iracing: dict = field(default_factory=dict)  # version d'iRacing qui a produit la trace (compat.iracing_info)
    # course au temps (SessionLaps « unlimited ») : True, au nombre de tours : False, inconnu : None
    timed_race: bool | None = None
    subsession_id: int | None = None  # WeekendInfo.SubSessionID : rapproche les résultats officiels d'iRacing
    lap_length_m: float | None = None  # WeekendInfo.TrackLength, en mètres ; None si le replay ne la donne pas
    recorder: int | None = None  # voiture de celui qui a enregistré le replay (`player`, sauf vu par `iretro.spectator`)
    time_jumps: list[dict] = field(default_factory=list)  # les trous du replay (`find_time_jumps`) : une vidéo ne les montre pas
    # l'état de la piste tout au long de la course (`follow`) ; en attendant, toujours le même
    track: TrackState = field(default_factory=lambda: TrackState([]), repr=False, compare=False)
    _speed: dict[int, list[float | None]] = field(default_factory=dict, repr=False)
    _profile: dict[tuple[int, float], list[float]] = field(default_factory=dict, repr=False)
    _laps: dict[tuple[int, bool], list[list[tuple[float, float]]]] = field(default_factory=dict, repr=False)
    _speeds_on: dict[tuple[int, float], list[float | None]] = field(default_factory=dict, repr=False)
    _changes: dict[tuple, list[float]] = field(default_factory=dict, repr=False)
    _reach: dict[tuple[int, bool], Reach] = field(default_factory=dict, repr=False)
    _path: dict[int, list[float | None]] = field(default_factory=dict, repr=False)

    # ---------- accès simples ----------
    def __len__(self) -> int:
        return len(self.t)

    def index_at(self, time_s: float) -> int:
        """Indice de l'échantillon le plus proche de time_s."""
        i = bisect.bisect_left(self.t, time_s)
        if i <= 0:
            return 0
        if i >= len(self.t):
            return len(self.t) - 1
        return i if self.t[i] - time_s < time_s - self.t[i - 1] else i - 1

    def valid(self, car: int, k: int) -> bool:
        return self.dist[car][k] is not None

    def on_track(self, car: int, k: int, filled: bool = False) -> bool:
        """La voiture roule en piste (ni au stand, ni absente) ; `filled` : même perdue de vue un instant (`path`)."""
        return (self.path(car) if filled else self.dist[car])[k] is not None and not self.pit[car][k]

    def path(self, car: int) -> list[float | None]:
        """Où est la voiture, vue de la mienne : sa distance et, perdue de vue un instant en piste (`without_blinks`), sa
        distance à ma voiture passée en ligne droite de celle d'avant à celle d'après. Une connexion instable fait
        clignoter une voiture qui n'a pas cessé de rouler. Deux voitures proches freinent aux mêmes endroits : après
        3 s d'absence, l'erreur sur leur écart est de 0,7 m, contre 2,3 m si la voiture avance en ligne droite."""
        if car not in self._path:
            self._path[car] = self._filled(car) if None in self.dist[car] else self.dist[car]
        return self._path[car]

    def _filled(self, car: int) -> list[float | None]:
        d, pit, t = self.dist[car], self.pit[car], self.t
        out, last = without_blinks(t, d), None
        mine = out if car == self.player else self.path(self.player)
        for k, x in enumerate(d):
            if x is None:
                continue
            if last is not None and k - last > 1:
                if pit[last] or pit[k]:   # perdue de vue au stand
                    out[last + 1:k] = [None] * (k - last - 1)
                elif car != self.player and None not in out[last:k] and None not in mine[last:k + 1]:
                    lead, change = d[last] - mine[last], (x - mine[k]) - (d[last] - mine[last])
                    for j in range(last + 1, k):
                        out[j] = mine[j] + lead + change * (t[j] - t[last]) / (t[k] - t[last])
            last = k
        return out

    def left_s(self, car: int) -> float | None:
        """Instant où la voiture disparaît pour ne plus revenir (abandon, retour au garage) ; None si elle est
        encore là à la fin de la trace. Une absence suivie d'un retour (remorquage, déconnexion) ne compte pas."""
        last = next((k for k in range(len(self.t) - 1, -1, -1) if self.dist[car][k] is not None), None)
        return None if last is None or last == len(self.t) - 1 else self.t[last]

    def parked_s(self, car: int) -> float | None:
        """Instant où la voiture s'arrête à son stand pour ne plus en bouger ; None si sa dernière position
        n'est pas à son stand, ou si elle ne l'a jamais quitté. La suite de la trace est connue : un arrêt suivi d'un départ, aussi long que
        soit la réparation, ne compte jamais. Jugé sur la place à son stand, pas sur la distance : iRacing
        peut compter un tour à une voiture remorquée qui n'a pas bougé (Red Bull Ring, 24/12)."""
        seen = [k for k in range(len(self.t)) if self.dist[car][k] is not None]
        away = next((i for i in range(len(seen) - 1, -1, -1) if self.surface[car][seen[i]] != IN_PIT_STALL), None)
        return None if away is None or away == len(seen) - 1 else self.t[seen[away + 1]]

    def retired_s(self, car: int) -> float | None:
        """Instant où la voiture n'a plus rien à montrer : arrêtée à son stand pour de bon, ou disparue."""
        parked = self.parked_s(car)
        return self.left_s(car) if parked is None else parked

    def name(self, car: int) -> str:
        d = self.drivers.get(car, {})
        return d.get("UserName") or f"voiture {car}"

    def number(self, car: int) -> str | None:
        n = self.drivers.get(car, {}).get("CarNumber")
        return str(n) if n is not None else None

    # ---------- vitesse et profil ----------
    def speed(self, car: int) -> list[float | None]:
        """Vitesse en tours par seconde, lissée sur environ une seconde."""
        if car in self._speed:
            return self._speed[car]
        d, t = self.dist[car], self.t
        n = len(t)
        out: list[float | None] = [None] * n
        half = 0.5
        for k in range(n):
            if d[k] is None:
                continue
            lo = hi = k
            while lo > 0 and d[lo - 1] is not None and t[lo - 1] >= t[k] - half:
                lo -= 1
            while hi + 1 < n and d[hi + 1] is not None and t[hi + 1] <= t[k] + half:
                hi += 1
            if lo == hi:  # échantillonnage trop lâche : on prend les voisins directs
                lo = k - 1 if k > 0 and d[k - 1] is not None else k
                hi = k + 1 if k + 1 < n and d[k + 1] is not None else k
            if hi > lo and t[hi] > t[lo]:
                out[k] = (d[hi] - d[lo]) / (t[hi] - t[lo])
        self._speed[car] = out
        return out

    def profile(self, car: int, pace: float = 1.0) -> list[float]:
        """Vitesse habituelle de la voiture selon la position sur le tour : la médiane de ses tours, hors premier
        tour et stand, qui sert de référence pour repérer un ralentissement. Un tour compte une fois par endroit :
        arrêtée là où elle a été accrochée, la voiture y laisse des dizaines de relevés contre un seul pour un
        passage normal, et l'arrêt passait pour sa vitesse habituelle.

        Là où elle a moins de USUAL_LAPS tours, celle des autres voitures de sa classe : sortie au premier tour, elle
        n'avait aucune référence ; au deuxième ou au troisième, c'était son accident. Dans une course monotype, c'est la
        même à 2 % près : sur 163 voitures, elle retrouve 288 ralentissements sur 289 (28/12).

        `pace` : l'état de la piste (`_pace`) ; chaque tour y est d'abord ramené (`_change`)."""
        if (car, pace) not in self._profile:
            own = [statistics.median(laps) if len(laps) >= USUAL_LAPS else None for laps in self._laps_on(car, False, pace)]
            if None in own:
                own = [x or y for x, y in zip(own, self._class_profile(car, pace))]
            self._profile[car, pace] = own
        return self._profile[car, pace]

    def _laps_on(self, car: int, first_lap: bool, pace: float) -> list[list[float]]:
        """Les vitesses de `_lap_speeds`, ramenées à une piste dans cet état."""
        return [[v * self._change(car, pace, was)[i] for v, was in laps] for i, laps in enumerate(self._lap_speeds(car, first_lap))]

    def _lap_speeds(self, car: int, first_lap: bool) -> list[list[tuple[float, float]]]:
        """Vitesse médiane de la voiture à chaque endroit, tour par tour, et l'état de la piste alors (`_pace`) ; hors stand
        et avant le damier : au premier tour (`first_lap`), ou à tous les suivants."""
        if (car, first_lap) in self._laps:
            return self._laps[car, first_lap]
        v = self.speed(car)
        bins: list[dict[int, list[int]]] = [{} for _ in range(PROFILE_BINS)]
        for k, dk in enumerate(self.dist[car]):
            if dk is None or dk < 0 or (dk < 1.0) != first_lap or self.pit[car][k] or v[k] is None or v[k] <= 0:
                continue
            if self.state and self.state[k] is not None and self.state[k] >= STATE_CHECKERED:
                continue
            bins[int((dk % 1.0) * PROFILE_BINS) % PROFILE_BINS].setdefault(int(dk), []).append(k)
        out = self._laps[car, first_lap] = [[(statistics.median(v[k] for k in ks), self._pace(ks[0])) for ks in b.values()] for b in bins]
        return out

    def _class_of(self, car: int):
        return self.drivers.get(car, {}).get("CarClassID")

    def _class_profile(self, car: int, pace: float) -> list[float]:
        """Vitesse à chaque endroit des autres voitures de sa classe : la médiane de leurs médianes. Là où moins de
        USUAL_LAPS d'entre elles ont fait un deuxième tour, celle de tous les tours connus, un par un, le premier et
        les siens compris : une seule autre voiture peut y avoir eu un accident. À défaut, celle des endroits voisins."""
        others = [c for c in self.cars if c != car and self._class_of(c) == self._class_of(car)]
        later = [self._laps_on(c, False, pace) for c in others]
        every = [self._laps_on(c, first_lap, pace) for c in (*others, car) for first_lap in (True, False)]
        out: list[float | None] = []
        for i in range(PROFILE_BINS):
            here = [statistics.median(laps[i]) for laps in later if laps[i]]
            if len(here) < USUAL_LAPS:
                here = [x for laps in every for x in laps[i]]
            out.append(statistics.median(here) if here else None)
        overall = statistics.median([x for x in out if x] or [0.0])
        near = [[x for j in range(-5, 6) if (x := out[(i + j) % PROFILE_BINS])] for i in range(PROFILE_BINS)]
        return [x or (statistics.median(xs) if xs else overall) for x, xs in zip(out, near)]

    def follow(self, track: TrackState) -> None:
        """L'état de la piste au fil de la course (`events.track`) : la vitesse habituelle en tient compte."""
        self.track = track
        self._profile, self._laps, self._speeds_on, self._changes = {}, {}, {}, {}   # calculées sur la piste d'avant

    def expected_speed(self, car: int, k: int) -> float | None:
        """Vitesse habituelle de la voiture là où elle est, sur la piste du moment (`profile`)."""
        dk = self.dist[car][k]
        if dk is None:
            return None
        return self.profile(car, self._pace(k))[int((dk % 1.0) * PROFILE_BINS) % PROFILE_BINS]

    def _pace(self, k: int) -> float:
        """L'état de la piste à cet échantillon : le rythme du peloton (`TrackState.pace_at`), au centième."""
        return round(self.track.pace_at(self.t[k]), 2)

    def _change(self, car: int, now: float, then: float) -> list[float]:
        """Ce que devient à chaque endroit, sur une piste dans l'état `now`, une vitesse atteinte dans l'état `then` : ce qu'y
        ont perdu ou gagné les voitures de sa classe qui ont roulé dans les deux, car la pluie ralentit bien plus un virage
        qu'une ligne droite. Où moins de USUAL_LAPS d'entre elles le disent : toutes les voitures, puis le rythme du peloton."""
        key = (self._class_of(car), now, then)
        if key not in self._changes:
            speeds = {c: (self._speed_on(c, now), self._speed_on(c, then)) for c in self.cars}
            peers = [c for c in self.cars if self._class_of(c) == key[0]]
            lap = then / now
            low, high = sorted((1.0, lap ** WET_CORNER))

            def seen(cars: list[int], i: int) -> list[float]:
                return [a / b for c in cars if (a := speeds[c][0][i]) and (b := speeds[c][1][i])]

            out = self._changes[key] = []
            for i in range(PROFILE_BINS):
                ratios = seen(peers, i)
                if len(ratios) < USUAL_LAPS:
                    ratios = seen(self.cars, i)
                out.append(min(high, max(low, statistics.median(ratios) if len(ratios) >= USUAL_LAPS else lap)))
        return self._changes[key]

    def _speed_on(self, car: int, pace: float) -> list[float | None]:
        """Vitesse médiane de la voiture à chaque endroit, sur une piste dans cet état ; None où elle n'y a pas roulé."""
        if (car, pace) not in self._speeds_on:
            same = [[v for v, was in laps if self.track.same(pace, was)] for laps in self._lap_speeds(car, False)]
            self._speeds_on[car, pace] = [statistics.median(vs) if vs else None for vs in same]
        return self._speeds_on[car, pace]

    def time_at_dist(self, car: int, target: float) -> float | None:
        """Dernier instant (interpolé) où la voiture a atteint la distance target (`Reach`)."""
        return self.reach(car).time_at(target)

    def reach(self, car: int, filled: bool = False) -> Reach:
        """Quand la voiture a atteint chaque distance, d'après ses relevés ou, `filled`, d'après son chemin (`path`)."""
        if (car, filled) not in self._reach:
            self._reach[car, filled] = Reach(self.t, self.path(car) if filled else self.dist[car])
        return self._reach[car, filled]

    # ---------- absences brèves ----------
    def _blinked(self, car: int, a: int, b: int) -> bool:
        """Absente entre les échantillons a et b, la voiture a-t-elle continué de rouler ?"""
        d, dt = self.dist[car], self.t[b] - self.t[a]
        return (dt < MAX_BLINK_S and self.surface[car][b] != IN_PIT_STALL
                and d[b] - d[a] <= BLINK_SPEED * (self.speed(car)[a] or 0.0) * dt)

    def driven(self, car: int, k: int) -> float | None:
        """Distance de la voiture à l'échantillon k, interpolée pendant une absence brève ; None si elle
        est vraiment absente."""
        d, t = self.dist[car], self.t
        if d[k] is not None:
            return d[k]
        a = next((i for i in range(k, -1, -1) if d[i] is not None), None)
        b = next((i for i in range(k, len(d)) if d[i] is not None), None)
        if a is None or b is None or not self._blinked(car, a, b):
            return None
        return d[a] + (d[b] - d[a]) * (t[k] - t[a]) / (t[b] - t[a])

    # ---------- tours ----------
    def crossing_time(self, car: int, target: float, after_s: float = float("-inf")) -> float | None:
        """Instant (interpolé) où la voiture atteint la distance target, y compris pendant une absence
        brève : une voiture qui clignotait sur la ligne d'arrivée n'avait pas d'heure de damier."""
        d, t = self.dist[car], self.t
        prev = None
        for k in range(len(t)):
            if d[k] is None:
                continue
            if prev is not None and prev < k - 1 and not self._blinked(car, prev, k):
                prev = None
            if prev is not None and t[k] >= after_s and d[prev] < target <= d[k]:
                span = d[k] - d[prev]
                return t[prev] + (t[k] - t[prev]) * ((target - d[prev]) / span if span else 0)
            prev = k
        return None

    def lap_times(self, car: int) -> list[tuple[int, float, float, float]]:
        """Tours complets : (numéro, début, fin, durée). Tours avec passage au
        stand exclus."""
        d = [x for x in self.dist[car] if x is not None]
        if not d:
            return []
        last = int(max(d))
        cross = {}
        for n in range(1, last + 1):
            ct = self.crossing_time(car, float(n))
            if ct is not None:
                cross[n] = ct
        laps = []
        for n in range(1, last):
            if n in cross and n + 1 in cross:
                t0, t1 = cross[n], cross[n + 1]
                k0, k1 = self.index_at(t0), self.index_at(t1)
                if any(self.pit[car][k] for k in range(k0, k1 + 1)):
                    continue
                laps.append((n + 1, t0, t1, t1 - t0))
        return laps


# ---------- chargement ----------

def _laps_completed(row: dict, car: int) -> int | None:
    """Tours bouclés selon iRacing (CarIdxLapCompleted, à défaut CarIdxLap - 1)."""
    for name, shift in (("CarIdxLapCompleted", 0), ("CarIdxLap", 1)):
        arr = row.get(name)
        v = compat.to_int(arr[car]) if isinstance(arr, (list, tuple)) and car < len(arr) else None
        if v is not None:
            return v - shift
    return None


def _race_session_num(session: dict | None) -> int | None:
    for s in compat.as_list(compat.get(session, "SessionInfo", "Sessions")):
        if isinstance(s, dict) and str(s.get("SessionType", "")).lower() == "race":
            return s.get("SessionNum")
    return None


def without_race(session: dict | None) -> bool:
    """Séance sans course (essais libres, qualification seule, essai hors ligne) : toutes ses sessions sont
    connues et aucune n'est une course. Des infos de session absentes ou abîmées ne permettent pas de le dire."""
    types = [compat.as_dict(s).get("SessionType") for s in compat.as_list(compat.get(session, "SessionInfo", "Sessions"))]
    return bool(types) and all(isinstance(t, str) and t.strip() for t in types) and _race_session_num(session) is None


def _qualifying(session: dict | None) -> dict[int, int]:
    """Place de chaque voiture en qualification, d'après la session de qualification du replay."""
    for s in compat.as_list(compat.get(session, "SessionInfo", "Sessions")):
        if isinstance(s, dict) and "qualify" in str(s.get("SessionType", "")).lower():
            rows = [r for r in compat.as_list(s.get("ResultsPositions")) if isinstance(r, dict)]
            return {car: place for r in rows
                    if (car := compat.to_int(r.get("CarIdx"))) is not None and (place := compat.to_int(r.get("Position")))}
    return {}


def session_drivers(session: dict | None) -> dict[int, dict]:
    out = {}
    for d in compat.as_list(compat.get(session, "DriverInfo", "Drivers")):
        if isinstance(d, dict) and compat.to_int(d.get("CarIdx")) is not None:
            out[compat.to_int(d["CarIdx"])] = d
    return out


def race_drivers(session: dict | None) -> dict[int, dict]:
    """Les pilotes en course : ni la voiture de sécurité, ni les spectateurs."""
    return {c: d for c, d in session_drivers(session).items() if not (d.get("CarIsPaceCar") or d.get("IsSpectator"))}


class SpectatorReplay(ValueError):
    """Celui qui a enregistré le replay n'y roule pas (spectateur, ou revenu dans sa course seulement pour la
    regarder) : la course à raconter est celle d'un autre pilote."""


class NoRaceReplay(ValueError):
    """Le replay est celui d'une séance sans course (essais libres…), ou s'arrête avant son départ : il n'y a pas de
    course à raconter."""


def load(path: str | Path) -> Trace:
    header, rows, markers = read_raw(path)
    return from_rows(header, rows, markers)


def race_rows(header: dict, rows: list[dict]) -> list[dict]:
    """Échantillons de la session de course, datés et triés par temps de session.
    Un échantillon sans temps lisible est écarté."""
    session = compat.as_dict(header.get("session"))
    for r in rows:  # la dernière version des infos de session est la plus complète
        if isinstance(r.get("session"), dict):
            session = r["session"]
    race_num = _race_session_num(session)
    if race_num is not None and any("SessionNum" in r for r in rows):
        rows = [r for r in rows if r.get("SessionNum") == race_num]
    out = []
    for r in rows:
        t = compat.to_float(r.get("SessionTime"))
        if t is not None:
            r["SessionTime"] = t
            out.append(r)
    out.sort(key=lambda r: r["SessionTime"])
    return out


def green_index(state: list[int | None]) -> int | None:
    """Indice du feu vert : premier échantillon où la session passe en course, comparé au dernier état connu ; None
    si l'état manque, ou si le replay commence après le départ."""
    before = None
    for k, now in enumerate(state):
        if now == STATE_RACING and before is not None and before < STATE_RACING:
            return k
        before = now if now is not None else before
    return None


def find_time_jumps(t: list[float], images: list[int | None]) -> list[dict]:
    """Les trous du replay, `{"from_s", "to_s"}` : le jeu s'est figé pendant la course et n'a rien enregistré, l'heure de
    session saute de `from_s` à `to_s` d'une image à la suivante. Partout ailleurs, l'heure et le numéro de l'image avancent
    ensemble ; sinon ces numéros ne disent rien, et la liste est vide. L'instant du trou est connu à un relevé près
    (0,13 s en x16), sa durée à l'image près."""
    seen = [(x, i) for x, i in zip(t, images) if i is not None]
    paces = [(b - a) / (j - i) for (a, i), (b, j) in zip(seen, seen[min(30, len(seen) - 1):]) if j > i]
    if not paces or not 0.9 < statistics.median(paces) * IMAGES_PER_S < 1.1:
        return []
    late = [x - i / IMAGES_PER_S for x, i in seen]
    cuts, level = [0], statistics.median(late[:JUMP_SEEN])
    for k in range(1, len(late) - JUMP_SEEN + 1):
        if abs(late[k] - level) > JUMP_S and abs((after := statistics.median(late[k:k + JUMP_SEEN])) - level) > JUMP_S:
            cuts.append(k)
            level = after
    levels = [statistics.median(late[a:b]) for a, b in zip(cuts, [*cuts[1:], len(late)])]
    out = []
    for k, before, after in zip(cuts[1:], levels, levels[1:]):
        if (skipped := after - before) > 0:
            start = (seen[k - 1][0] + seen[k][0] - skipped) / 2
            out.append({"from_s": round(start, 3), "to_s": round(start + skipped, 3)})
    return out


def _remove_formation_laps(dist: dict[int, list[float | None]], pit: dict[int, list[bool]], green: int) -> None:
    """Compte les distances depuis la ligne franchie au départ. Départ lancé : au feu vert, le peloton a
    bouclé son tour de formation à un cheveu près (0,98 à 1,01 tour, vu au Red Bull Ring), et ce tour ne
    compte pas, pour toutes les voitures qui l'ont fait, même celle qui traîne loin derrière. N'y ont pas
    pris part : une voiture restée au stand et une voiture pas encore vue. Le compteur d'iRacing ne permet
    pas de le voir : selon les replays, il est décalé d'un."""
    seen = {}   # dernier échantillon de chaque voiture au feu vert
    for c, d in dist.items():
        k = next((k for k in range(green, -1, -1) if d[k] is not None), None)
        if k is not None:
            seen[c] = k
    formation = round(statistics.median(dist[c][k] for c, k in seen.items())) if seen else 0
    if formation <= 0:
        return
    for c, k in seen.items():
        at_green = dist[c][k]
        if at_green >= 0.5 or (at_green > 0 and not pit[c][k]):
            dist[c] = [None if d is None else d - formation for d in dist[c]]


def from_rows(header: dict, rows: list[dict], markers=None) -> Trace:
    session = compat.as_dict(header.get("session"))
    for r in rows:  # la dernière version des infos de session est la plus complète
        if isinstance(r.get("session"), dict):
            session = r["session"]
    race_num = _race_session_num(session)
    if without_race(session):
        raise NoRaceReplay("replay d'une séance sans course")
    rows = race_rows(header, rows)
    if not rows:
        raise ValueError("trace vide : aucun échantillon de course")
    state = [compat.to_int(r.get("SessionState")) for r in rows]
    known = [x for x in state if x is not None]
    if known and max(known) < STATE_RACING:
        raise NoRaceReplay("le replay s'arrête avant le départ de la course")
    green = green_index(state)
    started = green if green is not None else 0 if known else len(rows)   # premier relevé, la course partie

    drivers = session_drivers(session)
    player = compat.to_int(compat.get(header, "player", "car_idx"))
    recorder = compat.to_int(compat.get(session, "DriverInfo", "DriverCarIdx"))
    if player is None:
        player = recorder
    if player is None and not drivers:
        raise ValueError("voiture du joueur inconnue (header.player.car_idx)")

    ncar = max(len(compat.as_list(r.get("CarIdxLapDistPct"))) for r in rows)
    excluded = drivers.keys() - race_drivers(session).keys()
    t = [float(r["SessionTime"]) for r in rows]

    def col(r, name, i):
        arr = r.get(name)
        return arr[i] if isinstance(arr, (list, tuple)) and i < len(arr) else None

    def num(r, name, i):
        return compat.to_float(col(r, name, i))

    def whole(r, name, i):
        return compat.to_int(col(r, name, i))

    dist, surface, pit = {}, {}, {}
    for c in range(ncar):
        if c in excluded:
            continue
        dc, sc, pc = [], [], []
        prev_d = prev_p = prev_t = None
        # écart (en tours entiers) entre notre distance et le compteur d'iRacing,
        # relevé loin de la ligne (le compteur y change avec un léger retard)
        lap_offset = None
        reached = float("-inf")  # le plus loin que la voiture soit allée
        prev_lapc = None
        last_d = None  # dernière distance connue, gardée pendant une absence
        for k, r in enumerate(rows):
            pct = num(r, "CarIdxLapDistPct", c)
            surf = whole(r, "CarIdxTrackSurface", c)
            on_pit = bool(col(r, "CarIdxOnPitRoad", c)) or surf in (IN_PIT_STALL, APPROACHING_PITS)
            ok = pct is not None and pct >= 0 and surf != NOT_IN_WORLD
            if not ok:
                dc.append(None)
                prev_d = None
            else:
                if prev_d is not None and t[k] - prev_t < MAX_BLINK_S:
                    delta = pct - prev_p
                    if delta < -0.5:
                        delta += 1.0
                    elif delta > 0.5:
                        delta -= 1.0
                    d = prev_d + delta
                else:  # premier point valide ou retour après absence : on se recale sur le compteur de tours
                    lapc = _laps_completed(r, c)
                    if lap_offset is not None and lapc is not None and lapc >= 0:
                        # retour après une absence (déconnexion, remorquage au stand) : même
                        # correspondance qu'avant avec le compteur d'iRacing, sinon la voiture
                        # gagnerait un tour fantôme en réapparaissant
                        d = lapc + lap_offset + pct
                    elif (lapc or 0) <= 0 and last_d is not None:
                        # disparue un instant pendant le tour de formation, où le compteur ne dit rien :
                        # au plus près d'où elle était, sinon ce tour lui serait retiré deux fois
                        d = pct + round(last_d - pct)
                    elif (lapc or 0) <= 0 and pct > (GRID_PCT if k >= started else 0.5):
                        d = pct - 1.0  # sur la grille, juste avant la ligne
                    else:
                        d = max(lapc or 0, 0) + pct
                lapc = _laps_completed(r, c)
                # Remorquage qui fait passer la ligne : la voiture réapparaît dans son stand « en
                # arrière » sur le tour, puis iRacing lui compte ce tour alors qu'elle n'a pas bougé.
                # Le tour finit à cet instant ; l'échantillon d'avant est posé sur la ligne pour le dater.
                if surf == IN_PIT_STALL and prev_d is not None and abs(d - prev_d) < 0.001 \
                        and prev_lapc is not None and lapc == prev_lapc + 1 \
                        and d < reached < int(d + 1.0):
                    dc[-1] = int(d + 1.0) - 1e-6
                    d += 1.0
                dc.append(d)
                reached, prev_lapc = max(reached, d), lapc
                if lapc is not None and lapc >= 0 and 0.1 < pct < 0.9:
                    lap_offset = round(d - pct) - lapc
                prev_d, prev_p, prev_t = d, pct, t[k]
                last_d = d
            sc.append(surf)
            pc.append(on_pit)
        if any(x is not None for x in dc):
            dist[c], surface[c], pit[c] = dc, sc, pc

    if green is not None:
        _remove_formation_laps(dist, pit, green)

    drives = any(d is not None and s != IN_PIT_STALL for d, s in zip(dist.get(player, []), surface.get(player, [])))
    if not drives and drivers and (dist or player not in race_drivers(session)):
        raise SpectatorReplay("replay enregistré en spectateur : choisir le pilote à suivre "
                              "(python -m iretro.spectator)")
    if player not in dist:
        raise ValueError(f"aucune donnée pour la voiture du joueur ({player})")

    results, timed = {}, None
    session_num = race_num if race_num is not None else header.get("race_session_num")
    for sess in compat.as_list(compat.get(session, "SessionInfo", "Sessions")):
        if isinstance(sess, dict) and session_num is not None and sess.get("SessionNum") == session_num:
            laps = sess.get("SessionLaps")
            if laps is not None:
                timed = str(laps).strip().lower() == "unlimited"
            results = {compat.to_int(r["CarIdx"]): r for r in compat.as_list(sess.get("ResultsPositions"))
                       if isinstance(r, dict) and compat.to_int(r.get("CarIdx")) is not None}
    cameras = [g for g in compat.as_list(header.get("camera_groups")) if isinstance(g, dict)]
    markers = list(markers or []) + [(compat.to_float(m.get("SessionTime")), compat.to_int(m.get("CarIdx")))
                                     for m in compat.as_list(header.get("incident_markers"))
                                     if isinstance(m, dict) and compat.to_float(m.get("SessionTime")) is not None]
    return Trace(
        t=t, player=player, cars=sorted(dist), dist=dist, surface=surface, pit=pit,
        state=state, drivers=drivers, cameras=cameras,
        markers=sorted((m for m in markers if m[0] < t[-1] - TAPE_END_S), key=lambda m: m[0]),
        # compteur de celui qui a enregistré le replay : ne dit rien d'un autre pilote
        incident_count=[compat.to_int(r.get("PlayerCarMyIncidentCount")) if recorder in (None, player) else None
                        for r in rows],
        recorder=player if recorder is None else recorder,
        time_jumps=find_time_jumps(t, [compat.to_int(r.get("ReplayFrameNum")) for r in rows]),
        session_num=session_num,
        results=results, qualifying=_qualifying(session),
        iracing=compat.merge_info(header.get("iracing"), compat.iracing_info(session)),
        timed_race=timed,
        subsession_id=compat.to_int(compat.get(session, "WeekendInfo", "SubSessionID")),
        lap_length_m=track_length_m(compat.as_dict(compat.get(session, "WeekendInfo"))),
    )
