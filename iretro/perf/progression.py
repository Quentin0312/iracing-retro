"""Progression d'une course à l'autre, à partir de plusieurs analyse.json.

Fonction pure : elle prend les analyses de courses comparables (même circuit,
même voiture, même découpage en virages), de la plus ancienne à la plus
récente, et dit, pour le tour, chaque virage et chaque enchaînement, comment
mes temps évoluent. Le bilan de la semaine (`iretro.semaine`) s'en sert ; la
future page Progression pourra s'en servir sur plusieurs semaines.

Mesure : le temps **médian** de mes passages propres dans chaque course (plus
robuste qu'un meilleur temps isolé), et le meilleur en contexte. `gain_s` =
médian de la première course moins médian de la dernière (positif : je
progresse). `tendance_s_par_course` = pente de la droite des médians (moindres
carrés), en secondes par course : négative quand je progresse.
"""
from __future__ import annotations

import statistics

SEUIL_PROGRES_S = 0.05      # en dessous, on parle de stabilité


def _r(x, nd=3):
    return None if x is None else round(float(x), nd)


def _pente(ys: list[float]) -> float | None:
    if len(ys) < 2:
        return None
    xs = list(range(len(ys)))
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)


def _serie(courses: list[str], medians: list[float | None], meilleurs: list[float | None]) -> dict:
    points = [{"course": c, "median_s": m, "meilleur_s": b} for c, m, b in zip(courses, medians, meilleurs)]
    ys = [m for m in medians if m is not None]
    gain = _r(ys[0] - ys[-1]) if len(ys) >= 2 else None
    return {"par_course": points, "gain_s": gain, "tendance_s_par_course": _r(_pente(ys), 4),
            "sens": None if gain is None else "progres" if gain >= SEUIL_PROGRES_S
            else "recul" if gain <= -SEUIL_PROGRES_S else "stable"}


def progression(analyses: list[dict]) -> dict:
    """Évolution course après course. Les analyses doivent partager le même découpage en virages."""
    courses = [a["course"] for a in analyses]
    tours = []
    for a in analyses:
        tp = sorted(t["temps_s"] for t in a.get("tours") or [] if t.get("propre") and t.get("temps_s"))
        tours.append((statistics.median(tp) if tp else None, a["resume"].get("meilleur_tour_s")))
    out = {"courses": courses,
           "tour": _serie(courses, [_r(m) for m, _ in tours], [b for _, b in tours]),
           "tour_theorique": _serie(courses, [a["resume"].get("tour_theorique_s") for a in analyses],
                                    [a["resume"].get("tour_theorique_s") for a in analyses]),
           "virages": [], "enchainements": []}
    if not analyses:
        return out
    ids = [v["virage"] for v in analyses[-1].get("virages") or []]
    for vid in ids:
        st = [next((v for v in a.get("virages") or [] if v["virage"] == vid), {}) for a in analyses]
        out["virages"].append({"virage": vid, **_serie(courses, [s.get("median_s") for s in st],
                                                       [s.get("meilleur_s") for s in st])})
    for e in (analyses[-1].get("enchainements") or {}).get("liste") or []:
        st = [next((x for x in (a.get("enchainements") or {}).get("liste") or [] if x["id"] == e["id"]), {})
              for a in analyses]
        out["enchainements"].append({"id": e["id"], "virages": e["virages"],
                                     **_serie(courses, [s.get("median_s") for s in st], [s.get("meilleur_s") for s in st])})
    prog = [v for v in out["virages"] if v["gain_s"] is not None]
    out["plus_grand_progres"] = max(prog, key=lambda v: v["gain_s"])["virage"] if prog and \
        max(v["gain_s"] for v in prog) >= SEUIL_PROGRES_S else None
    out["plus_grand_recul"] = min(prog, key=lambda v: v["gain_s"])["virage"] if prog and \
        min(v["gain_s"] for v in prog) <= -SEUIL_PROGRES_S else None
    return out
