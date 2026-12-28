"""Moi face à un pilote plus rapide de ma course : brique indépendante, sans interface.

Lit course.json (tours propres, modèle des voitures), analyse.json (temps de chaque pilote dans chaque
virage) et positions.json.gz (avancement des voitures) ; n'ouvre ni le replay ni la trace. Écrit
reference_gap.json (docs/format-reference.md) : le temps perdu mètre par mètre au meilleur tour, puis,
virage par virage, ce que je perds d'habitude à l'entrée et à la sortie, où chacun commence à freiner et
à quelle vitesse il passe. Des faits, jamais un conseil.

Référence (décision de Quentin du 22/12) : le pilote, sur la même voiture, dont le meilleur tour
propre est plus rapide que le mien d'une durée la plus proche de TARGET_GAP_S. Personne de plus
rapide : mon propre meilleur tour. Il n'y a pas de seuil : l'écart réel est écrit dans le fichier.

  python -m iretro.reference iRacingRetro/courses/<course>    une course
  python -m iretro.reference --tout                           toutes les courses analysées

Code de retour : 0 si tout va bien, 1 en cas d'échec.
"""
from __future__ import annotations

import argparse
import bisect
import math
import statistics
import sys
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

from .formats import ANALYSE, COURSE, POSITIONS, REFERENCE_GAP
from .formats.core import file_exists
from .perf.analyse import PASSAGES_MIN, SEUIL_POINT_S, passages_voiture, se_compare
from .perf.donnees import TROU_MAX_S, Course, charger, instants
from .perf.driving import MAX_LENGTH_M, brakings, frame_clock, speeds
from .version import code_version
from .values import rounded

TARGET_GAP_S = 1.0     # un pilote environ 1 s plus rapide : assez pour apprendre, assez proche pour l'imiter
MIN_COVERAGE = 0.75    # part des virages où l'on connaît son temps habituel, pour être pris de préférence
WORST_CORNERS = 3      # virages mis en avant, au plus
# En dessous, c'est du bruit : même 0,1 s que les points forts et faibles de l'analyse, sans leurs 2 % du
# temps du virage, trop pour un pilote qui n'est qu'environ 1 % plus rapide sur le tour.
MIN_LOSS_S = SEUIL_POINT_S

STEP_M = 10.0          # un point de la courbe tous les 10 m environ
CURVE_ROOM = 1.15      # la courbe de vitesse d'un virage commence un peu avant le premier des deux freinages
CURVE_BEFORE_M = (60.0, 400.0)    # au moins, au plus, avant le point le plus lent
CURVE_AFTER = 0.7      # après lui, en part de ce qui est montré avant
CURVE_POINTS = 60      # avant et après réunis, au plus
CURVE_STEP_M = 5.0
MIN_BRAKING_SHARE = 0.5   # freinage donné s'il est vu dans au moins la moitié des passages propres

DRIVER, MY_BEST_LAP = "driver", "my_best_lap"


def _diff(mine, ref, nd: int = 3):
    return None if mine is None or ref is None else rounded(mine - ref, nd)


def best_clean_lap(car: dict, periods: list[dict] | None = None) -> dict | None:
    """Le meilleur tour propre d'une voiture de course.json : {"n", "time_s"}, ou None. `periods` : les périodes comparées
    d'analyse.json, quand la piste change en pleine course."""
    laps = [(t.get("temps_officiel_s") or t.get("temps_s"), t["n"]) for t in car.get("tours") or []
            if t.get("propre") and se_compare(periods, t.get("debut_s"), t.get("fin_s"))]
    laps = [x for x in laps if x[0]]
    if not laps:
        return None
    seconds, n = min(laps)
    return {"n": n, "time_s": rounded(seconds)}


def _same_car(a: dict, b: dict) -> bool:
    """Même modèle de voiture ; si l'un des deux est inconnu, même classe."""
    if a.get("voiture_id") is not None and b.get("voiture_id") is not None:
        return a["voiture_id"] == b["voiture_id"]
    return a.get("classe_id") == b.get("classe_id")


def coverage(timed: dict | None, corners: int) -> float:
    """Part des virages où cette voiture d'analyse.json a assez de passages propres pour un temps habituel."""
    known = sum(1 for x in (timed or {}).get("virages") or [] if (x.get("passages_propres") or 0) >= PASSAGES_MIN)
    return known / corners if corners else 0.0


