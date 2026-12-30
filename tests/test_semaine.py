"""Tests du bilan de la semaine (iretro/semaine), sur la semaine synthétique
(iretro/semaine/synthetique.py : 3 courses où je progresse, V3 faible, V5 fort),
et des enchaînements et de la progression ajoutés à iretro.perf.

Lancer : python -m pytest tests
"""
import json
import os
import shutil
from pathlib import Path

import pytest

from iretro import perf, semaine
from iretro.perf import analyse, progression
from iretro.semaine import donnees, moments, synthetique
from iretro.semaine.evenements import mes_erreurs, zones_de_depassement
from iretro.semaine.evolution import evolution
from iretro.semaine.valeurs import ma_voiture
from iretro.semaine.virages import passages_par_virage
from iretro.semaine.__main__ import main as semaine_main

CLE = synthetique.CLE


@pytest.fixture(scope="module")
def sem(tmp_path_factory):
    racine = tmp_path_factory.mktemp("semaine")
    synthetique.ecrire(racine)
    doc = semaine.calculer(racine, CLE)
    return racine, doc


def test_regroupement_par_semaine(sem, tmp_path):
    racine, doc = sem
    assert semaine.lister(racine) == {CLE: ["semaine_synth_1", "semaine_synth_2", "semaine_synth_3"]}
    assert semaine.cle_de(racine / "courses" / "semaine_synth_2") == CLE
    assert doc["semaine"]["nb_courses"] == 3 and doc["avertissements"] == []
    # course hors saison : semaine ISO du calendrier
    assert donnees.cle_semaine({"date": "2026-12-19T17:40:18", "circuit": {"id": 1}, "voiture": {"id": 2}}) \
        == "2026-W51_1-2"
    # iRacing donne la saison 0 et la semaine 0 à toutes les courses hors série, quelle que soit leur date
    hors_serie = {"cles": {"week_end": "0-0", "combo": "1-2"}}
    assert [donnees.cle_semaine({**hors_serie, "date": d}) for d in ("2026-10-20T20:00:00", "2026-12-19T17:40:18")] \
        == ["2026-W43_1-2", "2026-W51_1-2"]
    # du mardi au lundi, comme partout dans l'appli, et sans coupure au 1er janvier
    assert [donnees.cle_semaine({**hors_serie, "date": d}) for d in (
        "2026-12-21T20:00:00", "2026-12-22T20:00:00", "2026-12-29T20:00:00", "2027-01-01T20:00:00", "2027-01-04T20:00:00")] \
        == ["2026-W51_1-2", "2026-W52_1-2", "2026-W53_1-2", "2026-W53_1-2", "2026-W53_1-2"]


def test_carte_des_virages(sem):
    _, doc = sem
    par = {v["id"]: v for v in doc["carte"]["virages"]}
    assert len(par) == 7 and all(v["carte"] for v in par.values())
    assert par["V3"]["couleur"] == "rouge" and par["V3"]["intensite"] == 1.0
    assert par["V5"]["couleur"] == "vert"
    assert par["V3"]["passages_propres"] == 21                     # 7 par course (pas le tour 1)
    assert par["V4"]["passages_propres"] == 18                     # et pas la sortie de piste au V4 du tour 4
    for v in par.values():
        assert v["perte_par_tour_s"] == pytest.approx(v["perte_moyenne_s"] + max(0, v["ecart_a_rythme_egal_s"]),
                                                      abs=0.002)
    assert doc["carte"]["trace"] == "courses/semaine_synth_3/circuit.json"


def test_passages_du_meilleur_au_pire(sem):
    _, doc = sem
    ps = doc["passages"]["V3"]
    propres = [p for p in ps if p["propre"]]
    assert [p["temps_s"] for p in propres] == sorted(p["temps_s"] for p in propres)
    assert ps.index(propres[-1]) < ps.index(next(p for p in ps if not p["propre"])), "propres d'abord"
    assert {p["course"] for p in ps} == {"semaine_synth_1", "semaine_synth_2", "semaine_synth_3"}
    assert propres[0]["rang"] == 1 and propres[0]["ecart_meilleur_s"] == 0
    assert doc["carte"]["virages"][2]["meilleur_passage"] == propres[0]["id"]
    assert doc["carte"]["virages"][2]["pire_passage"] == propres[-1]["id"]
    v = propres[0]["videos"][0]
    assert v["fichier"].startswith(f"courses/{propres[0]['course']}/")
    assert v["debut_video_s"] == pytest.approx(propres[0]["debut_s"] - 12.0, abs=0.001)


