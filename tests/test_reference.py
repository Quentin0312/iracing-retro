"""Tests du temps perdu par virage face à un pilote de référence (iretro/reference.py).

Lancer : python -m pytest tests/test_reference.py
"""
import json
import shutil
from dataclasses import replace

import pytest
from jsonschema import Draft202012Validator

from iretro import perf, reference
from iretro.formats import ANALYSE, COURSE, POSITIONS, REFERENCE_GAP, read_json
from iretro.formats.reference import ADDED_IN_1_1
from iretro.perf import donnees, synthetique

ME = 1


def car(idx, *laps, model=7, cls=1):
    """Voiture de course.json : une durée par tour, négative pour un tour non propre."""
    return {"car_idx": idx, "nom": f"P{idx}", "voiture_id": model, "classe_id": cls,
            "tours": [{"n": n, "temps_s": abs(s), "temps_officiel_s": None, "propre": s > 0}
                      for n, s in enumerate(laps, start=1)]}


def chosen(*others, mine=(100.0,)):
    ref = reference.choose_reference([car(ME, *mine), *others], ME, {v["car_idx"]: 1.0 for v in others})
    return ref and (ref["car_idx"], ref["gap_s"])


@pytest.mark.parametrize("others, expected", [
    ([car(2, 98.0), car(3, 98.9), car(4, 99.6)], (3, 1.1)),      # le plus proche de 1 s
    ([car(2, 99.7), car(3, 99.9)], (2, 0.3)),                    # tous très proches : le plus rapide
    ([car(2, 97.0), car(3, 95.0)], (2, 3.0)),                    # tous loin devant : le plus proche de moi
    ([car(2, 99.8), car(3, 98.2)], (2, 0.2)),                    # personne vers 1 s, égalité : le premier
    ([car(2, 100.0), car(3, 101.0)], None),                      # personne de plus rapide
    ([car(2, -99.0, 101.0)], None),                              # son tour rapide n'est pas propre
    ([car(2, 99.0, model=8), car(3, 98.0)], (3, 2.0)),           # autre voiture : écartée
    ([car(2, 99.0, model=None), car(3, 99.0, model=None, cls=2)], (2, 1.0)),  # modèle inconnu : la classe
    ([car(2)], None),
])
def test_choix_de_la_reference(others, expected):
    assert chosen(*others) == expected


def test_sans_tour_propre_pas_de_reference():
    assert chosen(car(2, 99.0), mine=(-100.0,)) is None


def test_pilote_presque_sans_donnees_pris_seulement_a_defaut():
    cars = [car(ME, 100.0), car(2, 99.0), car(3, 98.8)]
    pick = lambda covered: reference.choose_reference(cars, ME, covered)["car_idx"]  # noqa: E731
    assert pick({2: 0.0, 3: 1.0}) == 3      # le 2 a abandonné après un seul tour rapide
    assert pick({3: 0.8}) == 3              # le 2 est absent de l'analyse
    assert pick({2: 0.0, 3: 0.2}) == 2      # personne n'a assez de données : la règle de l'écart


def documents(ref_times, my_times=((10.0, 20.0), (10.2, 20.4)), my_clean=True):
    """course.json et analyse.json réduits à ce que la brique lit : deux virages, deux tours."""
    def timed(idx, laps):
        cols = list(zip(*laps))
        return {"car_idx": idx, "tours": {str(n): list(x) for n, x in enumerate(laps, start=1)},
                "virages": [{"virage": v, "passages_propres": len(c), "median_s": sum(c) / len(c)}
                            for v, c in zip(("V1", "V2"), cols)]}
    sign = 1 if my_clean else -1
    course = {"id": "c", "pilote": {"car_idx": ME},
              "voitures": [car(ME, *(sign * sum(x) for x in my_times)), car(2, *(sum(x) for x in ref_times))]}
    analyse = {"decoupage": {"virages": [{"id": "V1", "nom": "Cascades"}, {"id": "V2", "nom": None}]},
               "voitures": [timed(ME, my_times), timed(2, ref_times)]}
    return course, analyse


def test_ecarts_par_virage():
    doc = reference.build(*documents(((9.5, 19.9), (9.7, 20.1))))
    assert doc["reference"]["kind"] == "driver" and doc["reference"]["gap_s"] == pytest.approx(0.6)
    a, b = doc["corners"]
    assert (a["name"], b["name"]) == ("Cascades", "V2")
    assert (a["loss_s"], b["loss_s"]) == (0.5, 0.2)
    assert (a["best_lap_loss_s"], b["best_lap_loss_s"]) == (0.5, 0.1)
    assert doc["worst_corners"] == ["V1", "V2"]


def test_virage_ou_je_suis_plus_rapide_ou_bruit_non_mis_en_avant():
    doc = reference.build(*documents(((8.0, 21.0), (10.12, 21.2))))
    assert doc["corners"][1]["loss_s"] < 0
    assert doc["worst_corners"] == ["V1"]
    doc = reference.build(*documents(((9.95, 20.0), (10.15, 20.4))))
    assert doc["corners"][0]["loss_s"] == 0.05 and doc["worst_corners"] == []