def choose_reference(cars: list[dict], me: int, covered: dict[int, float], periods: list[dict] | None = None,
                     target_s: float = TARGET_GAP_S) -> dict | None:
    """Le pilote de référence parmi les voitures de course.json : {"car_idx", "gap_s", "best_lap"}.
    `covered` : part des virages connus de chaque voiture (`coverage`). Un pilote qui a abandonné après un
    seul tour rapide ne dirait presque rien virage par virage : il n'est pris qu'à défaut d'un autre.
    None si je n'ai aucun tour propre, ou si personne n'est plus rapide que moi."""
    mine = next(v for v in cars if v["car_idx"] == me)
    my_best = best_clean_lap(mine, periods)
    if my_best is None:
        return None
    faster = []
    for v in cars:
        best = best_clean_lap(v, periods) if v["car_idx"] != me and _same_car(v, mine) else None
        if best and best["time_s"] < my_best["time_s"]:
            faster.append({"car_idx": v["car_idx"], "gap_s": rounded(my_best["time_s"] - best["time_s"]), "best_lap": best})
    return min(faster, key=lambda x: (covered.get(x["car_idx"], 0.0) < MIN_COVERAGE,
                                          abs(x["gap_s"] - target_s), x["car_idx"]), default=None)


@dataclass
class Pass:
    """Un passage propre dans un virage, mesuré dans les positions."""
    lap: int                            # tours finis avant lui
    split_s: float | None = None        # temps d'entrée (jusqu'au point le plus lent) moins temps de sortie
    brake_m: float | None = None        # début du freinage, en mètres avant ce point
    min_speed_kmh: float | None = None
    exit_speed_kmh: float | None = None


@dataclass
class Driver:
    """Une voiture, telle que les positions la montrent : instants, vitesses, freinages."""
    data: Course
    car_idx: int
    corners: list[dict]
    periods: list[dict] | None                            # périodes comparées d'analyse.json ; None : toute la course
    passes: dict[str, list[Pass]] = field(init=False)     # passages propres, par virage

    def __post_init__(self) -> None:
        car, length = self.data.voitures[self.car_idx], self.data.longueur_m
        t, d = self.data.t, car.distance
        # sans longueur de circuit, ni vitesse ni freinage ; les temps, eux, n'en dépendent pas
        self._speed_at, self._speeds = speeds(t, d, length) if length else ([], [])
        brakes = brakings(t, d, length) if length else []
        self.passes = {c["id"]: [] for c in self.corners}
        clean = [(p["tour"] - 1, k) for laps in passages_voiture(self.data, car, self.corners).values()
                 for k, p in enumerate(laps) if p["propre"] and se_compare(self.periods, p["debut_s"], p["fin_s"])]
        clean.sort()
        # en une fois : relire la course à chaque passage serait long sur une course d'endurance
        points = [lap + self.corners[k][at] for lap, k in clean for at in ("debut_pct", "fin_pct")]
        bounds = instants(t, d, points)
        slow = [(lap, k) for lap, k in clean if self.corners[k].get("apex_pct") is not None]   # pas sur un ovale
        apex = dict(zip(slow, instants(t, d, [lap + self.corners[k]["apex_pct"] for lap, k in slow])))
        for i, (lap, k) in enumerate(clean):
            c, (start, end), middle = self.corners[k], bounds[2 * i:2 * i + 2], apex.get((lap, k))
            one = Pass(lap=lap, min_speed_kmh=self._slowest(start, end), exit_speed_kmh=self.speed(end))
            if None not in (start, middle, end):
                one.split_s = (middle - start) - (end - middle)
            if (lap, k) in apex:
                slowest, before = lap + c["apex_pct"], self.corners[k - 1].get("apex_pct")
                since = slowest - ((c["apex_pct"] - (before or 0.0)) % 1.0 or 1.0)      # après le virage d'avant
                mine = [b for b in brakes if since < b.distance < slowest]
                if mine:
                    one.brake_m = (slowest - max(mine, key=lambda b: b.drop).distance) * length
            self.passes[c["id"]].append(one)

    def parts(self, lap: int, c: dict) -> tuple[float, float] | None:
        """Temps d'entrée (jusqu'au point le plus lent) et de sortie d'un virage dans un tour ; None si les
        positions ne le disent pas."""
        if c.get("apex_pct") is None:
            return None
        start, apex, end = self.times(lap, [c["debut_pct"], c["apex_pct"], c["fin_pct"]])
        return None if start is None or apex is None or end is None else (apex - start, end - apex)

    @property
    def measures_braking(self) -> bool:
        return bool(self.data.longueur_m) and self.data.longueur_m <= MAX_LENGTH_M

    def speed(self, at_s: float | None) -> float | None:
        """Vitesse en km/h à un instant."""
        i = bisect.bisect_left(self._speed_at, at_s) if at_s is not None else 0
        if not 0 < i < len(self._speed_at) or self._speed_at[i] - self._speed_at[i - 1] > TROU_MAX_S:
            return None
        w = (at_s - self._speed_at[i - 1]) / (self._speed_at[i] - self._speed_at[i - 1])
        return 3.6 * (self._speeds[i - 1] + w * (self._speeds[i] - self._speeds[i - 1]))

    def _slowest(self, start: float | None, end: float | None) -> float | None:
        if start is None or end is None:
            return None
        i, j = bisect.bisect_left(self._speed_at, start), bisect.bisect_right(self._speed_at, end)
        return 3.6 * min(self._speeds[i:j]) if j > i else None

    def times(self, lap: int, pcts: list[float]) -> list[float | None]:
        """Instants où la voiture passe à ces endroits d'un tour."""
        return instants(self.data.t, self.data.voitures[self.car_idx].distance, [lap - 1 + p for p in pcts])

    def usual(self, corner: str, what: str) -> float | None:
        """Valeur habituelle (médiane) d'une mesure de ce virage ; None avec moins de PASSAGES_MIN passages."""
        values = [x for x in (getattr(p, what) for p in self.passes[corner]) if x is not None]
        return statistics.median(values) if len(values) >= PASSAGES_MIN else None

    def speed_curve(self, corner: dict, metres: list[float]) -> list[float | None]:
        """Vitesse habituelle (km/h, médiane des passages propres) à ces endroits, en mètres après le point le plus lent."""
        length = self.data.longueur_m
        laps = [p.lap for p in self.passes[corner["id"]]]
        at = instants(self.data.t, self.data.voitures[self.car_idx].distance,
                      [lap + corner["apex_pct"] + m / length for lap in laps for m in metres])
        seen = [[] for _ in metres]
        for i, when in enumerate(at):
            speed = self.speed(when)
            if speed is not None:
                seen[i % len(metres)].append(speed)
        return [statistics.median(v) if len(v) >= PASSAGES_MIN else None for v in seen]

    def braking(self, corner: str) -> tuple[float | None, int | None]:
        """Début de freinage habituel (mètres avant le point le plus lent), et dans combien de passages il est
        vu ; (None, None) si ce circuit ne permet pas de le mesurer."""
        if not self.measures_braking:
            return None, None
        seen = sum(1 for p in self.passes[corner] if p.brake_m is not None)
        often = seen >= MIN_BRAKING_SHARE * len(self.passes[corner])
        return (self.usual(corner, "brake_m") if often else None), seen


