"""Test de non-régression sur une vraie course : Oulton Park (19/12/2026).

La trace du replay (tests/donnees/oulton_park/trace.jsonl.gz, 476 Ko, une
trace 1.0 lue par le parcours du replay) et le verdict officiel d'iRacing tour par
tour (iracing_laps.json, récupéré le 20/12/2026) passent par toute la chaîne de
données, sans iRacing : événements (events.json) puis moments forts choisis parmi eux (seuil de
score 25, celui de retro), extraction (course.json, positions) et analyse de performance. Le
résultat est comparé à tests/donnees/oulton_park/attendu.json, relevé sur
cette course et vérifié à l'œil sur la vidéo (15 moments, 7 clips, départ P3,
arrivée P12, 7 virages, tour théorique 1:44.671, point fort au V4).

Si un réglage de la détection ou de l'analyse change ce résultat, ce test
échoue et dit quoi : c'est voulu. Quand le changement est le bon (après
l'avoir regardé), régénérer la référence et la joindre à la PR, où son diff
montre ce qui a changé :

    IRETRO_MAJ_ATTENDU=1 python -m pytest tests/test_oulton_park.py

Lancer : python -m pytest tests/test_oulton_park.py
"""
import json
import os
import shutil
from pathlib import Path

import pytest

from iretro import course_data, events, highlights, perf, reference, trace as tr
from iretro.formats import MOMENTS, POSITIONS, read_json

DONNEES = Path(__file__).resolve().parent / "donnees" / "oulton_park"
ATTENDU = DONNEES / "attendu.json"
SCORE_MIN = 25
TOL_S = 1.0          # instants des moments et des clips
TOL_TOUR_S = 0.002   # temps au tour
TOL_PCT = 0.005      # bornes des virages (avancement sur le tour)


def releve(root: Path) -> dict:
    """Ce que la chaîne de données tire de la trace, réduit à ce qui compte."""
    d = root / "courses" / "rf_1600_oulton_park8"
    d.mkdir(parents=True)
    shutil.copy(DONNEES / "trace.jsonl.gz", d / "trace.jsonl.gz")
    shutil.copy(DONNEES / "iracing_laps.json", d / "iracing_laps.json")   # verdict officiel d'iRacing
    # comme retro : les événements de la course (events.json) d'abord, les moments forts en viennent
    trace = tr.load(d / "trace.jsonl.gz")
    detection = highlights.filter_score(highlights.detect(trace, events=events.build(d, say=lambda *_: None, trace=trace)),
                                        SCORE_MIN)
    MOMENTS.write(d, detection)
    c = course_data.extraire(d, say=lambda *_: None)
    a = perf.analyser_dossier(d, root)
    ref = reference.analyse_folder(d)
    pos = POSITIONS.load(d)
    me = c["pilote"]["car_idx"]
    moi = next(v for v in c["voitures"] if v["car_idx"] == me)
    return {
        "moments": [{"type": m["type"], "tour": m["lap"], "pic_s": m["peak_s"], "score": m["score"],
                     "adversaire": (m.get("opponent") or {}).get("car_number"),
                     "position_avant": m["position_before"], "position_apres": m["position_after"]}
                    for m in detection["moments"]],
        "clips": [{"id": k["id"], "debut_s": k["start_s"], "fin_s": k["end_s"], "moments": k["moments"]}
                  for k in detection["clips"]],
        "moments_ecartes": sum(1 for m in c["moments"] if not m["retenu"]),
        "resultat": {k: c["resultat"][k] for k in ("grille", "arrivee", "tours", "tours_course",
                                                   "meilleur_tour_s", "tour_theorique_s")},
        "mes_positions_par_tour": [t["position"] for t in moi["tours"]],
        # tours propres de chaque voiture, jugés comme iRacing (iracing_laps.json)
        "tours_propres": {str(v["car_idx"]): [t["n"] for t in v["tours"] if t["propre"]] for v in c["voitures"]},
        "mes_incidents": c["resultat"]["incidents"],
        "arrivees": {str(v["car_idx"]): v["arrivee"] for v in c["voitures"]},
        "positions": {"echantillons": len(pos["t"]), "voitures": len(pos["voitures"]),
                      "ma_distance_finale": round(max(x for x in pos["voitures"][str(me)]["distance"] if x is not None), 3)},
        "perf": {
            "source": a["decoupage"]["source"],          # les virages livrés vont au tracé relevé dans ce vrai replay
            "virages": [[v["id"], v["debut_pct"], v["fin_pct"]] for v in a["decoupage"]["virages"]],
            "tours_propres": a["resume"]["tours_propres"],
            "meilleur_tour_s": a["resume"]["meilleur_tour_s"],
            "tour_theorique_s": a["resume"]["tour_theorique_s"],
            "pilotes_compares": len(a["voitures"]),
            "points_forts": a["comparaison"]["points_forts"],
            "points_faibles": a["comparaison"]["points_faibles"],
        },
        "reference": {"car_idx": ref["reference"]["car_idx"], "gap_s": ref["reference"]["gap_s"],
                      "loss_s": [c["loss_s"] for c in ref["corners"]],
                      "best_lap_loss_s": [c["best_lap_loss_s"] for c in ref["corners"]],
                      "entry_loss_s": [c["entry_loss_s"] for c in ref["corners"]],
                      "brake_m": [[c["my_brake_m"], c["ref_brake_m"]] for c in ref["corners"]],
                      "lap_gap_s": ref["lap_gap"]["gap_s"][-1],
                      "worst_corners": ref["worst_corners"]},
    }