def test_un_passage_par_les_stands_ne_compte_pas():
    def passage(lap, seconds, pit):
        return {"id": f"V1-T{lap}", "virage": "V1", "tour": lap, "temps_s": seconds, "propre": not pit, "stand": pit}

    race = donnees.CourseSemaine("c1", None, {}, {"passages": [passage(2, 5.2, False), passage(3, 149.6, True)]}, None)
    assert [p["tour"] for p in passages_par_virage([race], {"c1"}, [{"id": "V1"}])["V1"]] == [2]


def test_la_piste_annoncee_ne_remplace_pas_celle_de_la_course():
    course = {"conditions": {"piste_c": 33.0, "air_c": 18.0}}   # aucune moyenne mesurée
    context = evolution([donnees.CourseSemaine("c1", None, course, None, None)])["courses"][0]["contexte"]
    assert (context["piste_c"], context["air_c"]) == (None, 18.0)


def test_moi_face_aux_autres(sem):
    _, doc = sem
    c = doc["comparaison"]
    assert c["points_faibles"] == ["V3"] and c["points_forts"] == ["V5"]
    v5 = next(e for e in c["virages"] if e["virage"] == "V5")
    assert v5["courses"] == 3 and len(v5["par_course"]) == 3 and v5["plus_rapide_que"] == 100.0
    assert v5["meilleur_semaine_pilote"] == "Léo Leader"


def test_evolution_et_progression(sem):
    _, doc = sem
    evo = doc["evolution"]
    meilleurs = [e["meilleur_tour_s"] for e in evo["courses"]]
    assert meilleurs == sorted(meilleurs, reverse=True), "je progresse d'une course à l'autre"
    assert evo["tendance"]["gain_s"] == pytest.approx(meilleurs[0] - meilleurs[-1], abs=0.001)
    ctx = evo["courses"][0]["contexte"]
    assert ctx["mes_incidents"] == 4 and ctx["piste_c"] == 25 and ctx["partants"] == 8
    assert "irating" not in json.dumps(doc).lower()
    p = doc["progression"]
    assert p["tour"]["sens"] == "progres" and p["tour"]["tendance_s_par_course"] < 0
    assert p["plus_grand_progres"] is not None and p["plus_grand_recul"] is None
    assert len(p["virages"]) == 7 and len(p["enchainements"]) == 14


def test_enchainements(sem):
    _, doc = sem
    e = doc["enchainements"]
    assert len(e["liste"]) == 14                                   # 7 suites de 2 et 7 de 3 virages
    assert "V5" in next(x for x in e["liste"] if x["id"] == e["meilleur"])["virages"]
    assert "V3" in next(x for x in e["liste"] if x["id"] == e["a_travailler"])["virages"]
    for x in e["liste"]:
        assert x["perte_enchainement_s"] >= -0.002, "un passage continu ne bat pas la somme des meilleurs"


def test_zones_de_depassement(sem):
    _, doc = sem
    d = doc["depassements"]
    assert d["gagnes"] == 4 and d["perdus"] == 1 and d["non_places"] == 0
    par = {v["virage"]: v for v in d["virages"]}
    assert par["V5"]["gagnes"] == 4 and par["V3"]["perdus"] == 1
    for x in d["liste"]:
        assert x["carte"] is not None and x["videos"]
        apex = next(v["apex_pct"] for v in doc["carte"]["virages"] if v["id"] == x["virage"])
        assert abs(x["pct"] - apex) < 0.01


def test_faits_et_action(sem):
    _, doc = sem
    f = {x["id"]: x for x in doc["faits"]}
    assert f["volume"]["valeurs"]["tours"] == 24 and f["volume"]["valeurs"]["km"] == 96.0
    assert f["course_la_plus_propre"]["valeurs"]["course"] == "semaine_synth_2"
    assert f["pire_virage"]["valeurs"]["virage"] == "V3"
    assert f["meilleur_virage"]["valeurs"]["virage"] == "V5"
    assert f["meilleur_tour"]["valeurs"]["course"] == "semaine_synth_3" and f["meilleur_tour"]["videos"]
    assert {"progression", "meilleur_enchainement", "virage_en_progres", "places"} <= set(f)
    a = doc["action_de_la_semaine"]
    assert a["id"] == "semaine_synth_2/e06" and a["places_won"] == 1 and f["action_de_la_semaine"]["videos"]


