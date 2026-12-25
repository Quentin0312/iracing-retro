"""L'examen du moteur de techniques sur des voitures simulées (voiture_simulee.py) : la vérité vient de l'état vrai des pneus.

    python -m tests.examen_techniques atelier           les voitures qui servent à choisir la règle commune
    python -m tests.examen_techniques premier           celles du premier examen, passées depuis à l'atelier (deuxieme à sixieme : de même)
    python -m tests.examen_techniques examen            celles qui n'ont jamais servi à régler

Règles de comptage, fixées avant les résultats (24/12/2026) :
- geste **net**, qui doit être trouvé : l'essieu dépasse le sommet de son pneu pendant la durée minimale du geste, d'au moins 15 % au
  plus fort ;
- annonce **fausse** : l'essieu nommé n'a pas atteint 75 % de son sommet, ou c'est l'autre essieu qui l'a nettement dépassé ;
- entre les deux, zone grise : ni pour, ni contre.
"""
from __future__ import annotations

import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from . import voiture_simulee as sim

KINDS = ("understeer", "oversteer", "four_wheel_drift", "spin", "wheel_lock")
CLEAR, PASSED, CALM = 1.15, 1.0, 0.75


def _spans(test, t, a, b, min_s, gap_s=0.12):
    out = []
    for i in range(a, b):
        if test(i):
            if out and t[i] - t[out[-1][1]] <= gap_s + 0.02:
                out[-1][1] = i
            else:
                out.append([i, i])
    return [(i, j) for i, j in out if t[j] - t[i] >= min_s]


def clear_events(run: dict) -> list[tuple[str, int, int]]:
    """Les gestes nets de la course, d'après l'état vrai des pneus."""
    ch, tr = run["channels"], run["truth"]
    t, front, rear = ch["t"], tr["front"], tr["rear"]
    n = len(t)
    ok = [ch["speed_kmh"][i] >= 45 and ch["track_surface"][i] == 3 and abs(ch["lat_accel_g"][i]) > 0.4 for i in range(n)]
    out, taken = [], [False] * n

    def add(kind, a, b):
        out.append((kind, a, b))
        taken[a:b + 1] = [True] * (b + 1 - a)

    for a, b in _spans(lambda i: ok[i] and rear[i] >= PASSED, t, 0, n, 0.2):
        ahead = min(n, b + 90)
        if max(tr["beta"][a:ahead]) >= 45:
            add("spin", a, b)
    for a, b in _spans(lambda i: ok[i] and not taken[i] and min(front[i], rear[i]) >= PASSED, t, 0, n, 1.0):
        if max(front[a:b + 1]) >= CLEAR and max(rear[a:b + 1]) >= CLEAR:
            add("four_wheel_drift", a, b)
    for kind, me, other in (("oversteer", rear, front), ("understeer", front, rear)):
        for a, b in _spans(lambda i, me=me, other=other: ok[i] and not taken[i] and me[i] >= PASSED and me[i] > other[i], t, 0, n, 0.2):
            if max(me[a:b + 1]) >= CLEAR:
                add(kind, a, b)
    for a, b in _spans(lambda i: ch["speed_kmh"][i] >= 45 and ch["track_surface"][i] == 3 and tr["beta"][i] < 12 and tr["lock"][i] >= 0.55,
                       t, 0, n, 0.12):
        out.append(("wheel_lock", a, b))
    return sorted(out, key=lambda e: e[1])


def judge(run: dict, found: list[dict]) -> dict[str, list[int]]:
    """{geste: [nets, trouvés, annonces, fausses]}."""
    t, tr = run["channels"]["t"], run["truth"]
    slide = ("oversteer", "spin")
    index = {round(x, 3): i for i, x in enumerate(t)}
    says = []
    for m in found:
        if m["kind"] in KINDS:
            a, b = (index[round(m[k], 3)] for k in ("start_s", "end_s"))
            says.append((m["kind"], a, b))
    score = {k: [0, 0, 0, 0] for k in KINDS}
    for kind, a, b in clear_events(run):
        names = slide if kind == "oversteer" else (kind,)
        score[kind][0] += 1
        score[kind][1] += any(k in names and x <= b + 15 and y >= a - 15 for k, x, y in says)
    for kind, a, b in says:
        lo, hi = max(0, a - 6), b + 7
        f, r = max(tr["front"][lo:hi]), max(tr["rear"][lo:hi])
        wrong = {"understeer": f < CALM or (r >= CLEAR and f < PASSED), "oversteer": r < CALM or (f >= CLEAR and r < PASSED),
                 "spin": max(tr["beta"][lo:hi + 90]) < 40, "four_wheel_drift": min(f, r) < CALM,
                 "wheel_lock": max(tr["lock"][lo:hi]) < 0.4}[kind]
        score[kind][2] += 1
        score[kind][3] += wrong
    return score


