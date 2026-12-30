"""Tests de la télémétrie (iretro/telemetrie) : lecture des .ibt, rattachement
à la course, découpage par virage et comparaison de passages, sur la
télémétrie synthétique (iretro/telemetrie/synthetique.py), où je freine 25 m
trop tôt dans mon pire passage au V3.

Lancer : python -m pytest tests
"""
import bisect
import json
import os
import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from iretro import perf, telemetrie
from iretro.lot import paths, process, progress, steps
from iretro.formats import COURSE, DRIVING, TELEMETRY
from iretro.telemetrie import extraction, ibt, pilotage, synthetique
from iretro.telemetrie.__main__ import main as telem_main


@pytest.fixture(scope="module")
def synth(tmp_path_factory):
    racine = tmp_path_factory.mktemp("telem")
    r = synthetique.ecrire(racine)
    analyse = perf.analyser_dossier(r["dossier"])
    doc = telemetrie.analyser_dossier(r["dossier"], dossier_ibt=r["ibt"].parent)
    return racine, r, analyse, doc


def _copie(synth, tmp_path, nom="c"):
    """Copie de la course synthétique sans télémétrie extraite."""
    _, r, _, _ = synth
    d = tmp_path / "courses" / nom
    shutil.copytree(r["dossier"], d)
    for f in (extraction.FICHIER, telemetrie.FICHIER):
        (d / f).unlink(missing_ok=True)
    return d


# ---------------------------------------------------------------- lecture du .ibt

def test_lecture_identique_a_pyirsdk(synth):
    irsdk = pytest.importorskip("irsdk")
    _, r, _, _ = synth
    noms = ["SessionTime", "Brake", "Gear", "OnPitRoad", "CarIdxLapDistPct", "FuelLevel"]
    with ibt.Ibt(r["ibt"]) as f:
        nous = f.voies(noms)
        assert f.frequence_hz == 60 and f.nb_enregistrements == len(nous["SessionTime"])
    ref = irsdk.IBT()
    ref.open(str(r["ibt"]))
    try:
        for n in noms:
            assert ref.get_all(n) == nous[n], n
    finally:
        ref.close()


def test_session_et_fichier_tronque(synth, tmp_path):
    _, r, _, _ = synth
    with ibt.Ibt(r["ibt"]) as f:
        assert f.session["WeekendInfo"]["SubSessionID"] == synthetique.SUBSESSION
        assert f.session["DriverInfo"]["Drivers"][0]["UserName"] == "@Moi le pilote"
        n, taille = f.nb_enregistrements, f.taille_enregistrement
    coupe = tmp_path / "coupe.ibt"
    coupe.write_bytes(r["ibt"].read_bytes()[:-(taille * 10 + 3)])     # plantage pendant l'écriture
    with ibt.Ibt(coupe) as f:
        assert f.nb_enregistrements == n - 11
        assert len(f.voies(["Speed"])["Speed"]) == n - 11
    (tmp_path / "faux.ibt").write_bytes(b"pas un ibt" * 30)
    with pytest.raises(ibt.FormatIbtInvalide):
        ibt.Ibt(tmp_path / "faux.ibt")


def test_yaml_sans_pyyaml():
    d = ibt._yaml_minimal(synthetique.YAML.format(track=12, longueur=4.0, sub=99, car=3))
    assert d["WeekendInfo"]["SubSessionID"] == 99 and d["WeekendInfo"]["TrackID"] == 12
    assert [s["SessionNum"] for s in d["SessionInfo"]["Sessions"]] == [0, 1, 2]
    assert d["SessionInfo"]["Sessions"][2]["SessionType"] == "Race"
    assert extraction.longueur_m(d) == 4000.0
    assert extraction.longueur_m({"WeekendInfo": {"TrackLength": "2.50 mi"}}) == pytest.approx(4023.36)


# ---------------------------------------------------------------- rattachement

def test_nom_accentue_ou_abime_dans_l_en_tete(synth, tmp_path):
    """Ni un accent ni un caractère de contrôle dans un nom de pilote ne font perdre la voiture (PyYAML refuse les seconds)."""
    pytest.importorskip("yaml")
    voies, yaml = _voies_modifiees(synth)
    assert "Moi le pilote" in yaml
    for name in ("Moi l’accentué", "Moi\x96 le\x07 pilote"):
        chemin = synthetique.ecrire_ibt(tmp_path / "accent.ibt", voies, yaml.replace("Moi le pilote", name))
        with ibt.Ibt(chemin) as f:
            driver = f.session["DriverInfo"]["Drivers"][0]
        assert driver["CarScreenName"] == "Voiture synthétique" and driver["UserName"].startswith(("Moi", "@Moi"))