def moment(id, places, cote, date="2026-12-19", debut=100.0, video=True, course="c1"):
    return {"id": id, "course": course, "date": date, "type": "overtake", "places_won": places, "side_by_side_s": cote,
            "debut_s": debut, "fin_s": debut + 10, "duree_s": 10.0, "video": {"fichier": "x"} if video else None}


def test_ordre_des_moments_de_la_semaine():
    """Les places gagnées, puis le temps côte à côte, puis le plus récent ; un moment sans vidéo ne passe devant
    un moment filmé que s'il n'y a rien d'autre."""
    def choisi(*ms):
        return moments.action_de_la_semaine(list(ms))["id"]
    longue, gagnee = moment("longue", 0, 25.0), moment("gagnee", 1, 0.5)
    assert choisi(longue, gagnee) == "gagnee"
    assert choisi(gagnee, moment("disputee", 1, 6.0)) == "disputee"
    assert choisi(gagnee, moment("recente", 1, 0.5, date="2026-12-20")) == "recente"
    assert choisi(gagnee, moment("invisible", 2, 9.0, video=False)) == "gagnee"
    assert choisi(moment("invisible", 2, 9.0, video=False)) == "invisible"
    assert moments.action_de_la_semaine([]) is None


def test_le_montage_garde_les_plus_beaux():
    ms = [moment(f"m{i}", 0, 5.0 + i, debut=100.0 * i) for i in range(5)] + [moment("perdue", -1, 30.0, debut=900.0)]
    pris = moments.montage_semaine(ms, ms[4])["moments"]
    assert [m["id"] for m in pris] == ["m2", "m3", "m4"]      # 3 par course, jamais une place perdue


def test_un_petit_duel_sans_place_gagnee_n_est_pas_dans_le_montage():
    ms = [moment("bref", 0, 2.4), moment("gagne", 1, 2.4, debut=200.0), moment("long", 0, 7.7, debut=300.0)]
    assert [m["id"] for m in moments.montage_semaine(ms, ms[1])["moments"]] == ["gagne", "long"]


def test_meilleur_tour_de_chaque_course(sem):
    """Chaque course dit quel tour est son meilleur, et où le revoir du début à la fin."""
    racine, doc = sem
    for e in doc["evolution"]["courses"]:
        moi = ma_voiture(donnees.lire_course(racine / "courses" / e["course"]).manifeste)
        tour = next(t for t in moi["tours"] if t["n"] == e["best_lap_n"])
        assert (tour.get("temps_officiel_s") or tour["temps_s"]) == pytest.approx(e["meilleur_tour_s"], abs=0.001)
        v = e["best_lap_videos"][0]
        assert v["fin_video_s"] - v["debut_video_s"] == pytest.approx(tour["fin_s"] - tour["debut_s"], abs=0.002)


def test_montage_de_la_semaine(sem):
    _, doc = sem
    m = doc["montage"]
    ms = m["moments"]
    assert ms and m["duree_s"] <= moments.MONTAGE_MAX_S and len(ms) <= moments.MONTAGE_MAX_MOMENTS
    assert sum(x["action_de_la_semaine"] for x in ms) == 1
    assert {x["kind"] for x in ms} <= {"start", "overtake", "battle", "close_finish", "avoidance"}
    for c in {x["course"] for x in ms}:
        assert sum(x["course"] == c for x in ms) <= moments.MONTAGE_MAX_PAR_COURSE
    assert [(x["date"], x["debut_s"]) for x in ms] == sorted((x["date"], x["debut_s"]) for x in ms)
    for x in ms:
        assert x["video"] and x["duree_s"] > 0
        assert x["video"]["fin_video_s"] - x["video"]["debut_video_s"] == pytest.approx(x["duree_s"], abs=0.002)
        # l'instant fort, d'où l'appli compte les secondes d'avant l'action
        assert x["video"]["peak_video_s"] - x["video"]["debut_video_s"] == pytest.approx(x["pic_s"] - x["debut_s"], abs=0.002)
    for a in ms:
        for b in ms:
            if a is not b and a["course"] == b["course"]:
                assert a["fin_s"] <= b["debut_s"] or b["fin_s"] <= a["debut_s"]