def test_un_seul_passage_propre_ne_donne_pas_d_habitude():
    course, analyse = documents(((9.5, 19.9), (9.7, 20.1)))
    analyse["voitures"][1]["virages"][0]["passages_propres"] = 1
    a = reference.build(course, analyse)["corners"][0]
    assert a["loss_s"] is None and a["best_lap_loss_s"] == 0.5


def test_personne_de_plus_rapide_mon_meilleur_tour():
    doc = reference.build(*documents(((11.0, 21.0), (11.0, 21.0))))
    assert (doc["reference"]["kind"], doc["reference"]["car_idx"], doc["reference"]["gap_s"]) == ("my_best_lap", ME, 0.0)
    assert [c["loss_s"] for c in doc["corners"]] == [0.1, 0.2]      # mon habitude contre mon meilleur tour
    assert [c["best_lap_loss_s"] for c in doc["corners"]] == [0.0, 0.0]


def test_aucun_tour_propre():
    doc = reference.build(*documents(((9.0, 19.0), (9.0, 19.0)), my_clean=False))
    assert doc["reference"] is None and doc["worst_corners"] == []
    assert all(c["loss_s"] is None and c["best_lap_loss_s"] is None for c in doc["corners"])
    assert "aucun tour propre" in reference.summary(doc)


def test_fichier_conforme_et_somme_des_virages(tmp_path, capsys):
    folder = tmp_path / "courses" / "perf_synthetique"
    synthetique.ecrire(folder)
    perf.analyser_dossier(folder)
    before = (ANALYSE.path(folder).read_bytes(), COURSE.path(folder).read_bytes())
    assert reference.main([str(folder)]) == 0
    assert "référence" in capsys.readouterr().out
    doc = read_json(REFERENCE_GAP.path(folder))
    schema = json.loads(REFERENCE_GAP.schema.read_text(encoding="utf-8"))
    assert list(Draft202012Validator(schema).iter_errors(doc)) == []
    assert sum(c["best_lap_loss_s"] for c in doc["corners"]) == pytest.approx(doc["reference"]["gap_s"], abs=0.02)
    assert before == (ANALYSE.path(folder).read_bytes(), COURSE.path(folder).read_bytes())


@pytest.fixture(scope="module")
def race(tmp_path_factory):
    """La course synthétique, avec ses positions : (document, course synthétique, dossier)."""
    folder = tmp_path_factory.mktemp("courses") / "perf_synthetique"
    s = synthetique.ecrire(folder)
    perf.analyser_dossier(folder)
    return reference.analyse_folder(folder), s, folder


@pytest.fixture
def race_folder(race):
    return race[2]


def test_ecart_metre_par_metre(race):
    """La courbe suit l'écart exact, et finit sur l'écart au tour."""
    doc, s, _ = race
    gap, me, ref = doc["lap_gap"], doc["me"], doc["reference"]
    assert ref["kind"] == "driver" and gap["lap_pct"][0] == 0 and gap["lap_pct"][-1] == 1
    assert len(gap["lap_pct"]) == synthetique.LONGUEUR_M / reference.STEP_M + 1
    assert all(len(gap[k]) == len(gap["lap_pct"]) for k in ("gap_s", "my_speed_kmh", "ref_speed_kmh"))

    def elapsed(car, lap, pct):
        return s.instant(car["car_idx"], lap - 1 + pct) - s.instant(car["car_idx"], lap - 1)
    for pct, seconds in zip(gap["lap_pct"], gap["gap_s"]):
        exact = elapsed(me, me["best_lap"]["n"], pct) - elapsed(ref, ref["best_lap"]["n"], pct)
        assert seconds == pytest.approx(exact, abs=0.02), pct
    assert gap["gap_s"][-1] == pytest.approx(ref["gap_s"], abs=0.01)


def test_les_morceaux_font_le_tout(race):
    doc = race[0]
    assert sum(c["best_lap_loss_s"] for c in doc["corners"]) == pytest.approx(doc["lap_gap"]["gap_s"][-1], abs=0.005)
    for c in doc["corners"]:
        assert c["best_lap_entry_loss_s"] + c["best_lap_exit_loss_s"] == pytest.approx(c["best_lap_loss_s"], abs=1e-6)
        if c["loss_s"] is not None:
            assert c["entry_loss_s"] + c["exit_loss_s"] == pytest.approx(c["loss_s"], abs=1e-6)


def test_freinage_et_vitesses_de_chacun(race):
    """Au V3, le plus lent, tout le monde freine à chaque passage ; ma voiture y est la plus lente."""
    doc = race[0]
    v3 = doc["corners"][2]
    assert v3["my_brakings"] == v3["my_clean_passes"] and v3["ref_brakings"] == v3["ref_clean_passes"]
    assert 20 < v3["my_brake_m"] < 200 and 20 < v3["ref_brake_m"] < 200
    assert v3["my_min_speed_kmh"] < v3["ref_min_speed_kmh"] < v3["ref_exit_speed_kmh"]