def test_rattachement(synth, tmp_path):
    _, r, _, _ = synth
    m = json.loads((r["dossier"] / "course.json").read_text(encoding="utf-8"))
    dossier_ibt = r["ibt"].parent
    assert extraction.trouver(m, dossier_ibt) == [r["ibt"]]
    autre = {**m, "session": {**m["session"], "subsession_id": 1}}
    assert extraction.trouver(autre, dossier_ibt) == []                      # autre course
    essais = {**m, "session": {**m["session"], "num_session_course": 0}}
    assert extraction.trouver(essais, dossier_ibt) == []                     # session absente du fichier
    sans_sub = {**m, "session": {"num_session_course": 2}}
    assert extraction.trouver(sans_sub, dossier_ibt) == [r["ibt"]]           # circuit + date
    assert extraction.trouver({**sans_sub, "date": "2026-12-25T21:00:00"}, dossier_ibt) == []
    assert extraction.trouver({**sans_sub, "circuit": {"id": 1}}, dossier_ibt) == []
    assert extraction.trouver({**m, "pilote": {"car_idx": 99}}, dossier_ibt) == []   # ma course vue par un autre pilote
    assert extraction.trouver(m, tmp_path / "absent") == []


def test_fichiers_conformes_aux_schemas(synth):
    from jsonschema import Draft202012Validator
    _, r, _, _ = synth
    for fmt in (TELEMETRY, DRIVING):
        schema = json.loads(fmt.schema.read_text(encoding="utf-8"))
        doc = fmt.load(r["dossier"])
        erreurs = list(Draft202012Validator(schema).iter_errors(doc))
        assert not erreurs, [f"{list(e.absolute_path)} : {e.message[:150]}" for e in erreurs[:5]]
    assert (telemetrie.FORMAT, telemetrie.VERSION, telemetrie.FICHIER) == (DRIVING.name, DRIVING.version, DRIVING.filename)
    assert (extraction.FORMAT, extraction.VERSION, extraction.FICHIER) == (TELEMETRY.name, TELEMETRY.version,
                                                                           TELEMETRY.filename)


def test_donnee_durable(synth):
    _, r, _, _ = synth
    t = extraction.charger(r["dossier"])
    assert t["format"] == "iretro.telemetrie" and t["session_num"] == synthetique.SESSION_COURSE
    assert t["iracing"]["version"] is None and t["sources"][0]["ibt_version"] == 2
    assert t["sources"][0]["file"] == r["ibt"].name and len(t["sources"][0]["sha1"]) == 40
    v = t["channels"]
    assert {"t", "lap_pct", "speed_kmh", "throttle", "brake", "steering_deg", "gear"} <= set(v)
    assert len({len(x) for x in v.values()}) == 1
    assert max(v["speed_kmh"]) == pytest.approx(synthetique.course_synth.VMAX * 3.6, rel=0.12)
    assert "CarIdxLapDistPct" not in v and "lat" not in v                    # absentes du .ibt : pas gardées


# ---------------------------------------------------------------- pilotage

def test_memes_virages_et_memes_temps_que_l_analyse(synth):
    _, _, analyse, doc = synth
    assert doc["segmentation"]["source"] == "analyse.json"
    assert [v["id"] for v in doc["segmentation"]["corners"]] == [v["id"] for v in analyse["decoupage"]["virages"]]
    ref = {p["id"]: p for p in analyse["passages"]}
    compares = 0
    for p in doc["passes"]:
        if p["time_s"] is None or p["id"] not in ref or ref[p["id"]]["temps_s"] is None:
            continue
        assert p["time_s"] == pytest.approx(ref[p["id"]]["temps_s"], abs=0.03), p["id"]
        compares += 1
    assert compares >= 50
    # la sortie de piste au V4 du tour 4 n'écarte que ce passage
    par_id = {p["id"]: p for p in doc["passes"]}
    assert par_id["V4-T4"]["off_track"] and not par_id["V4-T4"]["clean"]
    assert par_id["V3-T4"]["clean"] and not par_id["V1-T1"]["clean"]
    assert par_id["V3-T3"]["videos"] and par_id["V3-T3"]["videos"][0]["source"] == "course_entiere"
    assert set(par_id["V3-T3"]["videos"][0]) == {"source", "id", "file", "video_start_s", "video_end_s"}