def test_decoupage_different_ecarte(sem, tmp_path):
    racine, _ = sem
    import shutil
    r2 = tmp_path / "r"
    shutil.copytree(racine / "courses", r2 / "courses")
    a = json.loads((r2 / "courses/semaine_synth_1/analyse.json").read_text(encoding="utf-8"))
    a["decoupage"]["virages"][1]["debut_pct"] += 0.01
    (r2 / "courses/semaine_synth_1/analyse.json").write_text(json.dumps(a), encoding="utf-8")
    os.remove(r2 / "courses/semaine_synth_2/analyse.json")
    doc = semaine.calculer(r2, CLE, ecrire=False)
    assert [c["virages"] for c in doc["calcul"]["courses"]] == [False, False, True]
    assert len(doc["avertissements"]) == 2
    assert len(doc["evolution"]["courses"]) == 3, "l'évolution garde toutes les courses"
    assert {p["course"] for p in doc["passages"]["V1"]} == {"semaine_synth_3"}
    # --analyser recalcule les analyses manquantes
    from iretro.semaine.__main__ import analyser_manquantes
    analyser_manquantes(r2, semaine.lister(r2)[CLE])
    doc = semaine.calculer(r2, CLE, ecrire=False)
    assert doc["calcul"]["courses"][1]["virages"]


def test_fichier_relu_et_a_jour(sem):
    racine, doc = sem
    relu = semaine.charger(racine, CLE)
    assert relu["format"] == "iretro.semaine" and relu["faits"] == doc["faits"]
    assert semaine.a_jour(racine, CLE)
    out = semaine.chemin(racine, CLE)
    vieux = (racine / "courses/semaine_synth_2/analyse.json").stat().st_mtime - 5
    os.utime(out, (vieux, vieux))                  # une analyse plus récente que le bilan
    assert not semaine.a_jour(racine, CLE)
    assert semaine_main(["--racine", str(racine), "--tout"]) == 0 and semaine.a_jour(racine, CLE)
    assert semaine_main(["--racine", str(racine), "--derniere"]) == 0
    assert semaine_main(["--racine", str(racine), "inconnue"]) == 1


# ---------------------------------------------------------------- iretro.perf : enchaînements et progression

def test_sequences_de_virages():
    assert analyse.sequences(3) == [(0, 1), (1, 2), (2, 0)]        # pas de suite de 3 sur 3 virages : c'est le tour
    assert (6, 0, 1) in analyse.sequences(7)


def test_enchainement_par_dessus_la_ligne():
    p = lambda v, n, t, ok=True: {"virage": v, "tour": n, "temps_s": t, "debut_s": 0, "fin_s": 0, "propre": ok}  # noqa
    passages = {2: [p("V1", 2, 10), p("V2", 2, 20), p("V3", 2, 30, ok=False)],
                3: [p("V1", 3, 11), p("V2", 3, 21), p("V3", 3, 31)],
                4: [p("V1", 4, 12), p("V2", 4, 22), p("V3", 4, 32, ok=False)]}
    out = analyse.enchainements_voiture(passages, [(2, 0), (0, 1, 2), (1, 2, 0)])
    assert [(f["tour"], f["temps_s"]) for f in out[0]] == [(3, 31 + 12)], "V3 du tour 3 puis V1 du tour 4"
    assert [(f["tour"], f["temps_s"]) for f in out[1]] == [(3, 63.0)], "tours 2 et 4 : V3 pas propre"
    assert [(f["tour"], f["temps_s"]) for f in out[2]] == [(3, 21 + 31 + 12)]


def test_progression_pure():
    a = lambda c, m: {"course": c, "resume": {"meilleur_tour_s": m, "tour_theorique_s": m - 1},  # noqa: E731
                      "tours": [{"temps_s": m, "propre": True}],
                      "virages": [{"virage": "V1", "median_s": m / 2, "meilleur_s": m / 2}]}
    p = progression.progression([a("x", 62.0), a("y", 61.5), a("z", 61.0)])
    assert p["tour"]["gain_s"] == 1.0 and p["tour"]["tendance_s_par_course"] == -0.5
    assert p["virages"][0]["sens"] == "progres" and p["plus_grand_progres"] == "V1"
    assert progression.progression([a("x", 62.0)])["tour"]["gain_s"] is None


def test_analyse_en_version_1_1():
    assert tuple(map(int, perf.VERSION.split("."))) >= (1, 1)   # enchainements depuis 1.1
    assert analyse.LONGUEURS_ENCHAINEMENT == (2, 3)


# ---------------------------------------------------------------- vue « La semaine » de l'appli


