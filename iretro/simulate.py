"""Course simulée, pour tester la détection sans iRacing.

Chaque voiture suit la même piste ; son retard sur une voiture de référence
(en secondes) est décrit par des points clés, interpolés linéairement. La
vitesse varie le long du tour (virages, lignes droites) comme sur un vrai
circuit. On peut ajouter des sorties de piste, des passages au stand, des
absences (voiture retirée) et le petit décalage d'iRacing entre le passage de
la ligne et l'incrément de CarIdxLap.

Le résultat est une trace au même format que l'enregistreur.

Usage : python -m iretro.simulate sortie.jsonl.gz   (écrit le scénario de démonstration)
"""
from __future__ import annotations

import gzip
import json
import math
import sys
from dataclasses import dataclass, field


@dataclass
class Car:
    name: str
    number: str
    gaps: list[tuple[float, float]]                    # (temps de session, retard en s)
    off_track: list[tuple[float, float]] = field(default_factory=list)
    pit: list[tuple[float, float]] = field(default_factory=list)
    absent: list[tuple[float, float]] = field(default_factory=list)

    def gap(self, t: float) -> float:
        g = self.gaps
        if t <= g[0][0]:
            return g[0][1]
        for (t0, g0), (t1, g1) in zip(g, g[1:]):
            if t <= t1:
                return g0 + (g1 - g0) * (t - t0) / (t1 - t0)
        return g[-1][1]


@dataclass
class Scenario:
    cars: list[Car]
    player: int
    start_s: float = 30.0
    lap_s: float = 90.0
    laps: int = 10
    dt: float = 0.27            # lecture du replay en x16 à 60 Hz ≈ 0,27 s de course par échantillon
    end_after_s: float = 60.0   # durée enregistrée après le damier
    wobble: float = 0.4         # variation de vitesse le long du tour
    lap_lag_samples: int = 1    # retard de CarIdxLap sur le passage de la ligne
    cameras: list[str] = field(default_factory=lambda: [
        "Nose", "Gearbox", "Roll Bar", "LF Susp", "Cockpit", "Scenic", "TV1", "TV2", "TV3",
        "Pit Lane", "Blimp", "Chopper", "Chase", "Far Chase", "Rear Chase"])


def track_dist(s: float, lap_s: float, wobble: float) -> float:
    """Distance (en tours) atteinte après s secondes de roulage à rythme de référence."""
    x = s / lap_s
    return x - wobble * math.sin(2 * math.pi * x) / (2 * math.pi)


def _in(t, spans):
    return any(a <= t <= b for a, b in spans)


def generate(sc: Scenario) -> tuple[dict, list[dict]]:
    n = len(sc.cars)
    # Moment du damier : la voiture de tête atteint le nombre de tours
    leader_s = min(c.gap(sc.start_s + sc.laps * sc.lap_s) for c in sc.cars)
    checkered = sc.start_s + sc.laps * sc.lap_s + leader_s
    end = checkered + sc.end_after_s
    finish_dist: dict[int, float] = {}
    lap_hist: list[list[int]] = [[] for _ in range(n)]

    header = {
        "type": "header",
        "player": {"car_idx": sc.player},
        "camera_groups": [{"num": i + 1, "name": nm} for i, nm in enumerate(sc.cameras)],
        "session": {
            "SessionInfo": {"Sessions": [{"SessionNum": 0, "SessionType": "Race"}]},
            "DriverInfo": {"DriverCarIdx": sc.player, "Drivers": [
                {"CarIdx": i, "UserName": c.name, "CarNumber": c.number} for i, c in enumerate(sc.cars)]},
        },
    }
    rows = []
    t = 0.0
    while t <= end:
        pcts, laps, lapc, surf, onpit = [], [], [], [], []
        for i, c in enumerate(sc.cars):
            if _in(t, c.absent):
                pcts.append(-1.0); laps.append(-1); lapc.append(-1); surf.append(-1); onpit.append(False)
                lap_hist[i].append(-1)
                continue
            s = max(0.0, t - sc.start_s) - c.gap(max(t, sc.start_s)) if t >= sc.start_s else -c.gap(sc.start_s)
            d = track_dist(s, sc.lap_s, sc.wobble) if s >= 0 else s / sc.lap_s
            # après le damier, la voiture s'arrête un peu après la ligne (tour de décélération simplifié)
            if t > checkered:
                if i not in finish_dist:
                    finish_dist[i] = math.floor(d) + 1.0 if d != math.floor(d) else d
                d = min(d, finish_dist[i] + 0.05)
            lap_now = math.floor(d) + 1
            lap_hist[i].append(lap_now)
            lagged = lap_hist[i][-1 - sc.lap_lag_samples] if len(lap_hist[i]) > sc.lap_lag_samples else lap_now
            pcts.append(round(d - math.floor(d), 6))
            laps.append(lagged)
            lapc.append(lagged - 1)
            if _in(t, c.pit):
                surf.append(2); onpit.append(True)
            elif _in(t, c.off_track):
                surf.append(0); onpit.append(False)
            else:
                surf.append(3); onpit.append(False)
        if t < sc.start_s:
            state = 3
        elif t < checkered:
            state = 4
        elif t < checkered + 40:
            state = 5
        else:
            state = 6
        rows.append({"type": "s", "SessionTime": round(t, 3), "SessionNum": 0, "SessionState": state,
                     "CarIdxLapDistPct": pcts, "CarIdxLap": laps, "CarIdxLapCompleted": lapc,
                     "CarIdxTrackSurface": surf, "CarIdxOnPitRoad": onpit})
        t += sc.dt
    return header, rows