def test_un_passage_ou_iracing_me_compte_un_incident_n_est_pas_propre(synth, tmp_path):
    """Au-delà des lignes, l'asphalte passe pour la piste : seul le compteur d'iRacing le sait. Même règle dans l'analyse et dans mon
    pilotage ; les autres pilotes, au même instant, gardent leurs passages."""
    _, r, analyse, doc = synth
    d = tmp_path / "courses" / "c"
    shutil.copytree(r["dossier"], d)
    entry = {p["id"]: p["debut_s"] for p in analyse["passages"]}
    counted = [entry["V3-T3"] + 0.4, entry["V5-T5"] + 1.5]   # juste après l'entrée du V3 : sorti dans le V2, ou dans le V3
    telem = TELEMETRY.load(d)
    telem["channels"]["incident_count"] = [sum(at <= t for at in counted) for t in telem["channels"]["t"]]
    TELEMETRY.write(d, telem)
    os.utime(d / TELEMETRY.filename, (2e9, 2e9))
    assert not perf.a_jour(d)
    after, driving = perf.analyser_dossier(d), telemetrie.analyser_dossier(d, ecrire=False)

    def clean(passes, key):
        return {p["id"] for p in passes if p[key]}
    dirty = {"V2-T3", "V3-T3", "V5-T5"}
    assert clean(analyse["passages"], "propre") - clean(after["passages"], "propre") == dirty
    assert clean(doc["passes"], "clean") - clean(driving["passes"], "clean") == dirty
    assert not dirty & {c[k] for c in driving["corners"] for k in ("best", "worst")}
    assert [v for v in after["voitures"] if not v["moi"]] == [v for v in analyse["voitures"] if not v["moi"]]


def test_indicateurs(synth):
    _, _, _, doc = synth
    L = doc["track_length_m"]
    for p in doc["passes"]:
        if not p.get("clean"):
            continue
        vir = next(v for v in doc["segmentation"]["corners"] if v["id"] == p["corner"])
        assert vir["start_pct"] * L - 2 <= p["min_speed_m"] <= vir["end_pct"] * L + 2
        f = p["braking"]
        assert f and f["start_m"] < p["min_speed_m"] <= p["full_throttle_m"] + 5
        assert 0 < f["peak_pct"] <= 100 and f["duration_s"] > 0.3
        assert p["min_gear"] >= 1 and p["max_steering_deg"] > 0


def test_freinage_trop_tot_retrouve(synth):
    _, r, _, doc = synth
    v3 = next(v for v in doc["corners"] if v["corner"] == "V3")
    assert v3["worst"] == f"V3-T{r['tour_frein_tot']}"
    c = v3["comparison"]
    assert c["a"] == v3["best"] and c["b"] == v3["worst"]
    assert c["deltas"]["brake_start_m"] == pytest.approx(-synthetique.FREIN_TOT_M, abs=3)
    assert any("Freinage" in x and "plus tôt" in x for x in c["findings"])
    tr = c["traces"]
    assert len(tr["a"]["x_m"]) == len(tr["b"]["x_m"]) == len(c["time_delta_s"])
    assert c["time_delta_s"][-1] == pytest.approx(c["deltas"]["time_s"], abs=0.05)
    assert c["loss_before_apex_s"] + c["loss_after_apex_s"] == pytest.approx(c["deltas"]["time_s"], abs=0.002)
    # ailleurs, les freinages sont au même endroit à quelques mètres près
    for v in doc["corners"]:
        if v["corner"] != "V3" and v["comparison"] and v["comparison"]["deltas"]["brake_start_m"] is not None:
            assert abs(v["comparison"]["deltas"]["brake_start_m"]) < 5, v["corner"]