def test_la_vue_de_la_semaine_et_sa_liste(sem):
    """iretro.week_view : le bilan et le tracé, sans rien écrire ; la liste des semaines."""
    import json as _json

    from jsonschema import Draft202012Validator

    from iretro import week_view
    from iretro.formats import SCHEMAS_DIR

    racine, _ = sem
    schemas = {n: _json.loads((SCHEMAS_DIR / f"{n}.schema.json").read_text(encoding="utf-8"))
               for n in ("week-view", "week-list", "semaine")}
    fichier = semaine.chemin(racine, CLE)
    avant = fichier.stat().st_mtime_ns
    vue = _json.loads(_json.dumps(week_view.build(racine, CLE)))
    assert fichier.stat().st_mtime_ns == avant
    assert vue["key"] == CLE and vue["map"] is not None and len(vue["map"]["points"]) > 10
    for erreurs in (Draft202012Validator(schemas["week-view"]).iter_errors(vue),
                    Draft202012Validator(schemas["semaine"]).iter_errors(vue["week"])):
        assert not list(erreurs)
    assert set(vue["places"]) == {"semaine_synth_1", "semaine_synth_2", "semaine_synth_3"}
    assert all(place["finish"] and place["pace"] for place in vue["places"].values())
    liste = week_view.listing(racine)
    assert Draft202012Validator(schemas["week-list"]).is_valid(liste)
    assert {k: liste["weeks"][0]["season_week"][k] for k in ("year", "season", "week")} == {"year": 2027, "season": 1, "week": 1}
    assert [w["key"] for w in liste["weeks"]] == [CLE] and liste["weeks"][0]["races"] == 3
    assert week_view.build(racine, "inconnue") is None


def test_la_liste_des_semaines_ne_relit_que_les_courses_changees(sem, tmp_path, monkeypatch):
    from iretro import week_view
    from iretro.formats import COURSE, core
    racine = tmp_path / "retro"
    shutil.copytree(sem[0], racine)
    avant = week_view.listing(racine)
    lues = []
    lire = core.read_json
    monkeypatch.setattr(core, "read_json", lambda path: lues.append(Path(path).parent.name) or lire(path))
    assert week_view.listing(racine) == avant and lues == []

    derniere = semaine.lister(racine)[CLE][-1]
    course = COURSE.load(racine / "courses" / derniere)
    course["voiture"]["nom"] = "Autre voiture"
    COURSE.write(racine / "courses" / derniere, course)
    lues.clear()
    assert week_view.listing(racine)["weeks"][0]["car"] == "Autre voiture" and lues == [derniere]

    shutil.rmtree(racine / "courses" / derniere)
    assert week_view.listing(racine)["weeks"][0]["races"] == 2


def test_le_serveur_sert_la_liste_et_la_vue_de_la_semaine(sem, tmp_path):
    import json as _json
    import threading
    import urllib.error
    import urllib.request

    from iretro import server

    racine, _ = sem
    srv = server.make_server(racine, 0, tmp_path)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        liste = _json.load(urllib.request.urlopen(f"{base}/api/weeks"))
        assert [w["key"] for w in liste["weeks"]] == [CLE]
        vue = _json.load(urllib.request.urlopen(f"{base}/api/weeks/{CLE}"))
        assert vue["format"] == "iretro.week-view" and vue["week"]["cle"] == CLE
        with pytest.raises(urllib.error.HTTPError) as erreur:
            urllib.request.urlopen(f"{base}/api/weeks/inconnue")
        assert erreur.value.code == 404
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------- mes fautes et dépassements (events.json)