def test_courbes_de_vitesse_au_meme_endroit(race):
    """Nos deux vitesses habituelles autour du point le plus lent, d'accord avec les chiffres du virage."""
    v3 = race[0]["corners"][2]
    speed = v3["speed"]
    assert len(speed["my_kmh"]) == len(speed["ref_kmh"]) <= reference.CURVE_POINTS + 2
    metres = [speed["from_m"] + i * speed["step_m"] for i in range(len(speed["my_kmh"]))]
    longest = max(v3["my_brake_m"], v3["ref_brake_m"])
    assert metres[0] <= -longest and metres[-1] == pytest.approx(0.7 * -metres[0], rel=0.1) and any(abs(m) < 0.01 for m in metres)
    for who in ("my", "ref"):
        assert min(speed[f"{who}_kmh"]) == pytest.approx(v3[f"{who}_min_speed_kmh"], abs=3)
        assert speed[f"{who}_kmh"][0] > v3[f"{who}_min_speed_kmh"] + 30


def test_sans_positions_le_virage_entier_seulement():
    doc = reference.build(*documents(((9.5, 19.9), (9.7, 20.1))))
    assert doc["lap_gap"] is None
    assert all(c[k] is None for c in doc["corners"] for k in ("entry_loss_s", "my_brake_m", "ref_min_speed_kmh", "speed"))


def loaded(folder):
    return COURSE.load(folder), ANALYSE.load(folder), donnees.charger(folder)


def test_circuit_sans_point_lent(race_folder):
    """Un ovale : un seul tronçon, sans apex. Ni entrée ni freinage, mais la courbe et le temps restent."""
    course, analyse, data = loaded(race_folder)
    analyse["decoupage"]["virages"] = [{**analyse["decoupage"]["virages"][0], "debut_pct": 0.0, "fin_pct": 1.0, "apex_pct": None}]
    doc = reference.build(course, analyse, data)
    (c,) = doc["corners"]
    assert doc["lap_gap"] and c["loss_s"] is not None and c["my_min_speed_kmh"] > 0
    assert c["entry_loss_s"] is c["my_brake_m"] is c["speed"] is None


def test_longueur_inconnue_rien_plutot_que_zero(race_folder):
    course, analyse, data = loaded(race_folder)
    doc = reference.build(course, analyse, replace(data, longueur_m=None))
    assert doc["lap_gap"] is None
    for c in doc["corners"]:
        assert all(c[f"{who}_{k}"] is None for who in ("my", "ref")
                   for k in ("brake_m", "brakings", "min_speed_kmh", "exit_speed_kmh"))
        assert c["speed"] is None
        assert c["best_lap_entry_loss_s"] is not None      # les temps ne dépendent pas de la longueur


def test_circuit_trop_long_pas_de_freinage(race_folder):
    course, analyse, data = loaded(race_folder)
    c = reference.build(course, analyse, replace(data, longueur_m=20_000.0))["corners"][2]
    assert c["my_brake_m"] is c["my_brakings"] is None and c["my_min_speed_kmh"] > 0


def test_positions_illisibles_echec_a_retenter(race_folder, tmp_path):
    folder = tmp_path / "abimee"
    shutil.copytree(race_folder, folder)
    REFERENCE_GAP.path(folder).unlink()
    POSITIONS.path(folder).write_bytes(b"tronque")
    assert reference.main([str(folder)]) == 1 and not REFERENCE_GAP.path(folder).exists()
    POSITIONS.path(folder).unlink()                        # absentes : on fait sans
    assert reference.main([str(folder)]) == 0 and REFERENCE_GAP.load(folder)["lap_gap"] is None


def test_un_fichier_1_0_se_lit_encore(tmp_path):
    doc = reference.build(*documents(((9.5, 19.9), (9.7, 20.1))))
    old = {**{k: v for k, v in doc.items() if k != "lap_gap"}, "format": REFERENCE_GAP.name, "version": "1.0",
           "corners": [{k: v for k, v in c.items() if k not in (*ADDED_IN_1_1, "speed")} for c in doc["corners"]]}
    REFERENCE_GAP.path(tmp_path).write_text(json.dumps(old), encoding="utf-8")
    read = REFERENCE_GAP.load(tmp_path)
    assert read["lap_gap"] is None and read["corners"][0]["my_brake_m"] is read["corners"][0]["speed"] is None
    assert read["corners"][0]["loss_s"] == 0.5
    assert not reference.is_up_to_date(tmp_path)          # à refaire à la prochaine analyse


def test_course_non_analysee(tmp_path, capsys):
    assert reference.main([str(tmp_path)]) == 1
    assert "Échec" in capsys.readouterr().err