def test_la_piste_change_mes_gestes_viennent_des_tours_que_l_analyse_compare(synth, tmp_path):
    """La pluie arrive au tour 6 (`periodes_comparees` d'analyse.json) : ni mon habitude, ni mon pire passage, ni mon adhérence
    n'y sont pris."""
    _, r, analyse, whole = synth
    d = tmp_path / "courses" / "c"
    shutil.copytree(r["dossier"], d)
    end = next(p["fin_s"] for p in analyse["passages"] if p["id"] == "V7-T5")
    (d / "analyse.json").write_text(json.dumps({**analyse, "periodes_comparees": [{"debut_s": 0.0, "fin_s": end}]}), encoding="utf-8")
    doc = telemetrie.analyser_dossier(d, ecrire=False)
    kept = {p["id"] for p in doc["passes"] if p.get("clean") and p["lap"] <= 5}
    assert {p["id"] for p in doc["passes"] if "grip" in p} == {p["id"] for p in whole["passes"] if "grip" in p} & kept
    for a, b in zip(doc["passes"], whole["passes"]):
        assert {**a, "grip": None} == {**b, "grip": None}
    # aucun geste perdu, doublé ni coupé en deux au changement ; seul le plus fort de mes freinages se mesure à part
    mine, all_of_it = ([{**m, "measures": {**m["measures"], "at_limit": None}} for m in x["techniques"]] for x in (doc, whole))
    assert mine == all_of_it
    for c, w in zip(doc["corners"], whole["corners"]):
        assert c["clean_passes"] == sum(p.startswith(c["corner"] + "-") for p in kept) < w["clean_passes"]
        assert {c["best"], c["worst"]} <= kept
        assert c["usual"] is None or c["usual"]["passes"] == c["clean_passes"]


def test_comparer_deux_passages(synth):
    _, r, _, doc = synth
    a, b = "V3-T6", f"V3-T{r['tour_frein_tot']}"
    c = telemetrie.comparer(r["dossier"], a, b)
    assert c["a"] == a and c["deltas"]["brake_start_m"] == pytest.approx(-synthetique.FREIN_TOT_M, abs=3)
    with pytest.raises(ValueError):
        telemetrie.comparer(r["dossier"], "V3-T5", "V2-T5")
    with pytest.raises(KeyError):
        telemetrie.comparer(r["dossier"], "V3-T5", "V3-T99")


def test_relecture_et_a_jour(synth):
    _, r, _, _ = synth
    assert telemetrie.charger(r["dossier"])["format"] == "iretro.pilotage"
    assert telemetrie.a_jour(r["dossier"])
    vieux = (r["dossier"] / "analyse.json").stat().st_mtime - 5
    os.utime(r["dossier"] / telemetrie.FICHIER, (vieux, vieux))
    assert not telemetrie.a_jour(r["dossier"])
    assert telem_main([str(r["dossier"])]) == 0 and telemetrie.a_jour(r["dossier"])


def test_plusieurs_fichiers(synth, tmp_path):
    """Course répartie sur deux .ibt (sortie de la voiture) : même résultat."""
    _, r, _, doc = synth
    d = _copie(synth, tmp_path)
    (d / "analyse.json").write_bytes((r["dossier"] / "analyse.json").read_bytes())
    voies, _ = synthetique.generer_voies(r["synthese"])
    n = len(voies[0][3]) // 2
    with ibt.Ibt(r["ibt"]) as f:
        yaml = f.yaml
    rep = tmp_path / "ibt"
    synthetique.ecrire_ibt(rep / "b.ibt", [(a, b, c, v[n:]) for a, b, c, v in voies], yaml)
    synthetique.ecrire_ibt(rep / "a.ibt", [(a, b, c, v[:n]) for a, b, c, v in voies], yaml)
    doc2 = telemetrie.analyser_dossier(d, dossier_ibt=rep, racine=tmp_path)
    assert len(extraction.charger(d)["sources"]) == 2
    t1 = {p["id"]: p["time_s"] for p in doc["passes"]}
    assert {p["id"]: p["time_s"] for p in doc2["passes"]} == t1


def test_sans_course_json_ni_analyse(synth, tmp_path):
    """Un .ibt seul (essais) : tours et virages tirés de la télémétrie."""
    _, r, _, _ = synth
    doc = telemetrie.analyser_ibt(r["ibt"], racine=tmp_path)
    assert doc["segmentation"]["source"] == "telemetry speed (provisional)"
    assert len(doc["segmentation"]["corners"]) == len(synthetique.course_synth.VIRAGES)
    assert not (tmp_path / "circuits").exists(), "un découpage provisoire n'est pas gardé comme référence"
    tours = {p["lap"] for p in doc["passes"]}
    assert len(tours) >= synthetique.course_synth.TOURS - 1