def lap_gap(me: Driver, my_lap: int, ref: Driver, ref_lap: int) -> dict | None:
    """L'écart qui se creuse mètre après mètre entre deux tours, avec la vitesse de chacun au même endroit.
    None si un des deux tours a un trou dans ses positions."""
    n = max(1, round((me.data.longueur_m or 0) / STEP_M))
    pcts = [k / n for k in range(n + 1)]
    mine, theirs = me.times(my_lap, pcts), ref.times(ref_lap, pcts)
    if n == 1 or None in mine or None in theirs:
        return None
    return {
        "my_start_s": rounded(mine[0]), "ref_start_s": rounded(theirs[0]),
        "lap_pct": [rounded(p, 5) for p in pcts],
        "gap_s": [rounded((a - mine[0]) - (b - theirs[0])) for a, b in zip(mine, theirs)],
        "my_speed_kmh": [rounded(me.speed(a), 1) for a in mine],
        "ref_speed_kmh": [rounded(ref.speed(b), 1) for b in theirs],
    }


def speed_curves(me: Driver, ref: Driver, corner: dict, brakes: list[float | None]) -> dict | None:
    """Nos vitesses habituelles autour du point le plus lent, au même endroit de la piste. None sans longueur de circuit."""
    length = me.data.longueur_m
    if not length or corner.get("apex_pct") is None:
        return None
    known = [b for b in brakes if b is not None]
    before = CURVE_ROOM * max(known) if known else ((corner["apex_pct"] - corner["debut_pct"]) % 1.0) * length
    before = min(max(before, CURVE_BEFORE_M[0]), CURVE_BEFORE_M[1])
    step = max(CURVE_STEP_M, before * (1 + CURVE_AFTER) / CURVE_POINTS)
    first, last = -math.ceil(before / step), math.ceil(CURVE_AFTER * before / step)
    metres = [k * step for k in range(first, last + 1)]
    mine, theirs = me.speed_curve(corner, metres), ref.speed_curve(corner, metres)
    if not any(x is not None for x in mine) or not any(x is not None for x in theirs):
        return None
    return {"from_m": rounded(metres[0], 1), "step_m": rounded(step, 3),
            "my_kmh": [rounded(v, 1) for v in mine], "ref_kmh": [rounded(v, 1) for v in theirs]}


