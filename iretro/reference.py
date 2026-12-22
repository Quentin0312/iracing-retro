"""Temps perdu par virage face à un pilote plus rapide de ma course : brique indépendante, sans interface.

Lit course.json (tours propres, modèle des voitures) et analyse.json (temps de chaque pilote dans
chaque virage) ; n'ouvre ni le replay ni la trace. Écrit reference_gap.json (docs/format-reference.md).

Référence (décision de Quentin du 22/12) : le pilote, sur la même voiture, dont le meilleur tour
propre est plus rapide que le mien d'une durée la plus proche de TARGET_GAP_S. Personne de plus
rapide : mon propre meilleur tour. Il n'y a pas de seuil : l'écart réel est écrit dans le fichier.

  python -m iretro.reference iRacingRetro/courses/<course>    une course
  python -m iretro.reference --tout                           toutes les courses analysées

Code de retour : 0 si tout va bien, 1 en cas d'échec.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from .formats import ANALYSE, COURSE, REFERENCE_GAP
from .perf.analyse import PASSAGES_MIN, SEUIL_POINT_S
from .version import code_version

TARGET_GAP_S = 1.0     # un pilote environ 1 s plus rapide : assez pour apprendre, assez proche pour l'imiter
MIN_COVERAGE = 0.75    # part des virages où l'on connaît son temps habituel, pour être pris de préférence
WORST_CORNERS = 3      # virages mis en avant, au plus
# En dessous, c'est du bruit : même 0,1 s que les points forts et faibles de l'analyse, sans leurs 2 % du
# temps du virage, trop pour un pilote qui n'est qu'environ 1 % plus rapide sur le tour.
MIN_LOSS_S = SEUIL_POINT_S

DRIVER, MY_BEST_LAP = "driver", "my_best_lap"


def _r(x, nd=3):
    return None if x is None else round(float(x), nd)


def _diff(mine, ref):
    return None if mine is None or ref is None else _r(mine - ref)


def best_clean_lap(car: dict) -> dict | None:
    """Le meilleur tour propre d'une voiture de course.json : {"n", "time_s"}, ou None."""
    laps = [(t.get("temps_officiel_s") or t.get("temps_s"), t["n"]) for t in car.get("tours") or [] if t.get("propre")]
    laps = [x for x in laps if x[0]]
    if not laps:
        return None
    seconds, n = min(laps)
    return {"n": n, "time_s": _r(seconds)}


def _same_car(a: dict, b: dict) -> bool:
    """Même modèle de voiture ; si l'un des deux est inconnu, même classe."""
    if a.get("voiture_id") is not None and b.get("voiture_id") is not None:
        return a["voiture_id"] == b["voiture_id"]
    return a.get("classe_id") == b.get("classe_id")


def coverage(timed: dict | None, corners: int) -> float:
    """Part des virages où cette voiture d'analyse.json a assez de passages propres pour un temps habituel."""
    known = sum(1 for x in (timed or {}).get("virages") or [] if (x.get("passages_propres") or 0) >= PASSAGES_MIN)
    return known / corners if corners else 0.0


def choose_reference(cars: list[dict], me: int, covered: dict[int, float], target_s: float = TARGET_GAP_S) -> dict | None:
    """Le pilote de référence parmi les voitures de course.json : {"car_idx", "gap_s", "best_lap"}.
    `covered` : part des virages connus de chaque voiture (`coverage`). Un pilote qui a abandonné après un
    seul tour rapide ne dirait presque rien virage par virage : il n'est pris qu'à défaut d'un autre.
    None si je n'ai aucun tour propre, ou si personne n'est plus rapide que moi."""
    mine = next(v for v in cars if v["car_idx"] == me)
    my_best = best_clean_lap(mine)
    if my_best is None:
        return None
    faster = []
    for v in cars:
        best = best_clean_lap(v) if v["car_idx"] != me and _same_car(v, mine) else None
        if best and best["time_s"] < my_best["time_s"]:
            faster.append({"car_idx": v["car_idx"], "gap_s": _r(my_best["time_s"] - best["time_s"]), "best_lap": best})
    return min(faster, key=lambda x: (covered.get(x["car_idx"], 0.0) < MIN_COVERAGE,
                                          abs(x["gap_s"] - target_s), x["car_idx"]), default=None)


def build(course: dict, analyse: dict) -> dict:
    """Le document reference_gap.json (sans l'écrire). Un écart positif est du temps que je perds."""
    me = course["pilote"]["car_idx"]
    cars = {v["car_idx"]: v for v in course["voitures"]}
    timed = {v["car_idx"]: v for v in analyse["voitures"]}
    cut = analyse["decoupage"]["virages"]
    my_best = best_clean_lap(cars[me])
    chosen = choose_reference(course["voitures"], me, {c: coverage(v, len(cut)) for c, v in timed.items()})
    if chosen:
        kind, ref, ref_best, gap = DRIVER, chosen["car_idx"], chosen["best_lap"], chosen["gap_s"]
    else:
        kind, ref, ref_best, gap = (MY_BEST_LAP, me, my_best, 0.0) if my_best else (None, None, None, None)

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
        corners.append({
            "id": c["id"], "name": c.get("nom") or c["id"],
            "my_clean_passes": my_passes, "ref_clean_passes": ref_passes,
            "my_median_s": _r(my_median), "ref_s": _r(ref_usual), "loss_s": _diff(my_median, ref_usual),
            "my_best_lap_s": _r(my_best_s), "ref_best_lap_s": _r(ref_best_s),
            "best_lap_loss_s": _diff(my_best_s, ref_best_s),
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
        "corners": corners,
        "worst_corners": [c["id"] for c in costly[:WORST_CORNERS]],
    }


def analyse_folder(folder: Path, write: bool = True) -> dict:
    """Calcule le temps perdu d'une course déjà analysée et écrit reference_gap.json à côté."""
    folder = Path(folder)
    doc = build(COURSE.load(folder), ANALYSE.load(folder))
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