def test_sans_telemetrie(synth, tmp_path):
    d = _copie(synth, tmp_path, "sans")
    with pytest.raises(telemetrie.AucuneTelemetrie):
        telemetrie.analyser_dossier(d, dossier_ibt=tmp_path / "vide")
    assert telem_main([str(d), "--dossier-ibt", str(tmp_path / "vide")]) == 2
    assert not (d / extraction.FICHIER).exists() and not (d / telemetrie.FICHIER).exists()


def test_lot_lance_la_telemetrie(synth, tmp_path, monkeypatch):
    _, r, _, _ = synth
    monkeypatch.setattr(paths, "dossier_course", lambda nom: r["dossier"])
    lances = []
    codes = iter([0, 2])
    monkeypatch.setattr(process, "lancer", lambda cmd, d, **k: lances.append(cmd) or next(codes))
    telemetrie.analyser_dossier(r["dossier"])
    assert steps.telemetrie("x.rpy") == "ok" and not lances, "déjà à jour : rien à relancer"
    vieux = (r["dossier"] / "course.json").stat().st_mtime - 5
    os.utime(r["dossier"] / telemetrie.FICHIER, (vieux, vieux))
    assert steps.telemetrie("x.rpy") == "ok" and lances[-1][-2:] == ["iretro.telemetrie", str(r["dossier"])]
    assert steps.telemetrie("x.rpy") == "ignoree"                      # code 2 : pas de .ibt
    assert progress.statut_final({"archive": "ok", "retro": "ok", "course": "ok", "extraction": "ok",
                             "telemetrie": "echec"}) == "fait"
    monkeypatch.setattr(paths, "dossier_course", lambda nom: tmp_path)
    assert steps.telemetrie("vide.rpy") == "echec"


def test_ibt_court_un_seul_tour(synth, tmp_path):
    """Un .ibt court (départ et un seul tour, comme une course hors ligne) : le découpage
    provisoire se fait quand même, sur le seul tour disponible."""
    _, r, _, _ = synth
    voies, _ = synthetique.generer_voies(r["synthese"])
    t = voies[0][3]
    fin = next(i for i, x in enumerate(t) if x > r["synthese"].instant(synthetique.course_synth.JOUEUR, 1.3))
    with ibt.Ibt(r["ibt"]) as f:
        yaml = f.yaml
    court = synthetique.ecrire_ibt(tmp_path / "court.ibt", [(a, b, c, v[:fin]) for a, b, c, v in voies], yaml)
    doc = telemetrie.analyser_ibt(court, racine=tmp_path)
    assert {p["lap"] for p in doc["passes"]} == {1}
    assert len(doc["segmentation"]["corners"]) >= 5
    assert sum(p["time_s"] for p in doc["passes"]) == pytest.approx(
        r["synthese"].instant(synthetique.course_synth.JOUEUR, 1.0) - r["synthese"].instant(synthetique.course_synth.JOUEUR, 0.0), abs=0.05)


# ---------------------------------------------------------------- cas limites (relecture du 19/12)

def _voies_modifiees(synth, **changes):
    _, r, _, _ = synth
    voies, _ = synthetique.generer_voies(r["synthese"])
    out = []
    for nom, typ, unite, val in voies:
        if nom in changes:
            if changes[nom] is None:
                continue
            val = changes[nom](val)
        out.append((nom, typ, unite, val))
    with ibt.Ibt(r["ibt"]) as f:
        yaml = f.yaml
    return out, yaml


def test_fichier_abime_ignore(synth, tmp_path):
    """Un .ibt coupé dans ses descriptions de voies ne bloque ni le rattachement ni --liste."""
    _, r, _, _ = synth
    rep = tmp_path / "ibt"
    rep.mkdir()
    shutil.copy(r["ibt"], rep / "bon.ibt")
    (rep / "abime.ibt").write_bytes(r["ibt"].read_bytes()[:200])
    with pytest.raises(ibt.FormatIbtInvalide):
        ibt.Ibt(rep / "abime.ibt")
    assert extraction.infos(rep / "abime.ibt") is None
    m = COURSE.load(r["dossier"])
    assert extraction.trouver(m, rep) == [rep / "bon.ibt"]
    assert telem_main(["--liste", "--dossier-ibt", str(rep)]) == 0