def write(path: str, header: dict, rows: list[dict], markers: list[dict] | None = None) -> None:
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "wt", encoding="utf-8") as f:
        f.write(json.dumps(header) + "\n")
        for m in markers or []:
            f.write(json.dumps({"type": "incident", **m}) + "\n")
        for r in rows:
            f.write(json.dumps(r, separators=(",", ":")) + "\n")


# ---------------------------------------------------------------- scénarios


def demo_scenario() -> Scenario:
    """Course de 10 tours, 10 voitures, je pars 5e (voiture 4).

    Événements prévus (temps de session, départ à 30 s, tour de 90 s) :
      - ~130 s  je dépasse Bruno (voiture 3)
      - ~330 s  je pars en tête-à-queue (4 s hors piste, ~6 s perdues) ;
                Emma (5) et Hugo (7) en profitent pour passer
      - 390-460 s je reviens sur Emma et je la repasse vers 460 s
      - ~560-645 s je suis Hugo de près
      - ~585 s  Carla (2), 1,5 s devant, part à la faute : je l'évite puis je la dépasse
      - ~645 s  Hugo rentre au stand juste devant moi : pas un dépassement
      - ~705 s  Félix (6), plus rapide, me dépasse proprement
      - dernier tour : je reviens sur Alice (1) et finis 0,2 s derrière
    """
    S = 30.0
    cars = [
        Car("Léo Leader", "1", [(S, 0.0), (1000, 0.0)]),
        Car("Alice Martin", "12", [(S, 0.5), (120, 0.8), (325, 1.5), (600, 8.0), (946, 16.0), (1000, 17.0)]),
        Car("Carla Rossi", "7", [(S, 1.0), (120, 1.2), (325, 2.8), (400, 7.0), (585, 10.2), (595, 30.0),
                                 (1000, 40.0)], off_track=[(586, 592)]),
        Car("Bruno Petit", "33", [(S, 1.5), (120, 2.3), (190, 4.6), (400, 20.0), (1000, 60.0)]),
        Car("Moi", "42", [(S, 2.0), (120, 2.6), (190, 3.0), (325, 4.0), (329, 4.0), (335, 10.0),
                          (400, 10.5), (470, 10.8), (560, 11.4), (700, 13.0), (720, 13.5), (946, 16.2),
                          (1000, 17.0)], off_track=[(330, 334)]),
        Car("Emma Durand", "5", [(S, 2.5), (120, 3.6), (325, 5.5), (340, 8.5), (400, 10.0), (470, 10.9),
                                 (480, 12.5), (1000, 30.0)]),
        Car("Félix Roy", "21", [(S, 3.0), (120, 5.0), (400, 20.0), (690, 14.0), (720, 12.8), (1000, 10.0)]),
        Car("Hugo Blanc", "8", [(S, 3.5), (120, 4.0), (325, 6.0), (340, 7.0), (600, 11.6), (645, 11.95),
                                (660, 40.0), (1000, 42.0)], pit=[(645, 680)]),
        Car("Inès Faure", "66", [(S, 4.0), (120, 8.0), (1000, 80.0)]),
        Car("Jules Noir", "99", [(S, 4.5), (120, 10.0), (1000, 95.0)]),
    ]
    return Scenario(cars=cars, player=4, start_s=S)


def clean_scenario() -> Scenario:
    """Course sans histoire : voitures espacées de 6 s, rythme identique."""
    S = 30.0
    cars = [Car(f"Pilote {i}", str(10 + i), [(S, 6.0 * i), (1000, 6.0 * i)]) for i in range(6)]
    return Scenario(cars=cars, player=2, start_s=S, laps=5)


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    path = argv[0] if argv else "course-simulee.jsonl.gz"
    header, rows = generate(demo_scenario())
    write(path, header, rows)
    print(f"Trace simulée écrite : {path} ({len(rows)} échantillons)")


if __name__ == "__main__":
    main()
