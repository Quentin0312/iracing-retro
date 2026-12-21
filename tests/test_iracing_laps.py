"""Tests du verdict d'iRacing tour par tour (iretro/iracing_laps.py) et de son usage
par l'extraction : le « tour propre » suit le jugement d'iRacing.

Lancer : python -m pytest tests/test_iracing_laps.py
"""
import json

from jsonschema import Draft202012Validator

from iretro import course_data, iracing_laps, simulate
from iretro.formats import COURSE, IRACING_LAPS

from .test_course_data import course_de, make_course

# lignes de results/lap_data telles que les renvoie le service de données d'iRacing
ROWS = [
    {"lap_number": 0, "flags": 0, "incident": False, "session_time": 416687, "lap_time": -1, "lap_events": []},
    {"lap_number": 1, "flags": 8192, "incident": False, "session_time": 1537086, "lap_time": 1120399,
     "lap_events": ["first lap"]},
    {"lap_number": 4, "flags": 4, "incident": True, "session_time": 4717146, "lap_time": 1078912,
     "lap_events": ["off track"]},
    {"lap_number": 5, "flags": 2375, "incident": True, "session_time": 5367833, "lap_time": -1,
     "lap_events": ["invalid", "pitted", "off track", "car contact", "discontinuity", "tow"]},
]


def valide(doc):
    schema = json.loads(IRACING_LAPS.schema.read_text(encoding="utf-8"))
    errors = list(Draft202012Validator(schema).iter_errors(doc))
    assert not errors, [e.message for e in errors[:5]]


def test_lignes_du_service_de_donnees():
    laps = [x for x in map(iracing_laps.lap_entry, ROWS) if x]
    assert [x["n"] for x in laps] == [1, 4, 5]          # la ligne 0 (la grille) n'est pas un tour
    assert laps[1] == {"n": 4, "end_s": 471.7146, "time_s": 107.8912, "flags": 4, "events": ["off_track"],
                       "incident": True}
    assert laps[2]["time_s"] is None and "car_contact" in laps[2]["events"]
    assert [iracing_laps.counts_for_best_lap(x) for x in laps] == [True, False, False]


def test_evenements_tires_des_bits_sans_lap_events():
    assert iracing_laps.events_from_flags(2375) == ["invalid", "pitted", "off_track", "car_contact",
                                                    "discontinuity", "tow"]
    assert iracing_laps.events_from_flags(288) == ["contact", "discontinuity"]   # contact avec le mur
    lap = iracing_laps.lap_entry({"lap_number": 3, "flags": 64, "lap_time": 1065232})
    assert lap["events"] == ["car_contact"] and lap["incident"]   # contact 0x : incident tout de même
    assert not iracing_laps.lap_entry({"lap_number": 3, "flags": 0, "lap_time": 1065232})["incident"]


def test_reponses_rassemblees_et_ligne_de_commande(tmp_path):
    reponses = {"results": {"subsession_id": 12345678, "session_results": [
        {"simsession_number": -1, "results": []},
        {"simsession_number": 0, "results": [{"cust_id": 900010, "display_name": "Moi", "incidents": 7}]}]},
        "laps": {"900010": ROWS}}
    doc = iracing_laps.from_responses(reponses)
    valide(doc)
    (d,) = doc["drivers"]
    assert (doc["subsession_id"], d["cust_id"], d["incidents"], len(d["laps"])) == (12345678, 900010, 7, 3)
    src = tmp_path / "reponses.json"
    src.write_text(json.dumps(reponses), encoding="utf-8")
    course = tmp_path / "courses" / "c"
    assert iracing_laps.main([str(course), str(src)]) == 0
    assert IRACING_LAPS.load(course)["drivers"][0]["laps"][1]["events"] == ["off_track"]


def test_tours_rapproches_par_l_heure_de_passage():
    """Après un remorquage, iRacing compte des tours non parcourus : on rapproche par l'heure."""
    laps = [{"n": 3, "end_s": 460.0}, {"n": 4, "end_s": 610.0}, {"n": 5, "end_s": 717.5}]
    assert iracing_laps.lap_ending_at(laps, 717.0)["n"] == 5
    assert iracing_laps.lap_ending_at(laps, 650.0) is None
    assert iracing_laps.lap_ending_at([{"n": 1, "end_s": None}], 100.0) is None


# ---------------------------------------------------------------- dans course.json

def _verdict(cars, folder, events_by_car_lap, subsession=222, incidents=None):
    """iracing_laps.json pour la course simulée : un tour par passage de ligne de chaque voiture."""
    drivers = []
    for idx, car in cars.items():
        laps = []
        for lap in car["tours"]:
            ev = events_by_car_lap.get((idx, lap["n"]), [])
            laps.append({"n": lap["n"], "end_s": lap["fin_s"] + 0.01, "time_s": lap["temps_s"], "flags": 0,
                         "events": ev, "incident": any(e in iracing_laps.INCIDENT_EVENTS for e in ev)})
        drivers.append({"cust_id": 1000 + idx, "name": car["nom"], "incidents": (incidents or {}).get(idx), "laps": laps})
    IRACING_LAPS.write(folder, {"subsession_id": subsession, "simsession_number": 0, "drivers": drivers})


