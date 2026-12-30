"""Tests du contrat des formats de données (iretro/formats/) et de leurs
schémas JSON (docs/schemas/) : chaque fichier écrit par une brique est
conforme à son schéma, les anciens fichiers se lisent, les plus récents sont
refusés clairement, et aucune brique portable ne relit un fichier durable
sans passer par iretro.formats.

Lancer : python -m pytest tests/test_formats.py
"""
import gzip
import json
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from iretro import course_data, events, formats, perf, semaine, simulate, trace as tr
from iretro.formats import (ALL, ANALYSE, CAR_FRAMES, CIRCUIT, COURSE, DECOUPAGE, EVENTS, INDEX, MOMENTS, POSITIONS, SEMAINE, TRACE, FormatError, core,
                            read_json, write_json)
from iretro.highlights.__main__ import main as highlights_main
from iretro.perf import synthetique as perf_synth

from .test_course_data import make_course

REPO = Path(__file__).resolve().parent.parent


def validate(fmt, doc):
    schema = json.loads(fmt.schema.read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(doc), key=lambda e: list(e.absolute_path))
    assert not errors, f"{fmt.filename} non conforme à {fmt.schema.name} :\n" + "\n".join(
        f"  {'/'.join(map(str, e.absolute_path)) or '(racine)'} : {e.message[:200]}" for e in errors[:10])


@pytest.fixture(scope="module")
def racine(tmp_path_factory):
    """Une course simulée passée par toute la chaîne de données : détection,
    extraction, analyse de performance, bilan de la semaine."""
    root = tmp_path_factory.mktemp("formats")
    folder, _ = make_course(root)
    course_data.extraire(folder, say=lambda *_: None)
    perf.analyser_dossier(folder, root)
    events.build(folder, say=lambda *_: None)   # étape des événements du lot, après l'analyse
    semaine.calculer(root, semaine.cle_de(folder))
    return root


# ---------------------------------------------------------------- registre et documentation