def test_remorquage_avancement_negatif(synth, tmp_path):
    """LapDistPct à -1 (voiture hors du monde, remorquage) n'est pas pris pour un passage de la ligne."""
    _, r, _, doc = synth
    lap = r["synthese"].instant(synthetique.course_synth.JOUEUR, 4.4)
    voies, yaml = _voies_modifiees(synth)
    t = voies[0][3]
    k = next(i for i, x in enumerate(t) if x > lap)
    voies = [(n, ty, u, (v[:k] + [-1.0] * 3 + v[k + 3:]) if n == "LapDistPct" else v) for n, ty, u, v in voies]
    rep = tmp_path / "ibt"
    synthetique.ecrire_ibt(rep / "remorque.ibt", voies, yaml)
    d = _copie(synth, tmp_path, "remorque")
    (d / "analyse.json").write_bytes((r["dossier"] / "analyse.json").read_bytes())
    doc2 = telemetrie.analyser_dossier(d, dossier_ibt=rep, racine=tmp_path)
    ch = extraction.charger(d)["channels"]
    assert ch["lap_pct"].count(None) == 3
    assert len(pilotage.tours_depuis_telemetrie(ch)) == len(pilotage.tours_depuis_telemetrie(
        extraction.charger(r["dossier"])["channels"]))
    t1 = {p["id"]: p["time_s"] for p in doc["passes"]}
    t2 = {p["id"]: p["time_s"] for p in doc2["passes"]}
    assert sum(1 for k in t1 if t1[k] is not None and t2[k] is not None and abs(t1[k] - t2[k]) > 0.02) == 0


def test_l_accelerateur_garde_est_ma_pedale(synth, tmp_path):
    """Pas ce que reçoit le moteur : la voiture lui donne seule un coup de gaz à chaque rapport descendu."""
    _, r, _, _ = synth
    with ibt.Ibt(r["ibt"]) as f:
        pied, moteur = ([round(x, 3) for x in f.voies([nom])[nom]] for nom in ("ThrottleRaw", "Throttle"))
    assert extraction.charger(r["dossier"])["channels"]["throttle"] == pied != moteur
    voies, yaml = _voies_modifiees(synth, ThrottleRaw=None)     # un .ibt sans la pédale : ce que reçoit le moteur, à défaut
    sans = synthetique.ecrire_ibt(tmp_path / "sans_pedale.ibt", voies, yaml)
    assert extraction.extraire([sans], synthetique.SESSION_COURSE, "c")["channels"]["throttle"] == moteur


def test_ibt_sans_voie_sessionnum(synth, tmp_path):
    _, r, _, _ = synth
    voies, yaml = _voies_modifiees(synth, SessionNum=None)
    rep = tmp_path / "ibt"
    synthetique.ecrire_ibt(rep / "sans_session.ibt", voies, yaml)
    assert extraction.trouver(COURSE.load(r["dossier"]), rep) == [rep / "sans_session.ibt"]


def test_deux_courses_hors_ligne_le_meme_soir(synth, tmp_path):
    """Sous-session inconnue (0, hors ligne) : le fichier de la course suivante, commencé juste après l'écriture de
    mon replay, était pris pour le mien, et celui d'une course quittée avant le départ s'y ajoutait. Mes passages de
    la ligne disent lequel est le bon."""
    _, r, _, _ = synth
    voies, yaml = _voies_modifiees(synth)
    yaml0 = yaml.replace(f"SubSessionID: {synthetique.SUBSESSION}", "SubSessionID: 0")

    def recording(path, start, end, channels=voies, began=synthetique.DATE):
        """Les relevés de `start` à `end` (secondes de session), d'une session ouverte à `began`."""
        t = channels[0][3]
        keep = slice(bisect.bisect_left(t, start), bisect.bisect_left(t, end))
        return synthetique.ecrire_ibt(path, [(a, b, c, v[keep]) for a, b, c, v in channels], yaml0,
                                      date=began + timedelta(seconds=t[keep.start]))

    m = COURSE.load(r["dossier"])
    m["session"] = {"subsession_id": None, "num_session_course": synthetique.SESSION_COURSE}
    end = synthetique.DATE + timedelta(seconds=voies[0][3][-1])
    m["date"] = end.astimezone().replace(tzinfo=None).isoformat(timespec="seconds")   # à l'heure du PC
    mine = recording(tmp_path / "ibt" / "b.ibt", 25, 600)
    recording(tmp_path / "ibt" / "a.ibt", 0, 20, began=synthetique.DATE - timedelta(minutes=10))
    later, _ = _voies_modifiees(synth, SessionTime=lambda v: [x + 20.0 for x in v])   # feu vert 20 s plus tard
    recording(tmp_path / "ibt" / "c.ibt", 25, 600, later, end + timedelta(minutes=3))
    assert extraction.trouver(m, tmp_path / "ibt") == [mine]
    mine.unlink()
    assert extraction.trouver(m, tmp_path / "ibt") == []     # course sans télémétrie : jamais celle d'une autre
    # une course répartie sur deux fichiers reste entière
    parts = [recording(tmp_path / "ibt2" / "a.ibt", 0, 280), recording(tmp_path / "ibt2" / "b.ibt", 290, 600)]
    assert extraction.trouver(m, tmp_path / "ibt2") == parts