@pytest.fixture(scope="module")
def obtenu(tmp_path_factory):
    doc = releve(tmp_path_factory.mktemp("oulton"))
    if os.environ.get("IRETRO_MAJ_ATTENDU") == "1":
        ATTENDU.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return doc


@pytest.fixture(scope="module")
def attendu():
    return read_json(ATTENDU)


def test_la_trace_est_une_vraie_course_ancienne():
    header, rows, _ = tr.read_raw(DONNEES / "trace.jsonl.gz")
    assert "format" not in header and len(rows) > 2900   # trace 1.0, lue telle quelle
    assert header["session"]["WeekendInfo"]["TrackDisplayName"].startswith("Oulton Park")


def test_moments_forts(obtenu, attendu):
    got, exp = obtenu["moments"], attendu["moments"]
    cle = lambda m: (m["type"], m["tour"], m["adversaire"])  # noqa: E731
    manquants = [m for m in exp if not any(cle(m) == cle(g) and abs(g["pic_s"] - m["pic_s"]) <= TOL_S for g in got)]
    nouveaux = [g for g in got if not any(cle(m) == cle(g) and abs(g["pic_s"] - m["pic_s"]) <= TOL_S for m in exp)]
    assert not manquants and not nouveaux, f"moments disparus : {manquants}\nmoments apparus : {nouveaux}"
    for g, m in zip(sorted(got, key=lambda x: (x["pic_s"], x["type"])), sorted(exp, key=lambda x: (x["pic_s"], x["type"]))):
        assert (g["score"], g["position_avant"], g["position_apres"]) == (m["score"], m["position_avant"], m["position_apres"]), m


def test_clips(obtenu, attendu):
    got, exp = obtenu["clips"], attendu["clips"]
    assert [k["id"] for k in got] == [k["id"] for k in exp]
    for g, m in zip(got, exp):
        assert abs(g["debut_s"] - m["debut_s"]) <= TOL_S and abs(g["fin_s"] - m["fin_s"]) <= TOL_S, m["id"]
        assert g["moments"] == m["moments"], m["id"]
    assert obtenu["moments_ecartes"] == attendu["moments_ecartes"]


def test_resultat_et_positions(obtenu, attendu):
    r, e = obtenu["resultat"], attendu["resultat"]
    assert (r["grille"], r["arrivee"], r["tours"], r["tours_course"]) == (e["grille"], e["arrivee"], e["tours"], e["tours_course"])
    # Grille vue sur la vidéo ; 12e d'après les tours officiels d'iRacing (iracing_laps.json) : accidenté au dernier
    # tour, je suis parti avant l'arrivée des autres, et les résultats gardés par le replay me disaient encore 7e.
    assert (r["grille"], r["arrivee"]) == (3, 12)
    for k in ("meilleur_tour_s", "tour_theorique_s"):
        assert abs(r[k] - e[k]) <= TOL_TOUR_S, k
    assert obtenu["mes_positions_par_tour"] == attendu["mes_positions_par_tour"]
    assert obtenu["tours_propres"] == attendu["tours_propres"]
    assert obtenu["mes_incidents"] == attendu["mes_incidents"] == 7   # résultats officiels (le replay disait 0)
    assert obtenu["arrivees"] == attendu["arrivees"]
    assert obtenu["positions"] == attendu["positions"]


def test_analyse_de_performance(obtenu, attendu):
    p, e = obtenu["perf"], attendu["perf"]
    assert p["source"] == e["source"]
    assert [v[0] for v in p["virages"]] == [v[0] for v in e["virages"]]
    for g, m in zip(p["virages"], e["virages"]):
        assert abs(g[1] - m[1]) <= TOL_PCT and abs(g[2] - m[2]) <= TOL_PCT, m[0]
    assert p["tour_theorique_s"] == obtenu["resultat"]["tour_theorique_s"]      # un seul calcul, dans course.json
    assert abs(p["meilleur_tour_s"] - e["meilleur_tour_s"]) <= TOL_TOUR_S
    assert (p["tours_propres"], p["pilotes_compares"]) == (e["tours_propres"], e["pilotes_compares"])
    assert (p["points_forts"], p["points_faibles"]) == (e["points_forts"], e["points_faibles"])


def test_temps_perdu_face_a_la_reference(obtenu, attendu):
    g, e = obtenu["reference"], attendu["reference"]
    assert (g["car_idx"], g["worst_corners"]) == (e["car_idx"], e["worst_corners"])
    assert abs(g["gap_s"] - e["gap_s"]) <= TOL_TOUR_S
    assert abs(sum(g["best_lap_loss_s"]) - g["gap_s"]) <= 0.01      # les virages couvrent le tour
    assert abs(g["lap_gap_s"] - g["gap_s"]) <= 0.01                 # la courbe finit sur l'écart officiel
    for k in ("loss_s", "best_lap_loss_s", "entry_loss_s"):
        assert g[k] == pytest.approx(e[k], abs=0.01), k
    for mine, exp in zip(g["brake_m"], e["brake_m"], strict=True):
        assert mine == pytest.approx(exp, abs=1), "début de freinage"