def _driving(me: Driver | None, ref: Driver | None, corner: str, loss: float | None) -> dict:
    """Ce que les positions ajoutent à un virage : entrée et sortie, freinage, vitesses. Tout est null sans elles.
    Face à moi-même (`ref` absent), il n'y a que mes valeurs."""
    out: dict = {"entry_loss_s": None, "exit_loss_s": None}
    for who, d in (("my", me), ("ref", ref)):
        brake, seen = d.braking(corner) if d else (None, None)
        out[f"{who}_brake_m"], out[f"{who}_brakings"] = rounded(brake, 1), seen
        for what in ("min_speed_kmh", "exit_speed_kmh"):
            out[f"{who}_{what}"] = rounded(d.usual(corner, what), 1) if d else None
    if me and ref:
        # la médiane des entrées et celle des sorties ne font pas la médiane du virage : on partage celle-ci
        # selon la différence habituelle entre les deux, et la somme tombe toujours juste
        split = _diff(me.usual(corner, "split_s"), ref.usual(corner, "split_s"), 6)
        if loss is not None and split is not None:
            out["entry_loss_s"] = rounded((loss + split) / 2)
            out["exit_loss_s"] = rounded(loss - out["entry_loss_s"])
    return out


def build(course: dict, analyse: dict, data: Course | None = None) -> dict:
    """Le document reference_gap.json (sans l'écrire). Un écart positif est du temps que je perds.
    `data` : la course avec ses positions ; sans elles, pas de mesure plus fine que le virage."""
    me = course["pilote"]["car_idx"]
    cars = {v["car_idx"]: v for v in course["voitures"]}
    timed = {v["car_idx"]: v for v in analyse["voitures"]}
    cut = analyse["decoupage"]["virages"]
    periods = analyse.get("periodes_comparees")
    # nos meilleurs tours aussi ; sans tour propre de ma part sur cette piste-là, ceux d'une autre choisissent encore un pilote,
    # mais mes passages ne se comparent pas à ceux de mon meilleur tour
    lap_periods = periods if best_clean_lap(cars[me], periods) else None
    my_best = best_clean_lap(cars[me], lap_periods)
    chosen = choose_reference(course["voitures"], me, {c: coverage(v, len(cut)) for c, v in timed.items()}, lap_periods)
    if chosen:
        kind, ref, ref_best, gap = DRIVER, chosen["car_idx"], chosen["best_lap"], chosen["gap_s"]
    else:
        kind, ref, ref_best, gap = (MY_BEST_LAP, me, my_best, 0.0) if my_best and lap_periods is periods else (None, None, None, None)
    if data:
        data = replace(data, t=frame_clock(data.t))
    my_driver = Driver(data, me, cut, periods) if data else None
    ref_driver = Driver(data, ref, cut, periods) if data and kind == DRIVER and ref in data.voitures else None

    def lap_corners(car_idx, lap) -> list:
        return ((timed.get(car_idx) or {}).get("tours") or {}).get(str(lap["n"])) or [] if lap else []

    def usual(car_idx) -> dict[str, dict]:
        return {x["virage"]: x for x in (timed.get(car_idx) or {}).get("virages") or []}

    my_lap, ref_lap = lap_corners(me, my_best), lap_corners(ref, ref_best)
    mine, theirs = usual(me), usual(ref)
    corners = []
    for k, c in enumerate(cut):
        a, b = mine.get(c["id"]) or {}, theirs.get(c["id"]) or {}
        my_best_s = my_lap[k] if k < len(my_lap) else None
        ref_best_s = ref_lap[k] if k < len(ref_lap) else None
        my_passes, ref_passes = a.get("passages_propres") or 0, b.get("passages_propres") or 0
        my_median = a.get("median_s") if my_passes >= PASSAGES_MIN else None
        if kind == MY_BEST_LAP:      # face à moi-même : mon passage habituel contre celui de mon meilleur tour
            ref_usual = ref_best_s
        else:
            ref_usual = b.get("median_s") if ref_passes >= PASSAGES_MIN else None
        loss = _diff(my_median, ref_usual)
        best_loss, best_entry = _diff(my_best_s, ref_best_s), None
        in_mine = my_driver.parts(my_best["n"], c) if my_driver and my_best else None
        in_theirs = ref_driver.parts(ref_best["n"], c) if ref_driver and ref_best else None
        if in_mine and in_theirs:       # plus précis que l'analyse, et la somme des virages est l'écart de la courbe
            my_best_s, ref_best_s = sum(in_mine), sum(in_theirs)
            best_loss, best_entry = _diff(my_best_s, ref_best_s), _diff(in_mine[0], in_theirs[0])
        corners.append({
            "id": c["id"], "name": c.get("nom") or c["id"],
            "start_pct": c.get("debut_pct"), "apex_pct": c.get("apex_pct"), "end_pct": c.get("fin_pct"),
            "my_clean_passes": my_passes, "ref_clean_passes": ref_passes,
            "my_median_s": rounded(my_median), "ref_s": rounded(ref_usual), "loss_s": loss,
            "my_best_lap_s": rounded(my_best_s), "ref_best_lap_s": rounded(ref_best_s),
            "best_lap_loss_s": best_loss,
            "best_lap_entry_loss_s": best_entry, "best_lap_exit_loss_s": _diff(best_loss, best_entry),
            **(driving := _driving(my_driver, ref_driver, c["id"], loss)),
            "speed": speed_curves(my_driver, ref_driver, c, [driving["my_brake_m"], driving["ref_brake_m"]]) if my_driver and ref_driver else None,
        })
    costly = [c for c in corners if c["loss_s"] is not None and c["loss_s"] >= MIN_LOSS_S]
    costly.sort(key=lambda c: -c["loss_s"])
    return {
        "race": course.get("id"),
        "computed": {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": code_version()},
        "target_gap_s": TARGET_GAP_S,
        "me": {"car_idx": me, "name": cars[me].get("nom"), "best_lap": my_best},
        "reference": {"kind": kind, "car_idx": ref, "name": cars[ref].get("nom"),
                      "best_lap": ref_best, "gap_s": gap} if kind else None,
        "lap_gap": lap_gap(my_driver, my_best["n"], ref_driver, ref_best["n"]) if my_driver and ref_driver else None,
        "corners": corners,
        "worst_corners": [c["id"] for c in costly[:WORST_CORNERS]],
    }


def is_up_to_date(folder: Path) -> bool:
    """reference_gap.json est à la version actuelle, et plus récent que ce dont il est tiré."""
    return REFERENCE_GAP.up_to_date(folder, [f.path(folder) for f in (COURSE, ANALYSE, POSITIONS)])


def analyse_folder(folder: Path, write: bool = True) -> dict:
    """Calcule la comparaison d'une course déjà analysée et écrit reference_gap.json à côté."""
    folder = Path(folder)
    course, analyse = COURSE.load(folder), ANALYSE.load(folder)
    # absentes, on fait sans ; présentes mais illisibles, c'est un échec, que la prochaine analyse retente
    doc = build(course, analyse, charger(folder) if file_exists(POSITIONS.path(folder)) else None)
    if write:
        REFERENCE_GAP.write(folder, doc)
    return doc


def summary(doc: dict) -> str:
    ref = doc["reference"]
    if ref is None:
        return f"{doc['race']} : aucun tour propre, pas de comparaison."
    who = (f"{ref['name']}, {ref['gap_s']:.3f} s plus rapide au meilleur tour" if ref["kind"] == DRIVER
           else "mon meilleur tour (personne de plus rapide)")
    lines = [f"{doc['race']} : référence {who}."]
    for c in doc["corners"]:
        usual = "?" if c["loss_s"] is None else f"{c['loss_s']:+.3f} s"
        best = "?" if c["best_lap_loss_s"] is None else f"{c['best_lap_loss_s']:+.3f} s"
        lines.append(f"  {c['name']} : {usual} d'habitude, {best} au meilleur tour")
    lines.append("  virages les plus coûteux : " + (", ".join(doc["worst_corners"]) or "aucun"))
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier", nargs="?", type=Path, help="iRacingRetro/courses/<course>/")
    p.add_argument("--tout", action="store_true", help="toutes les courses analysées de iRacingRetro/courses")
    a = p.parse_args(argv)
    if a.tout:
        from .common import DATA_DIR
        folders = sorted(f.parent for f in (Path(DATA_DIR) / "courses").glob(f"*/{ANALYSE.filename}"))
    elif a.dossier:
        folders = [a.dossier]
    else:
        p.error("donner le dossier de la course, ou --tout")
    failures = 0
    for d in folders:
        try:
            print(summary(analyse_folder(d)))
        except Exception as e:  # noqa: BLE001 - une course ratée n'empêche pas les autres
            failures += 1
            print(f"Échec de la comparaison pour {d} : {type(e).__name__}: {e}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