@pytest.mark.parametrize("fmt", ALL, ids=lambda f: f.name)
def test_chaque_format_a_son_schema_et_sa_page(fmt):
    schema = json.loads(fmt.schema.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    if fmt in (TRACE, CAR_FRAMES):       # une ligne JSON par enregistrement : le format est dans la première
        assert schema["$defs"]["header"]["properties"]["format"]["const"] == fmt.name
    else:
        assert schema["properties"]["format"]["const"] == fmt.name
    page = formats.DOCS_DIR / fmt.page.split("#")[0]
    assert page.exists(), f"page de documentation absente : {page}"
    assert re.fullmatch(r"\d+\.\d+", fmt.version)
    overview = (formats.DOCS_DIR / "formats.md").read_text(encoding="utf-8")
    row = next((line for line in overview.splitlines() if line.startswith(f"| `{fmt.name}` |")), "")
    assert fmt.schema.name in row and row.split("|")[3].strip() == fmt.version, f"docs/formats.md, ligne {fmt.name} : à jour ?"
    said = re.findall(rf"{re.escape(fmt.name)}\b.*?version (?:courante )?\*\*([\d.]+)\*\*", page.read_text(encoding="utf-8"))
    assert set(said) <= {fmt.version}, f"docs/{page.name} : {fmt.name} est à la version {fmt.version}"


def test_a_jour_version_et_fichiers_d_entree(tmp_path):
    source, later = tmp_path / "source.json", tmp_path / "absent.json"
    source.write_text("{}")
    assert not ANALYSE.up_to_date(tmp_path, [source]), "pas encore écrit"
    out = ANALYSE.write(tmp_path, {})
    os.utime(source, (1000, 1000))
    os.utime(out, (2000, 2000))
    assert ANALYSE.up_to_date(tmp_path, [source, later])
    os.utime(source, (3000, 3000))
    assert not ANALYSE.up_to_date(tmp_path, [source])
    major, minor = map(int, ANALYSE.version.split("."))
    for version, expected in ((f"{major}.{minor + 10}", True), (f"{major + 1}.0", False), (f"{major}.{minor - 1}", False), (None, False)):
        write_json(out, {"format": ANALYSE.name, "version": version})
        assert ANALYSE.up_to_date(tmp_path, []) is expected, version


def test_noms_uniques():
    assert len({f.name for f in ALL}) == len(ALL)
    assert len({f.schema for f in ALL}) == len(ALL)


def test_versions_des_briques_alignees_sur_le_registre():
    from iretro import circuit
    from iretro.perf import decoupage
    assert (perf.FORMAT, perf.VERSION, perf.FICHIER) == (ANALYSE.name, ANALYSE.version, ANALYSE.filename)
    assert (semaine.FORMAT, semaine.VERSION, semaine.FICHIER) == (SEMAINE.name, SEMAINE.version, SEMAINE.filename)
    assert (circuit.FORMAT, circuit.VERSION) == (CIRCUIT.name, CIRCUIT.version)
    assert (decoupage.FORMAT, decoupage.VERSION) == (DECOUPAGE.name, DECOUPAGE.version)


def test_trace_ecrite_par_le_parcours_au_format_du_registre():
    # scan_replay (chaîne de capture) écrit encore ses propres constantes ; elles
    # passeront par iretro.formats au rangement en briques (étapes 5 à 7 de l'audit)
    src = (REPO / "iretro" / "scan_replay.py").read_text(encoding="utf-8")
    assert f'TRACE_FORMAT = "{TRACE.name}"' in src and f'TRACE_VERSION = "{TRACE.version}"' in src


@pytest.mark.parametrize("brique", ["perf", "semaine", "telemetrie"])
def test_les_briques_portables_lisent_par_formats(brique):
    """Aucune lecture ni écriture JSON en direct dans perf/, semaine/ et telemetrie/ : tout
    fichier durable passe par iretro.formats."""
    for f in sorted((REPO / "iretro" / brique).glob("*.py")):
        if f.name == "synthetique.py":   # générateur de fausses données anciennes, pour les tests
            continue
        src = f.read_text(encoding="utf-8")
        assert not re.search(r"json\.(loads?|dumps?)\(", src), f"{f.name} lit ou écrit du JSON sans iretro.formats"


# ---------------------------------------------------------------- fichiers réels conformes aux schémas

def test_fichiers_de_la_chaine_conformes(racine):
    folder = racine / "courses" / "spa_course"
    for fmt, where in [(MOMENTS, folder), (EVENTS, folder), (COURSE, folder), (POSITIONS, folder), (ANALYSE, folder),
                       (INDEX, racine / "courses"), (DECOUPAGE, racine / "circuits" / "341")]:
        validate(fmt, formats.read_json(fmt.path(where)))
    cle = semaine.cle_de(folder)
    validate(SEMAINE, formats.read_json(semaine.chemin(racine, cle)))


def test_valeurs_stockees_conformes_au_registre(racine):
    folder = racine / "courses" / "spa_course"
    for fmt in (MOMENTS, EVENTS, COURSE, POSITIONS, ANALYSE):
        doc = formats.read_json(fmt.path(folder))
        assert (doc["format"], doc["version"]) == (fmt.name, fmt.version)
        assert list(doc)[:2] == ["format", "version"]


def test_circuit_conforme(tmp_path):
    perf_synth.ecrire(tmp_path)
    doc = CIRCUIT.load(tmp_path)
    validate(CIRCUIT, formats.read_json(CIRCUIT.path(tmp_path)))
    assert doc["iracing"]["version"] is None   # circuit 1.0 : bloc complété à la lecture


def test_lignes_de_trace_conformes(tmp_path):
    header, rows = simulate.generate(simulate.demo_scenario())
    header = {**header, "format": TRACE.name, "version": TRACE.version,
              "iracing": {"version": "2026.12.16.02", "source": "installation", "build": "Release", "sdk": 2}}
    path = tmp_path / TRACE.filename
    simulate.write(str(path), header, rows)
    with gzip.open(path, "at", encoding="utf-8") as f:
        f.write(json.dumps({"type": "incident", "SessionTime": 120.5, "CarIdx": 3}) + "\n")
        f.write(json.dumps({"type": "session", "session": {"WeekendInfo": {}}}) + "\n")
    with gzip.open(path, "rt", encoding="utf-8") as f:
        lines = [json.loads(line) for line in f]
    schema = json.loads(TRACE.schema.read_text(encoding="utf-8"))
    v = Draft202012Validator(schema)
    for line in lines[:50] + lines[-3:]:
        assert not list(v.iter_errors(line)), line.get("type")
    h, _, markers = formats.read_raw(path)
    assert h["iracing"]["version"] == "2026.12.16.02" and markers == [(120.5, 3)]


# ---------------------------------------------------------------- lecture, écriture, versions

def test_aller_retour_json_et_gzip(tmp_path):
    doc = {"t": [0.0, math.nan, 1.5], "voitures": {"4": {"distance": [0.1, None, math.inf]}}}
    p = POSITIONS.write(tmp_path, doc)
    assert p == tmp_path / "positions.json.gz" and not (tmp_path / "positions.json.gz.part").exists()
    with gzip.open(p, "rt", encoding="utf-8") as f:
        brut = f.read()
    json.loads(brut, parse_constant=lambda c: pytest.fail(f"{c} écrit dans le JSON"))
    lu = POSITIONS.load(tmp_path)
    assert lu["format"] == "iretro.positions" and lu["t"] == [0.0, None, 1.5]
    assert lu["voitures"]["4"]["distance"] == [0.1, None, None]
    # deux écritures identiques donnent le même fichier (pas de date dans l'en-tête gzip)
    POSITIONS.write(tmp_path / "b", doc)
    assert (tmp_path / "b" / "positions.json.gz").read_bytes() == p.read_bytes()


def test_ecritures_simultanees_du_meme_fichier(tmp_path):
    """Audit, défaut 5 : avec un provisoire au nom fixe, près d'une écriture sur deux échouait."""
    cible = tmp_path / "state.json"
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda i: write_json(cible, {"i": i, "x": "y" * 20000}), range(400)))
    assert json.loads(cible.read_text(encoding="utf-8"))["x"] == "y" * 20000
    assert [p.name for p in tmp_path.iterdir()] == ["state.json"]