def _one(job):
    car, track, laps, seed, faults, bent, engine = job
    run = sim.race(car, sim.TRACKS[track](), laps, seed, faults, bent)
    if engine:
        sys.path.insert(0, engine)
    from iretro.telemetrie import techniques
    known = run["length_m"], run["laps"], run["corners"]
    if engine:                  # le moteur d'avant le 24/12/2026 : il lisait les voies lui-même
        return car.name, judge(run, techniques.detect(run["channels"], *known))
    from iretro.telemetrie.signals import Signals
    return car.name, judge(run, techniques.detect(Signals(run["channels"], run["front_weight"]), *known))

def exam(cars, tracks, seeds, laps=8, faults=0.35, bent=0.0, engine=None) -> dict:
    """{voiture: {geste: [nets, trouvés, annonces, fausses]}}, toutes les courses additionnées."""
    jobs = [(c, tr, laps, s, faults, bent, engine) for c in cars for tr in tracks for s in seeds]
    total: dict = defaultdict(lambda: {k: [0, 0, 0, 0] for k in KINDS})
    with ProcessPoolExecutor() as pool:
        for name, score in pool.map(_one, jobs):
            for k, v in score.items():
                total[name][k] = [a + b for a, b in zip(total[name][k], v)]
    return dict(total)


def show(total: dict) -> float:
    def cell(v):
        return f"{v[1]}/{v[0]} f{v[3]}/{v[2]}"
    print(f"{'':20s}" + "".join(f"{k:>22s}" for k in (*KINDS, "tout")))
    rows = [*total.items(), ("TOTAL", {k: [sum(x) for x in zip(*(t[k] for t in total.values()))] for k in KINDS})]
    for name, by in rows:
        everything = [sum(x) for x in zip(*by.values())]
        print(f"{name:20s}" + "".join(f"{cell(v):>22s}" for v in (*by.values(), everything)))
    recall, right = everything[1] / max(1, everything[0]), 1 - everything[3] / max(1, everything[2])
    print(f"trouvés {recall:.0%}, justes {right:.0%}, F1 {2 * recall * right / max(1e-9, recall + right):.2f}")
    return recall


if __name__ == "__main__":
    which, engine = sys.argv[1], (sys.argv[2:] or [None])[0]
    if which == "atelier":
        show(exam(sim.WORKSHOP, ("atelier-1", "atelier-2"), (1, 2), engine=engine))
    elif which == "deuxieme":
        show(exam(sim.SECOND_EXAM, ("examen-3", "examen-4", "examen-5"), (201, 202), engine=engine))
    elif which == "premier":
        show(exam(sim.FIRST_EXAM, ("examen-1", "examen-2", "examen-3"), (101, 102), engine=engine))
    elif which == "troisieme":
        show(exam(sim.THIRD_EXAM, ("examen-6", "examen-7"), (301, 302, 303), engine=engine))
    elif which == "quatrieme":
        show(exam(sim.FOURTH_EXAM, ("examen-8", "examen-9"), (401, 402, 403), engine=engine))
    elif which == "cinquieme":
        show(exam(sim.FIFTH_EXAM, ("examen-10", "examen-11"), (501, 502, 503), engine=engine))
    elif which == "sixieme":
        show(exam(sim.SIXTH_EXAM, ("examen-12", "examen-13"), (601, 602, 603), engine=engine))
    else:
        show(exam(sim.EXAM, ("examen-14", "examen-15"), (701, 702, 703), engine=engine))
