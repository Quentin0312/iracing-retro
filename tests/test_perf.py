"""Tests de l'analyse de performance (iretro/perf), sur la course synthétique
(iretro/perf/synthetique.py), dont on connaît l'instant exact de chaque
passage, et sur une course simulée passée par l'extraction réelle.

Lancer : python -m pytest tests
"""
import json
import os

import pytest

from iretro import lot, perf
from iretro.perf import analyse, decoupage, donnees, synthetique
from iretro.perf.__main__ import main as perf_main


@pytest.fixture(scope="module")
def synth(tmp_path_factory):
    racine = tmp_path_factory.mktemp("perf")
    dossier = racine / "courses" / "perf_synthetique"
    s = synthetique.ecrire(dossier)
    doc = perf.analyser_dossier(dossier)
    return racine, dossier, s, doc


def test_virages_retrouves(synth):
    _, _, _, doc = synth
    virages = doc["decoupage"]["virages"]
    assert len(virages) == len(synthetique.VIRAGES)
    for v, (apex, _, _) in zip(virages, synthetique.VIRAGES):
        assert abs(v["apex_pct"] - apex) < 0.005, v
        assert v["debut_pct"] < v["apex_pct"] < v["fin_pct"]
        assert v["carte"] is not None
    assert virages[0]["debut_pct"] == 0.0 and virages[-1]["fin_pct"] == 1.0
    decoupage.valider(virages)


def test_temps_des_passages_exacts(synth):
    _, _, s, doc = synth
    bornes = {v["id"]: v["debut_pct"] for v in doc["decoupage"]["virages"]}
    mesures = [p for p in doc["passages"] if p["temps_s"] is not None and bornes[p["virage"]] > 0]
    assert len(mesures) > 40
    for p in mesures:
        exact = s.instant(synthetique.JOUEUR, p["tour"] - 1 + bornes[p["virage"]])
        assert abs(p["debut_s"] - exact) < 0.01, p


def test_tours_et_tour_theorique(synth):
    _, _, _, doc = synth
    for t in doc["tours"]:
        assert abs(sum(t["virages_s"]) - t["temps_s"]) < 0.01, "les virages couvrent le tour"
    r = doc["resume"]
    meilleurs = [v["meilleur_s"] for v in doc["virages"]]
    assert r["tour_theorique_s"] == pytest.approx(sum(meilleurs), abs=0.002)
    assert r["tour_theorique_s"] <= r["meilleur_tour_s"]
    assert r["tours_propres"] == 6                          # ni tour 1, ni tour 4 (sortie de piste)
    assert r["regularite_tours_s"] > 0
    t4 = next(t for t in doc["tours"] if t["n"] == 4)
    assert not t4["propre"] and t4["perte_s"][3] > 1.0, "la sortie de piste coûte au V4"


def test_passages_drapeaux_et_videos(synth):
    _, _, _, doc = synth
    sortie = next(p for p in doc["passages"] if p["id"] == "V4-T4")
    assert sortie["hors_piste"] and not sortie["propre"]
    autre = next(p for p in doc["passages"] if p["id"] == "V5-T4")
    assert autre["propre"], "un seul virage du tour est écarté, pas le tour entier"
    assert all(not p["propre"] for p in doc["passages"] if p["tour"] == 1)
    p = next(p for p in doc["passages"] if p["id"] == "V1-T3")
    sources = {v["source"]: v for v in p["videos"]}
    assert sources["course_entiere"]["debut_video_s"] == pytest.approx(p["debut_s"] - 12.0, abs=0.001)
    assert sources["clip"]["id"] == "c01"
    assert sources["clip"]["fin_video_s"] - sources["clip"]["debut_video_s"] == pytest.approx(p["temps_s"], abs=0.002)
    tard = next(p for p in doc["passages"] if p["id"] == "V1-T7")
    assert [v["source"] for v in tard["videos"]] == ["course_entiere"]


def test_perte_de_controle_restee_sur_la_piste():
    def p(corner, speed, clean=True):
        return {"virage": corner, "vitesse_min_kmh": speed, "propre": clean}
    spin, contact, slow = p("V1", 1.2), p("V1", 48.0), p("V1", 90.0)
    unknown, off = p("V1", None), p("V1", 3.0, clean=False)
    others = [p("V1", 130.0) for _ in range(4)] + [p("V2", 40.0) for _ in range(3)]   # V2 : une épingle
    analyse.drop_lost_control([spin, contact, slow, unknown, off, *others], "virage", "vitesse_min_kmh", "propre")
    assert not spin["propre"] and not contact["propre"] and not off["propre"]
    assert slow["propre"] and unknown["propre"] and all(x["propre"] for x in others)


def test_comparaison_aux_autres(synth):
    _, _, _, doc = synth
    c = doc["comparaison"]
    par = {e["virage"]: e for e in c["virages"]}
    assert c["points_faibles"] == ["V3"]                    # le virage où je « prends la ramasse »
    assert c["points_forts"] == ["V5"]                      # celui où je rattrape tout le monde
    assert par["V3"]["rang"] == 8 and par["V3"]["ecart_s"] > 0.8
    assert par["V5"]["rang"] == 1 and par["V5"]["ecart_s"] < 0
    assert all(e["pilotes_compares"] == 7 for e in c["virages"])
    assert 0.97 < c["rythme_relatif"] < 1.02