def test_echantillon_perdu_pile_sur_la_ligne(synth):
    """Trois vraies courses sur sept ont un relevé inconnu entre 0,9998 et 0,0002 : deux tours n'en faisaient qu'un."""
    racine, r, _, _ = synth
    ch = extraction.charger(r["dossier"])["channels"]
    pct = list(ch["lap_pct"])
    k = next(i for i in range(len(pct) // 2, len(pct)) if pct[i - 1] - pct[i] > 0.5)
    pct[k] = None
    laps, expected = (pilotage.tours_depuis_telemetrie({**ch, "lap_pct": p}) for p in (pct, ch["lap_pct"]))
    assert [lap["fin_s"] for lap in laps] == pytest.approx([lap["fin_s"] for lap in expected], abs=0.02)


def test_lot_retente_une_course_sans_telemetrie(synth, tmp_path, monkeypatch):
    _, r, _, _ = synth
    monkeypatch.setattr(paths, "dossier_course", lambda nom: r["dossier"])
    vieux = (r["dossier"] / "course.json").stat().st_mtime - 5
    os.utime(r["dossier"] / telemetrie.FICHIER, (vieux, vieux))
    lances = []
    monkeypatch.setattr(process, "lancer", lambda cmd, d, **k: lances.append(cmd) or 0)
    monkeypatch.setattr(steps, "extraction_a_jour", lambda d: True)
    monkeypatch.setattr(steps, "analyse_a_jour", lambda d: True)
    monkeypatch.setattr(steps, "evenements_a_jour", lambda d: True)
    etat = {"replays": {"x.rpy": {"etapes": {"retro": "ok", "extraction": "ok", "telemetrie": "ignoree"}}}}
    steps.rattraper_extractions(etat)
    assert [cmd[-2:] for cmd in lances[-2:]] == [[module, str(r["dossier"])] for module in ("iretro.telemetrie", "iretro.driven_lap")]
    assert etat["replays"]["x.rpy"]["etapes"]["telemetrie"] == "ok"


def test_les_evenements_se_recalculent_avec_la_telemetrie(synth, tmp_path):
    """La télémétrie précise ma réaction aux incidents des autres : events.json devient à refaire
    quand elle arrive, et son étape le recalcule avec elle (ici avec la trace d'Oulton Park,
    seulement pour voir le recalcul se faire). La télémétrie, elle, ne lance rien."""
    import os

    from iretro import events
    from iretro.formats import EVENTS
    _, r, _, _ = synth
    d = _copie(synth, tmp_path)
    shutil.copy(Path(__file__).resolve().parent / "donnees" / "oulton_park" / "trace.jsonl.gz", d / "trace.jsonl.gz")
    events.build(d, say=lambda *_: None)
    vieux = EVENTS.path(d).stat().st_mtime - 10
    os.utime(EVENTS.path(d), (vieux, vieux))
    assert "telemetry" not in EVENTS.load(d)["sources"]
    telemetrie.analyser_dossier(d, dossier_ibt=r["ibt"].parent, racine=tmp_path)
    assert EVENTS.path(d).stat().st_mtime == vieux, "la télémétrie ne recalcule pas les événements"
    assert not events.is_up_to_date(d)
    events.build(d, say=lambda *_: None)
    assert "telemetry" in EVENTS.load(d)["sources"] and events.is_up_to_date(d)