def test_mes_fautes_et_depassements_lus_dans_events_json():
    """Dépassements et fautes viennent d'events.json, tels que la brique des événements les juge : une
    place gagnée pendant l'incident que j'évite en est la conséquence (esquive), une place perdue
    pendant ma sortie de piste aussi, une voiture en perdition passée sans réaction ne compte pas."""
    m, ev = synthetique._moment, synthetique.evenement
    adv = {"car_idx": 6, "name": "Søren Holm"}
    autre = {"car_idx": 9, "name": "Mark Dawson"}
    evite = m("m1", "incident_evite", "Incident évité", 379, 391, 381.1, 4, 76, adv)
    esquive = m("m2", "depassement_gagne", "Dépassement", 374, 386, 382.2, 4, 60, adv, 3, 2, tags=["erreur_adverse"])
    cadeau = m("m3", "depassement_gagne", "Dépassement", 400, 412, 404.0, 4, 60, autre, 2, 1, tags=["erreur_adverse"])
    sortie = m("m4", "sortie_piste", "Sortie de piste", 485, 510, 491.3, 5, 86, None, 1, 6, tags=["perte_de_controle"])
    subi = m("m5", "depassement_perdu", "Dépassement subi", 485, 497, 493.4, 5, 50, adv, 1, 3, tags=["pendant_mon_incident"])
    propre = m("m6", "depassement_gagne", "Dépassement", 600, 612, 604.0, 6, 70, autre, 6, 5)
    touche = m("m7", "depassement_gagne", "Dépassement", 700, 712, 704.0, 7, 60, autre, 5, 4)
    pendant = m("m8", "depassement_perdu", "Dépassement subi", 380, 392, 383.0, 4, 50, autre, 2, 3)
    evenements = {"events": [ev(touche, counted=False, my_reaction="contact"), ev(pendant, caused_by="e1", counted=False),
        ev(evite, my_reaction="reaction"), ev(esquive, caused_by="e1", counted=False, my_reaction="reaction"),
        ev(cadeau, counted=False, my_reaction="none"), ev(sortie),
        ev(subi, caused_by="e4", counted=False), ev(propre)]}
    manifeste = {"date": "2026-12-19T17:40:18", "moments": [evite, esquive, cadeau, sortie, subi, propre, touche, pendant]}
    c = donnees.CourseSemaine(id="r", dossier=None, manifeste=manifeste, analyse=None, circuit=None, evenements=evenements)
    zones = zones_de_depassement([c], set(), [])
    dep = {d["id"]: d for d in zones["liste"]}
    assert dep["r/e2"]["avoided_incident"] and dep["r/e2"]["part_of"] == "e1"
    assert not dep["r/e3"]["avoided_incident"] and dep["r/e3"]["counted"] is False and dep["r/e3"]["my_reaction"] == "none"
    assert dep["r/e5"]["part_of"] == "e4" and dep["r/e5"]["tags"] == ["during_my_incident"]
    # avec un contact, l'incident est le mien : pas une esquive ; une place perdue pendant l'esquive non plus
    assert not dep["r/e7"]["avoided_incident"] and not dep["r/e8"]["avoided_incident"]
    # seuls les dépassements qui comptent sont comptés : le dernier, fait proprement
    assert (zones["gagnes"], zones["perdus"]) == (1, 0)
    fautes = mes_erreurs([c], set(), [])["list"]
    assert [(f["id"], f["kind"], f["lap"], f["position_before"], f["position_after"], f["part_of"]) for f in fautes] == \
        [("r/e4", "off_track", 5, 1, 6, None)]
    assert fautes[0]["start_s"] == 485 and fautes[0]["peak_s"] == 491.3 and fautes[0]["map"] is None


def test_sans_events_json_ni_depassement_ni_faute():
    manifeste = {"date": "2026-12-19T17:40:18", "moments": [
        synthetique._moment("m1", "depassement_gagne", "Dépassement", 374, 386, 382.2, 4, 60, None, 3, 2)]}
    c = donnees.CourseSemaine(id="r", dossier=None, manifeste=manifeste, analyse=None, circuit=None)
    assert zones_de_depassement([c], set(), [])["liste"] == [] and mes_erreurs([c], set(), [])["list"] == []


def test_une_course_sans_trace_ou_sans_evenements(sem, tmp_path):
    """Sans son tracé, les dépassements d'une course tombaient tous à la corde du virage : ils se placent sur celui de
    la semaine, le même circuit. Sans ses événements, elle manquait aux totaux sans que rien ne le dise."""
    racine = tmp_path / "retro"
    shutil.copytree(sem[0], racine)
    first, second = semaine.lister(racine)[CLE][:2]
    (racine / "courses" / first / "circuit.json").unlink()
    (racine / "courses" / second / "events.json").unlink()
    doc = semaine.calculer(racine, CLE, ecrire=False)
    seen, expected = ({d["id"]: d["carte"] for d in x["depassements"]["liste"]} for x in (doc, sem[1]))
    assert any(i.startswith(f"{first}/") for i in seen) and not any(i.startswith(f"{second}/") for i in seen)
    for i, place in seen.items():
        assert (place["x"], place["y"]) == pytest.approx((expected[i]["x"], expected[i]["y"]), abs=2)
    assert sem[1]["avertissements"] == [] and [a.split(" : ")[0] for a in doc["avertissements"]] == [second]