def test_rythme_egal_demande_deux_virages_comparables():
    def st(*medians):
        return [{"median_s": m, "meilleur_s": m, "passages_propres": 3 if m else 0} for m in medians]
    virages = [{"id": "V1"}, {"id": "V2"}]
    gaps = lambda *mine: [v["ecart_a_rythme_egal_s"] for v in analyse.comparaison(st(*mine), {1: st(10.0, 10.0)}, {}, virages)["virages"]]  # noqa: E731
    assert gaps(10.8, None) == [None, None]   # 0,8 s plus lent dans le seul virage comparable : pas « 0,00 s »
    assert gaps(10.8, 10.0) == [0.4, -0.4]


def test_voitures_comparables(synth):
    _, _, _, doc = synth
    assert len(doc["voitures"]) == len(synthetique.PILOTES)
    leo = next(v for v in doc["voitures"] if v["nom"] == "Léo Leader")
    moi = next(v for v in doc["voitures"] if v["moi"])
    assert leo["tour_theorique_s"] < moi["tour_theorique_s"]
    felix = next(v for v in doc["voitures"] if v["nom"] == "Félix Roy")
    assert felix["virages"][-1]["passages_propres"] == 6, "passage dans la voie des stands écarté"
    assert moi["virages"][-1]["passages_propres"] == 7


def test_reference_du_circuit_reutilisee(synth, tmp_path):
    racine, dossier, _, doc = synth
    ref = racine / "circuits" / "9999" / "decoupage.json"
    assert ref.exists() and doc["decoupage"]["reference"] == "circuits/9999/decoupage.json"
    # corrigé à la main : nom d'un virage ; la course suivante le reprend
    r = json.loads(ref.read_text(encoding="utf-8"))
    r["virages"][2]["nom"] = "L'Épingle"
    ref.write_text(json.dumps(r), encoding="utf-8")
    autre = racine / "courses" / "autre_course"
    synthetique.ecrire(autre, synthetique.generer(graine=11))
    d2 = perf.analyser_dossier(autre)
    assert d2["decoupage"]["source"] == "référence du circuit"
    assert d2["decoupage"]["virages"][2]["nom"] == "L'Épingle"
    assert [v["debut_pct"] for v in d2["decoupage"]["virages"]] == [v["debut_pct"] for v in doc["decoupage"]["virages"]]


def test_fichier_relu_et_a_jour(synth):
    _, dossier, _, _ = synth
    doc = perf.analyser_dossier(dossier)      # la référence du circuit a pu changer depuis
    relu = perf.charger(dossier)
    assert relu["format"] == "iretro.analyse" and relu["version"] == perf.VERSION
    assert relu["resume"] == doc["resume"]
    assert perf.a_jour(dossier)
    vieux = (dossier / "course.json").stat().st_mtime - 5
    os.utime(dossier / perf.FICHIER, (vieux, vieux))       # données extraites plus récentes que l'analyse
    assert not perf.a_jour(dossier)
    assert perf_main([str(dossier)]) == 0 and perf.a_jour(dossier)


def test_instants_trous_de_donnees():
    t = [0.0, 1.0, 2.0, 3.0, 10.0, 11.0]
    d = [0.0, 0.1, None, 0.3, 0.9, 1.0]
    got = donnees.instants(t, d, [0.05, 0.2, 0.5, 0.95, 2.0])
    assert got[0] == pytest.approx(0.5)
    assert got[1] == pytest.approx(2.0)                     # trou de 2 s : interpolé
    assert got[2] is None                                   # trou de 7 s : pas daté
    assert got[3] == pytest.approx(10.5)
    assert got[4] is None                                   # jamais atteint


def test_decoupage_invalide():
    with pytest.raises(ValueError):
        decoupage.valider([{"id": "V1", "debut_pct": 0.0, "fin_pct": 0.5}, {"id": "V2", "debut_pct": 0.6, "fin_pct": 1.0}])


def test_sur_une_course_extraite(tmp_path):
    """Chaîne réelle : trace simulée → iretro.course_data → iretro.perf."""
    from iretro import course_data
    from tests.test_course_data import make_course
    folder, _ = make_course(tmp_path)
    course_data.extraire(folder, say=lambda *_: None)
    doc = perf.analyser_dossier(folder)
    assert doc["decoupage"]["nb_virages"] >= 1
    me = next(v for v in json.loads((folder / "course.json").read_text(encoding="utf-8"))["voitures"]
              if v["car_idx"] == doc["pilote"]["car_idx"])
    propres = [t for t in me["tours"] if t["propre"]]
    assert doc["resume"]["tours_propres"] == len(propres)
    assert doc["resume"]["meilleur_tour_s"] == me["resume"]["meilleur_tour_s"]


def test_lot_lance_l_analyse(synth, tmp_path, monkeypatch):
    _, dossier, _, _ = synth
    monkeypatch.setattr(lot, "dossier_course", lambda nom: dossier)
    lances = []
    monkeypatch.setattr(lot, "lancer", lambda cmd, d, **k: lances.append(cmd) or 0)
    perf.analyser_dossier(dossier)
    assert lot.analyser("x.rpy") == "ok" and not lances, "déjà à jour : rien à relancer"
    vieux = (dossier / "positions.json.gz").stat().st_mtime - 5
    os.utime(dossier / perf.FICHIER, (vieux, vieux))
    assert lot.analyser("x.rpy") == "ok" and lances[-1][-2:] == ["iretro.perf", str(dossier)]
    monkeypatch.setattr(lot, "dossier_course", lambda nom: tmp_path)
    assert lot.analyser("vide.rpy") == "echec"
    assert analyse.VERSION == perf.VERSION