def test_le_verdict_d_iracing_fait_foi(tmp_path):
    """Un contact sans sortie de piste exclut le tour ; un relevé hors piste qu'iRacing ne
    compte pas ne l'exclut plus ; les incidents viennent des résultats officiels."""
    sc = simulate.clean_scenario()
    c, cars = course_de(tmp_path, sc)
    folder = tmp_path / "courses" / "course"
    assert all(lap["clean_source"] in ("best_lap", "replay") and lap["incident_events"] is None
               for lap in cars[1]["tours"])
    _verdict(cars, folder, {(1, 3): ["car_contact"], (1, 5): ["contact"]}, incidents={1: 4})
    assert not course_data.is_up_to_date(folder)       # le verdict est une entrée de l'extraction
    c = course_data.extraire(folder, say=lambda *_: None)
    tours = next(v for v in c["voitures"] if v["car_idx"] == 1)["tours"]
    assert [lap["clean_source"] for lap in tours] == ["iracing"] * len(tours)
    assert tours[2]["incident_events"] == ["car_contact"] and not tours[2]["propre"]
    assert tours[4]["incident_events"] == ["contact"] and not tours[4]["propre"]
    assert tours[3]["incident_events"] == [] and tours[3]["propre"]
    assert not tours[0]["propre"]                      # le premier tour reste à part
    car1 = next(v for v in c["voitures"] if v["car_idx"] == 1)
    assert car1["incidents"] == 4 and car1["resume"]["tours_propres"] == sc.laps - 3
    assert c["fichiers"]["iracing_laps"] == "courses/course/iracing_laps.json"


def test_releve_hors_piste_ignore_si_iracing_ne_le_compte_pas(tmp_path):
    folder, _ = make_course(tmp_path)
    c = course_data.extraire(folder, say=lambda *_: None)
    cars = {v["car_idx"]: v for v in c["voitures"]}
    me = c["pilote"]["car_idx"]
    assert cars[me]["tours"][3]["hors_piste"] and not cars[me]["tours"][3]["propre"]   # tête-à-queue au tour 4
    _verdict(cars, folder, {})
    c2 = course_data.extraire(folder, say=lambda *_: None)
    lap4 = next(v for v in c2["voitures"] if v["car_idx"] == me)["tours"][3]
    assert lap4["hors_piste"] and lap4["propre"] and lap4["clean_source"] == "iracing"


def test_verdict_d_une_autre_course_ignore(tmp_path):
    c, cars = course_de(tmp_path, simulate.clean_scenario())
    folder = tmp_path / "courses" / "course"
    _verdict(cars, folder, {(1, 3): ["car_contact"]}, subsession=999)
    c = course_data.extraire(folder, say=lambda *_: None)
    assert c["fichiers"]["iracing_laps"] is None
    assert all(lap["clean_source"] != "iracing" for v in c["voitures"] for lap in v["tours"])


def test_meilleur_tour_d_iracing_tranche_sans_verdict(tmp_path):
    """Sans iracing_laps.json : un tour plus rapide que le meilleur d'avant mais que
    CarIdxBestLapTime ne retient pas a été écarté par iRacing, même sans relevé hors piste."""
    sc = simulate.clean_scenario()

    def meilleur_tour(header, rows):
        for row in rows:
            lapc = row["CarIdxLapCompleted"]
            # temps au tour qui baissent ; le tour 4 de la voiture 1 (le plus rapide jusque-là) n'est pas retenu
            row["CarIdxLastLapTime"] = [91.0 - 0.1 * n if n > 0 else -1.0 for n in lapc]
            row["CarIdxBestLapTime"] = [(91.0 - 0.1 * (3 if (i == 1 and n >= 4) else n)) if n > 0 else -1.0
                                        for i, n in enumerate(lapc)]
        return header, rows

    _, cars = course_de(tmp_path, sc, meilleur_tour)
    tours = cars[1]["tours"]
    assert tours[3]["clean_source"] == "best_lap" and not tours[3]["propre"]
    assert tours[2]["clean_source"] == "best_lap" and tours[2]["propre"]
    assert all(lap["clean_source"] == "best_lap" and lap["propre"] for lap in cars[2]["tours"][1:])


def test_course_json_1_2_relu():
    doc = COURSE.check({"format": "iretro.course", "version": "1.2", "iracing": {}, "fichiers": {"trace": "t"},
                        "voitures": [{"car_idx": 0, "tours": [{"n": 1, "propre": False}], "resume": {},
                                      "unfinished_lap": None}]})
    lap = doc["voitures"][0]["tours"][0]
    assert lap["incident_events"] is None and lap["clean_source"] is None
    assert doc["fichiers"]["iracing_laps"] is None


def test_tour_egal_au_meilleur_laisse_trancher_le_replay(tmp_path):
    """Un tour égal au meilleur d'avant ne change pas CarIdxBestLapTime, qu'iRacing l'ait
    retenu ou non : le meilleur tour ne tranche pas, le relevé du replay décide."""
    def egalite(header, rows):
        for row in rows:
            lapc = row["CarIdxLapCompleted"]
            row["CarIdxLastLapTime"] = [(90.0 if n >= 3 else 91.0 - 0.1 * n) if n > 0 else -1.0 for n in lapc]
            row["CarIdxBestLapTime"] = [(90.0 if n >= 3 else 91.0 - 0.1 * n) if n > 0 else -1.0 for n in lapc]
        return header, rows

    _, cars = course_de(tmp_path, simulate.clean_scenario(), egalite)
    tours = cars[1]["tours"]
    assert tours[2]["clean_source"] == "best_lap"            # 90.0 : nouveau meilleur, retenu
    assert all(lap["clean_source"] == "replay" for lap in tours[3:])   # égaux au meilleur