def test_ecriture_reessaie_tant_que_le_fichier_est_tenu_ouvert(tmp_path, monkeypatch):
    """Sous Windows, le remplacement est refusé pendant qu'un autre programme lit le fichier."""
    vrai, refus = os.replace, [20]

    def replace(src, dst):
        if refus[0]:
            refus[0] -= 1
            raise PermissionError("utilisé par un autre programme")
        vrai(src, dst)

    monkeypatch.setattr(core.os, "replace", replace)
    monkeypatch.setattr(core, "RETRY_PAUSE_S", 0.001)
    cible = tmp_path / "state.json"
    write_json(cible, {"a": 1})
    assert json.loads(cible.read_text(encoding="utf-8")) == {"a": 1}
    refus[0] = 10**9                                 # toujours refusé : l'erreur remonte
    monkeypatch.setattr(core, "REPLACE_FOR_S", 0.05)
    with pytest.raises(PermissionError):
        write_json(cible, {"a": 2})
    assert json.loads(cible.read_text(encoding="utf-8")) == {"a": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["state.json"]


def test_fichier_en_cours_de_remplacement_n_est_pas_pris_pour_absent(tmp_path, monkeypatch):
    """Sous Windows, une lecture sur cent environ était refusée pendant les écritures : read_json
    rendait None, comme pour un fichier absent."""
    vrai, refus = Path.read_bytes, [20]

    def read_bytes(p):
        if refus[0]:
            refus[0] -= 1
            raise PermissionError("en cours de remplacement")
        return vrai(p)

    monkeypatch.setattr(core, "RETRY_PAUSE_S", 0.001)
    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    for nom in ("a.json", "a.json.gz"):
        refus[0] = 0
        write_json(tmp_path / nom, {"a": 1})
        refus[0] = 20
        assert read_json(tmp_path / nom) == {"a": 1}
    refus[0] = 10**9
    monkeypatch.setattr(core, "READ_FOR_S", 0.05)
    assert read_json(tmp_path / "a.json") is None


def test_fichier_absent_un_instant_pendant_son_remplacement(tmp_path, monkeypatch):
    """Sous Windows, le fichier remplacé peut paraître absent un instant : son provisoire le trahit."""
    cible, provisoire = tmp_path / "a.json", tmp_path / "a.json.0123456789ab.part"
    provisoire.write_bytes(b'{"a": 1}')
    monkeypatch.setattr(core.time, "sleep", lambda s: provisoire.exists() and provisoire.replace(cible))
    assert read_json(cible) == {"a": 1}


def test_fichier_vraiment_absent_rendu_sans_attendre(tmp_path, monkeypatch):
    (tmp_path / "autre.json.0123456789ab.part").write_bytes(b"{}")
    mort = tmp_path / "a.json.0123456789ab.part"          # PC éteint pendant la première écriture
    mort.write_bytes(b"{}")
    os.utime(mort, (0, 0))
    monkeypatch.setattr(core.time, "sleep", lambda s: pytest.fail("attente inutile"))
    assert read_json(tmp_path / "a.json") is None
    assert read_json(tmp_path / "dossier" / "a.json") is None


def test_lectures_pendant_des_ecritures(tmp_path):
    cible = tmp_path / "state.json"
    write_json(cible, {"i": -1})
    with ThreadPoolExecutor(4) as pool:
        ecritures = [pool.submit(write_json, cible, {"i": i, "x": "y" * 20000}) for i in range(200)]
        while not all(e.done() for e in ecritures):
            assert read_json(cible) is not None
            time.sleep(0.001)
    [e.result() for e in ecritures]


def test_provisoire_d_une_ecriture_morte_efface_au_passage_suivant(tmp_path):
    """Même celui d'un autre fichier du dossier ; jamais un récent, ni un .part d'une autre brique."""
    vieux, recent = tmp_path / "course.json.0123456789ab.part", tmp_path / "course.json.ba9876543210.part"
    autre = tmp_path / "course.rpy.part"
    for p in (vieux, recent, autre):
        p.write_bytes(b"{")
    os.utime(vieux, (0, 0))
    os.utime(autre, (0, 0))
    write_json(tmp_path / "events.json", {})
    assert not vieux.exists() and recent.exists() and autre.exists()


def test_chemin_dossier_ou_fichier(tmp_path):
    assert COURSE.path(tmp_path) == tmp_path / "course.json"
    assert COURSE.path(tmp_path / "course.json") == tmp_path / "course.json"
    assert MOMENTS.path(tmp_path / "x.moments.json") == tmp_path / "x.moments.json"
    assert DECOUPAGE.path(tmp_path / "circuits" / "180") == tmp_path / "circuits" / "180" / "decoupage.json"


def test_absent_illisible_autre_format(tmp_path):
    with pytest.raises(FileNotFoundError):
        COURSE.load(tmp_path)
    assert COURSE.read(tmp_path) is None
    (tmp_path / "course.json").write_text('{"format": "iretro.cou', encoding="utf-8")   # coupé net
    with pytest.raises(FileNotFoundError):
        COURSE.load(tmp_path)
    (tmp_path / "course.json").write_text('{"format": "iretro.analyse", "version": "1.2"}', encoding="utf-8")
    with pytest.raises(FormatError, match="attendu 'iretro.course'"):
        COURSE.load(tmp_path)
    (tmp_path / "course.json").write_text('[1, 2]', encoding="utf-8")
    assert COURSE.read(tmp_path) is None
    with pytest.raises(FormatError):
        ANALYSE.write(tmp_path, {"format": "iretro.course"})


def test_version_majeure_plus_recente_refusee(tmp_path):
    for fmt in ALL:
        if fmt is TRACE:
            continue
        doc = {"format": fmt.name, "version": f"{fmt.major + 1}.0"}
        with pytest.raises(FormatError, match="plus récente"):
            fmt.check(doc)
        assert not fmt.accepts(doc)
    # une version mineure plus récente se lit telle quelle
    assert COURSE.accepts({"format": "iretro.course", "version": "1.9", "nouveau": 1})


def test_trace_plus_recente_refusee(tmp_path):
    header, rows = simulate.generate(simulate.demo_scenario())
    header["format"], header["version"] = TRACE.name, "2.0"
    simulate.write(str(tmp_path / "t.jsonl.gz"), header, rows[:10])
    with pytest.raises(FormatError):
        tr.read_raw(tmp_path / "t.jsonl.gz")


def test_formats_sans_nom_acceptes_seulement_pour_les_premiers_fichiers():
    assert MOMENTS.accepts({"version": 1, "moments": []})          # moments.json 1.0
    assert TRACE.accepts({"type": "header"})                       # trace 1.0
    assert not COURSE.accepts({"version": "1.0"})                  # course.json a toujours eu « format »


def test_montees_de_version_en_memoire():
    m = MOMENTS.check({"version": 1, "moments": [], "clips": []})
    assert m["version"] == 1 and set(m["iracing"]) == {"version", "source", "build", "sdk"}
    c = COURSE.check({"format": "iretro.course", "version": "1.0", "session": {"version_simulateur": "2026.03"}})
    assert c["version"] == "1.0" and c["iracing"]["version"] == "2026.03" and c["iracing"]["source"] == "WeekendInfo"
    a = ANALYSE.check({"format": "iretro.analyse", "version": "1.0"})
    assert a["iracing"] is None and a["periodes_comparees"] is None
    i = INDEX.check({"format": "iretro.index", "version": "1.0", "courses": [{"id": "x"}]})
    assert i["courses"][0]["iracing"] is None and i["courses"][0]["ecart_meilleur_tour_s"] is None
    assert i["courses"][0]["vignette"] is None and i["courses"][0]["categorie"] is None
    p = POSITIONS.check({"format": "iretro.positions", "version": "1.0", "t": [0.0]})
    assert p["iracing"]["version"] is None
    h = TRACE.check({"type": "header", "session": {"WeekendInfo": {"BuildVersion": "2025.1"}}})
    assert h["iracing"]["version"] == "2025.1"


def test_ancien_tour_theorique_par_virages_remplace_par_celui_des_secteurs():
    old = {"format": "iretro.analyse", "version": "1.3", "voitures": [{"car_idx": 3, "tour_theorique_s": 63.039}],
           "resume": {"meilleur_tour_s": 63.698, "tour_theorique_s": 63.039, "gain_theorique_s": 0.659, "tour_theorique_secteurs_s": 63.2}}
    for _ in range(2):     # relu deux fois : converti une seule
        doc = ANALYSE.check(old)
        assert doc["resume"] == {"meilleur_tour_s": 63.698, "tour_theorique_s": 63.2, "gain_theorique_s": 0.498}
        assert doc["voitures"] == [{"car_idx": 3}]


def test_ancien_moments_json_lu_par_l_extraction(tmp_path):
    """moments.json écrit avant le champ « format » (version 1) : l'extraction le lit pareil."""
    folder, result = make_course(tmp_path)
    ref = course_data.extraire(folder, say=lambda *_: None)
    old = {k: v for k, v in result.items() if k not in ("format", "iracing")}
    old["version"] = 1
    (folder / "moments.json").write_text(json.dumps(old), encoding="utf-8")
    c = course_data.extraire(folder, say=lambda *_: None)
    assert [m["id"] for m in c["moments"]] == [m["id"] for m in ref["moments"]]
    assert c["extraction"]["detection_version"] == "1"


def test_moments_et_course_d_avant_les_evenements_relus():
    """moments.json 1.2 et course.json 1.3 (moments détectés par le montage lui-même) : pas
    d'événement d'events.json, `event_id` à null."""
    m = MOMENTS.check({"format": "iretro.moments", "version": "1.2", "moments": [{"id": "m01", "type": "depart"}],
                       "clips": [], "race_camera_plan": None})
    assert m["moments"][0]["event_id"] is None and m["race_camera_plan"] is None
    c = COURSE.check({"format": "iretro.course", "version": "1.3", "iracing": {}, "fichiers": {"trace": "t"},
                      "voitures": [], "moments": [{"id": "m01", "type": "depart", "retenu": True}]})
    assert c["moments"][0]["event_id"] is None


def test_chaque_moment_renvoie_a_son_evenement(tmp_path):
    """Les moments de course.json renvoient aux événements d'events.json, écrit ensuite par son étape."""
    folder, _ = make_course(tmp_path)
    c = course_data.extraire(folder, say=lambda *_: None)
    events.build(folder, say=lambda *_: None)
    evs = {e["id"]: e for e in formats.EVENTS.load(folder)["events"]}
    assert c["moments"] and all(m["event_id"] in evs for m in c["moments"])
    assert all(evs[m["event_id"]]["peak_s"] == m["peak_s"] for m in c["moments"])
    validate(COURSE, formats.read_json(folder / "course.json"))


def test_detection_ecrit_le_format(tmp_path):
    folder, _ = make_course(tmp_path)
    out = tmp_path / "m.json"
    highlights_main([str(folder / "trace.jsonl.gz"), "-o", str(out)])
    doc = MOMENTS.load(out)
    assert doc["format"] == "iretro.moments" and doc["version"] == MOMENTS.version
    validate(MOMENTS, formats.read_json(out))


def test_fichiers_abimes_et_bom(tmp_path):
    p = POSITIONS.write(tmp_path, {"t": list(range(2000)), "voitures": {}})
    data = bytearray(p.read_bytes())
    for k in range(40, len(data) - 20, 97):   # octets abîmés au milieu, sans couper le fichier
        data[k] ^= 0xFF
    p.write_bytes(bytes(data))
    assert POSITIONS.read(tmp_path) is None
    with pytest.raises(FileNotFoundError):
        POSITIONS.load(tmp_path)
    (tmp_path / "course.json").write_bytes(b'\xef\xbb\xbf{"format": "iretro.course", "version": "1.1"}')
    assert COURSE.read(tmp_path)["format"] == "iretro.course"     # BOM du Bloc-notes accepté


def test_accepts_ne_modifie_pas_le_document():
    doc = {"format": "iretro.index", "version": "1.0", "courses": [{"id": "x"}]}
    assert INDEX.accepts(doc) and doc["courses"] == [{"id": "x"}]


def test_reference_des_virages_jamais_ecrasee_sans_prevenir(tmp_path):
    from iretro.perf import decoupage
    chemin = tmp_path / "circuits" / "180" / "decoupage.json"
    assert decoupage.lire_reference(chemin) is None                 # pas encore de référence
    chemin.parent.mkdir(parents=True)
    chemin.write_text('{"format": "iretro.decoupage", "version": "2.0", "virages": []}', encoding="utf-8")
    with pytest.raises(FormatError, match="plus récente"):
        decoupage.lire_reference(chemin)
    chemin.write_text('{"format": "iretro.decoupage", "virages": [', encoding="utf-8")   # corrigé à la main, cassé
    with pytest.raises(ValueError, match="illisible"):
        decoupage.lire_reference(chemin)


def test_detection_ecrit_le_fichier_demande_quel_que_soit_son_nom(tmp_path):
    folder, _ = make_course(tmp_path)
    out = tmp_path / "sortie.txt"
    highlights_main([str(folder / "trace.jsonl.gz"), "-o", str(out)])
    assert out.is_file() and formats.read_json(out)["format"] == "iretro.moments"


def _conforme(fmt, doc):
    schema = json.loads(fmt.schema.read_text(encoding="utf-8"))
    assert list(Draft202012Validator(schema).iter_errors(doc)) == []


def test_captures_json_ancien_converti_et_nouveau(tmp_path):
    from iretro.formats import CLIP_CAPTURES, clip_captures
    ancien = {"c01": {"fichier": "c01.mp4", "debut_s": 93.85, "synchro": None}}
    (tmp_path / "captures.json").write_text(json.dumps(ancien), encoding="utf-8")
    assert clip_captures(tmp_path) == ancien                      # 1.0 : les clips à la racine
    CLIP_CAPTURES.write(tmp_path, {"clips": ancien})
    doc = json.loads((tmp_path / "captures.json").read_text(encoding="utf-8"))
    assert doc["format"] == "iretro.clip-captures" and doc["version"] == "2.0"
    _conforme(CLIP_CAPTURES, doc)
    assert clip_captures(tmp_path) == ancien
    assert clip_captures(tmp_path / "absent") == {}


def test_plan_de_montage_versionne_et_ancien_relu(tmp_path):
    from iretro import montage
    from iretro.formats import MONTAGE_PLAN
    (tmp_path / "a.mp4").write_bytes(b"")
    ancien = {"version": 1, "moments": [{"clip": "a.mp4"}]}
    _conforme(MONTAGE_PLAN, ancien)
    (tmp_path / "plan.json").write_text(json.dumps(ancien), encoding="utf-8")
    assert len(montage.charger_plan(tmp_path / "plan.json").moments) == 1
    MONTAGE_PLAN.write(tmp_path, {"course": {"tours_total": 12}, "moments": [{"clip": "a.mp4"}]})
    doc = json.loads((tmp_path / "plan.json").read_text(encoding="utf-8"))
    _conforme(MONTAGE_PLAN, doc)
    assert montage.charger_plan(tmp_path / "plan.json").tours_total == 12
    (tmp_path / "plan.json").write_text(json.dumps({**doc, "version": "2.0"}), encoding="utf-8")
    with pytest.raises(montage.ErreurPlan):
        montage.charger_plan(tmp_path / "plan.json")