def _en_replays(source, racine, replays):
    """La même semaine, sa troisième course gardée dans plusieurs replays : {nom: mes tours qu'il montre}."""
    shutil.copytree(source, racine)
    entiere = racine / "courses" / "semaine_synth_3"
    for nom, tours in replays.items():
        dossier = racine / "courses" / nom
        shutil.copytree(entiere, dossier)
        docs = {f: json.loads((dossier / f).read_text(encoding="utf-8")) for f in ("course.json", "analyse.json", "events.json")}
        course, analyse_, evenements = docs.values()
        course.update(id=nom, date=f"2026-12-18T20:{30 + tours.stop}:00",
                      chrono={"depart_s": 100.0 * tours.start, "fin_trace_s": 100.0 * max(tours.stop, tours.start + 1) - 5},
                      session={"subsession_id": 333, "num_session_course": 2})
        resultat = course["resultat"]
        resultat["tours_course"] = 8
        miens = [t for t in course["voitures"][course["pilote"]["car_idx"]]["tours"] if t["n"] in tours]
        course["clips"] = []
        course["videos"]["course_entiere"]["segments"] = [
            {"fichier": f"courses/{nom}/course.mp4", "video_debut_s": miens[0]["debut_s"], "video_fin_s": miens[-1]["fin_s"]}] if miens else []
        for voiture in course["voitures"]:
            moi = voiture["car_idx"] == course["pilote"]["car_idx"]
            voiture["tours"] = [t for t in voiture["tours"] if t["n"] in tours]
            voiture.update(grille=resultat["grille"] if moi and 1 in tours else None, arrivee=resultat["arrivee"] if moi else None,
                           arrivee_officielle=None)
        analyse_.update(course=nom, passages=[p for p in analyse_["passages"] if p["tour"] in tours])
        evenements["events"] = [e for e in evenements["events"] if e["lap"] in tours]
        for f, doc in docs.items():
            (dossier / f).write_text(json.dumps(doc), encoding="utf-8")
    shutil.rmtree(entiere)
    return racine


def _compte(doc):
    """Ce que la semaine compte, sans dire d'où : courses, tours, places, dépassements, passages dans chaque virage."""
    faits = {f["id"]: f["valeurs"] for f in doc["faits"]}
    return (doc["semaine"]["nb_courses"], faits["volume"], faits["places"],
            {v: [(p["tour"], p["temps_s"], p["rang"]) for p in ps] for v, ps in doc["passages"].items()})


def test_course_rejointe_apres_une_coupure(sem, tmp_path):
    """Deux replays, chacun sa partie : tous mes passages comptent, dans une seule course, celle du replay qui a l'arrivée."""
    from iretro import week_view
    racine = _en_replays(sem[0], tmp_path / "retro", {"avant": range(1, 5), "apres": range(5, 9)})
    doc = semaine.calculer(racine, CLE)
    assert _compte(doc) == _compte(sem[1]) and semaine.a_jour(racine, CLE)
    ligne, entiere = doc["evolution"]["courses"][-1], sem[1]["evolution"]["courses"][-1]
    assert [v["fichier"] for v in ligne["best_lap_videos"]] == [f"courses/{'avant' if ligne['best_lap_n'] < 5 else 'apres'}/course.mp4"]
    memes = ("grille", "arrivee", "tours_propres", "meilleur_tour_s", "best_lap_n", "tour_moyen_s", "regularite_s", "ecart_meilleur_tour_s")
    assert ligne["course"] == "apres" and [ligne[k] for k in memes] == [entiere[k] for k in memes]
    assert doc["progression"]["courses"] == ["semaine_synth_1", "semaine_synth_2", "apres"]
    vue = week_view.build(racine, CLE)
    assert vue["places"]["apres"] == week_view.build(sem[0], CLE)["places"]["semaine_synth_3"] and len(vue["places"]) == 3
    assert {p["course"] for p in doc["passages"]["V1"]} == {"semaine_synth_1", "semaine_synth_2", "avant", "apres"}
    assert week_view.listing(racine)["weeks"][0]["races"] == 3


def test_course_rejointe_sans_y_boucler_un_tour(sem, tmp_path):
    """Le second replay n'a aucun tour à moi, mais il a l'arrivée : il compte aussi."""
    racine = _en_replays(sem[0], tmp_path / "retro", {"avant": range(1, 5), "apres": range(9, 9)})
    course = json.loads((racine / "courses" / "apres" / "course.json").read_text(encoding="utf-8"))
    course["voitures"][course["pilote"]["car_idx"]]["arrivee"] = 7
    (racine / "courses" / "apres" / "course.json").write_text(json.dumps(course), encoding="utf-8")
    doc = semaine.calculer(racine, CLE)
    ligne = doc["evolution"]["courses"][-1]
    assert doc["semaine"]["nb_courses"] == 3
    assert (ligne["course"], ligne["grille"], ligne["arrivee"], ligne["tours_propres"]) == ("apres", 5, 7, 2)


@pytest.mark.parametrize("filmes, garde", [(["bref"], "bref"), (["bref", "long"], "long"), ([], "long")])
def test_course_analysee_depuis_deux_replays(sem, tmp_path, filmes, garde):
    """Un replay qui n'apprend rien de plus ne compte pas ; à tours égaux reste celui qui est filmé, puis le plus long."""
    from iretro.formats import COURSE, FULL_RACE
    racine = _en_replays(sem[0], tmp_path / "retro", {"debut": range(1, 4), "long": range(1, 9), "bref": range(1, 9)})
    course = COURSE.load(racine / "courses" / "long")
    course["chrono"]["fin_trace_s"] += 100
    COURSE.write(racine / "courses" / "long", course)
    for nom in filmes:
        FULL_RACE.write(racine / "courses" / nom, {"segments": [{"fichier": "course.mp4", "debut_s": 1.0, "fin_s": 800.0}]})
        (racine / "courses" / nom / "course.mp4").write_bytes(b"x")
    doc = semaine.calculer(racine, CLE)
    assert _compte(doc) == _compte(sem[1]) and semaine.a_jour(racine, CLE)
    assert [c["id"] for c in doc["calcul"]["courses"]] == ["semaine_synth_1", "semaine_synth_2", garde]


def test_course_dont_deux_replays_se_recouvrent(sem, tmp_path):
    """Course longue : enregistrée en route, puis à la fin, où la mémoire du replay n'en a plus le début."""
    racine = _en_replays(sem[0], tmp_path / "retro", {"debut": range(1, 6), "fin": range(3, 9)})
    doc = semaine.calculer(racine, CLE)
    assert _compte(doc) == _compte(sem[1])
    assert {p["tour"] for p in doc["passages"]["V1"] if p["course"] == "debut"} == {1, 2}


def test_bilan_1_x_recalcule(sem):
    """Un semaine.json 1.x n'est plus lu (2.0 : dépassements et fautes d'events.json) : l'appli le recalcule."""
    from iretro.formats import SEMAINE, write_json
    racine, doc = sem
    vieux = json.loads(json.dumps(doc))
    vieux["version"] = "1.1"
    assert not SEMAINE.accepts(vieux)
    write_json(semaine.chemin(racine, CLE), vieux)   # tel qu'un outil 1.1 l'aurait écrit
    assert not semaine.a_jour(racine, CLE)
    semaine.calculer(racine, CLE)
    assert semaine.a_jour(racine, CLE)


def test_sortie_de_piste_pendant_une_esquive_sur_la_carte():
    """Elle se lit dans l'esquive, avec les places qu'elle m'a coûtées ; sans dépassement, elle reste seule."""
    def ev(n, kind, places, caused_by=None, **more):
        return {"id": n, "kind": kind, "start_s": 100, "end_s": 110, "peak_s": 105 + int(n[1:]) / 10, "lap": 2,
                "position_before": places[0], "position_after": places[1], "caused_by": caused_by, **more}
    dodge = ev("e1", "avoidance", (None, None), my_reaction="reaction")
    off = ev("e3", "off_track", (9, 12), "e1")
    passing = ev("e2", "overtake", (10, 9), "e1", counted=False, my_reaction="reaction")

    def week(*events):
        c = donnees.CourseSemaine(id="r", dossier=None, manifeste={}, analyse=None, circuit=None, evenements={"events": list(events)})
        return zones_de_depassement([c], set(), [])["liste"], mes_erreurs([c], set(), [])["list"]

    (seen,), (fault,) = week(dodge, passing, off)
    assert (seen["position_avant"], seen["position_apres"]) == (10, 12) and fault["part_of"] == "r/e1"
    assert week(dodge, off)[1][0]["part_of"] is None
