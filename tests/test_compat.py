"""Tests de la lecture tolérante des données d'iRacing (iretro/compat.py) : un
champ manquant, nouveau, renommé ou d'un type inattendu ne casse rien, la
version d'iRacing est notée dans chaque fichier extrait, et les fichiers déjà
écrits (format 1.0) restent lisibles.

Données synthétiques uniquement (iretro.simulate) : aucun besoin d'iRacing.
"""
import copy
import gzip
import json

from pathlib import Path

import pytest

from iretro import compat, course_data, highlights, perf, trace as tr
from iretro.formats import COURSE, POSITIONS
from iretro.perf import donnees
from tests.test_course_data import ellipse, make_course, with_heading

VERSION_IR = "2026.12.10.01"


def strict_json(data: bytes | str):
    """json.loads qui refuse NaN et Infinity, comme JavaScript dans l'appli."""
    def refuse(c):
        raise ValueError(f"constante non standard : {c}")
    return json.loads(data, parse_constant=refuse)


def quiet(*_):
    pass


def with_version(header, rows):
    header["session"]["WeekendInfo"]["BuildVersion"] = VERSION_IR
    header["session"]["WeekendInfo"]["BuildType"] = "Release"
    header["iracing"] = {"version": VERSION_IR, "source": "WeekendInfo", "build": "Release", "sdk": 2}
    header["format"], header["version"] = "iretro.trace", "1.1"
    return header, rows


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    folder, _ = make_course(tmp_path_factory.mktemp("ref"))
    return course_data.extraire(folder, say=quiet)


def essentials(c):
    """Ce qui doit rester identique quelle que soit la forme des données."""
    me = next(v for v in c["voitures"] if v["car_idx"] == c["pilote"]["car_idx"])
    return (c["resultat"]["grille"], c["resultat"]["arrivee"], len(c["voitures"]),
            [lap["n"] for lap in me["tours"]], [m["type"] for m in c["moments"]])


# ---------------------------------------------------------------- fonctions de base

def test_acces_tolerant():
    data = {"a": {"b": [10, {"c": 3}]}, "n": None}
    assert compat.get(data, "a", "b", 1, "c") == 3
    assert compat.get(data, "a", "x", default=0) == 0
    assert compat.get(data, "a", "b", 9) is None
    assert compat.get(data, "a", "b", "c") is None          # liste indexée par un texte
    assert compat.get("pas un dict", "a") is None
    assert compat.get(data, "n", default="?") == "?"
    assert compat.as_dict(None) == {} and compat.as_list("abc") == []


def test_nombres():
    assert compat.to_float("23.5 C") == 23.5
    assert compat.to_float("3,2 m/s") == 3.2
    assert compat.to_float(float("nan")) is None and compat.to_float(float("inf")) is None
    assert compat.to_float(True) is None and compat.to_float("abc") is None and compat.to_float("") is None
    assert compat.to_int("4") == 4 and compat.to_int(4.0) == 4 and compat.to_int(4.5) is None
    assert compat.to_int(True) == 1


def test_version_majeure():
    assert compat.major("1.1") == 1 and compat.major(2) == 2 and compat.major("v3.0") == 3
    assert compat.major(None) == 1 and compat.major("n'importe quoi") == 1 and compat.major(None, 0) == 0


def test_variables_renommees():
    assert compat.resolve_vars(["TrackTempCrew", "Speed", "Absente"], ["TrackTemp", "Speed"]) == \
        {"TrackTempCrew": "TrackTemp", "Speed": "Speed"}
    # le nom habituel gagne quand les deux existent
    assert compat.resolve_vars(["TrackTempCrew"], ["TrackTemp", "TrackTempCrew"]) == {"TrackTempCrew": "TrackTempCrew"}
    assert compat.normalise_row({"TrackTemp": 30.0}) == {"TrackTemp": 30.0, "TrackTempCrew": 30.0}
    assert compat.normalise_row({"TrackTemp": 30.0, "TrackTempCrew": 31.0})["TrackTempCrew"] == 31.0
    assert compat.missing_vars(["SessionTime", "SessionState"]) == ["CarIdxLapDistPct"]


def test_version_iracing():
    vide = {"version": None, "source": None, "build": None, "sdk": None}
    info = compat.iracing_info({"WeekendInfo": {"BuildVersion": VERSION_IR, "BuildType": "Release"}}, 2, "autre")
    assert info == {"version": VERSION_IR, "source": "WeekendInfo", "build": "Release", "sdk": 2}
    # dans un vrai replay, BuildVersion vaut null : version du simulateur installé
    replay = {"WeekendInfo": {"BuildVersion": None, "BuildType": "Release"}}
    assert compat.iracing_info(replay, 2, "2026.12.16.02") == \
        {"version": "2026.12.16.02", "source": "installation", "build": "Release", "sdk": 2}
    assert compat.iracing_info(None) == vide
    assert compat.iracing_info({"WeekendInfo": "cassé"}) == vide
    assert compat.merge_info({"version": None, "sdk": 2}, {"version": "x"}) == {**vide, "version": "x", "sdk": 2}


def test_version_du_simulateur_installe(tmp_path):
    sim = tmp_path / "iRacing"
    sim.mkdir()
    (sim / "version_system.txt").write_text("2026.12.16.02\n", encoding="utf-8")
    assert compat.installed_version([tmp_path / "absent", sim]) == "2026.12.16.02"
    assert compat.installed_version([tmp_path / "absent"]) is None
    env = {"ProgramFiles(x86)": str(tmp_path)}
    assert compat.sim_dirs(env) == [sim]
    assert compat.sim_dirs(env, extra=[None, "Y"]) == [Path("Y"), sim]
    (sim / "version_system.txt").write_text("x" * 500, encoding="utf-8")       # pas un numéro de version
    assert compat.installed_version([sim]) is None


def test_json_standard():
    out = compat.json_safe({"a": float("nan"), "b": (1, float("inf")), 3: b"ok", "d": {1, 2} and None})
    assert out == {"a": None, "b": [1, None], "3": "ok", "d": None}
    strict_json(json.dumps(out))


def test_sdk_absent_ou_bizarre():
    from iretro import common, scan_replay

    class FauxIR:
        _header = type("H", (), {"version": 2})()

        def __init__(self, data):
            self.data = data

        def __getitem__(self, k):
            if k == "Casse":
                raise KeyError(k)    # type de variable inconnu du SDK
            return self.data.get(k)

    ir = FauxIR({"DriverInfo": {"DriverCarIdx": 3, "Drivers": ["pas un dict", {"CarIdx": 3, "UserName": "Moi"}]},
                 "CameraInfo": {"Groups": [None, {"GroupNum": 1, "GroupName": "Chase"}]},
                 "SessionInfo": {"Sessions": "cassé"}})
    assert common.player_car(ir)["name"] == "Moi"
    assert common.camera_groups(ir) == [{"num": 1, "name": "Chase"}]
    assert common.camera_group_nums(ir) == {"chase": 1}
    assert scan_replay._read(ir, "Casse") is None
    assert scan_replay.race_session_num(ir) == 0
    assert compat.sdk_version(ir) == 2 and compat.sdk_version(object()) is None
    vide = FauxIR({})
    assert common.player_car(vide) == {"car_idx": None} and common.camera_groups(vide) == []
    assert common.camera_group_nums(vide) == {}


# ---------------------------------------------------------------- traces de formes variées

def test_champs_nouveaux_ignores(tmp_path, reference):
    def ajoute(header, rows):
        header["NouveauChamp"] = {"x": 1}
        header["session"]["NouvelleSection"] = {"Truc": [1, 2]}
        header["session"]["WeekendInfo"]["NouvelleCle"] = "y"
        for d in header["session"]["DriverInfo"]["Drivers"]:
            d["NouveauChampPilote"] = 42
        for r in rows:
            r["CarIdxNouvelleVariable"] = [0.5] * len(r["CarIdxLapDistPct"])
            r["NouveauScalaire"] = "z"
        return header, rows

    folder, _ = make_course(tmp_path, transform=ajoute)
    with gzip.open(folder / "trace.jsonl.gz", "at", encoding="utf-8") as f:
        f.write(json.dumps({"type": "nouveau_type_de_ligne", "x": 1}) + "\n")
    c = course_data.extraire(folder, say=quiet)
    assert essentials(c) == essentials(reference)


def test_champs_manquants(tmp_path):
    def retire(header, rows):
        s = header["session"]
        for k in ("WeekendInfo", "SplitTimeInfo"):
            s.pop(k, None)
        for d in s["DriverInfo"]["Drivers"]:
            for k in ("CarClassID", "IRating", "CarScreenName", "UserID"):
                d.pop(k, None)
        header.pop("camera_groups", None)
        for r in rows:
            for k in ("CarIdxLapCompleted", "SessionState", "CarIdxOnPitRoad"):
                r.pop(k, None)
        return header, rows

    folder, _ = make_course(tmp_path, transform=retire)
    c = course_data.extraire(folder, say=quiet)
    assert c["circuit"]["nom"] is None and c["plateau"]["sof_estime"] is None
    assert c["secteurs"]["source"].startswith("découpage égal")
    assert c["iracing"] == {"version": None, "source": None, "build": None, "sdk": None}
    assert c["resultat"]["tours"] > 0


def test_types_inattendus(tmp_path, reference):
    def abime(header, rows):
        header["session"]["SplitTimeInfo"]["Sectors"].append({"SectorStartPct": "pas un nombre"})
        header["session"]["SplitTimeInfo"]["Sectors"].append("pas un dict")
        header["session"]["DriverInfo"]["Drivers"].append("pas un dict")
        header["session"]["WeekendInfo"]["TrackAirTemp"] = None
        for i, r in enumerate(rows):
            r["SessionState"] = str(r["SessionState"])          # nombre écrit en texte
            if i % 50 == 7:
                r["CarIdxTrackSurface"] = None                    # tableau absent sur un échantillon
        rows.insert(10, {"type": "s", "SessionTime": "illisible", "SessionNum": 0})
        return header, rows

    folder, _ = make_course(tmp_path, transform=abime)
    c = course_data.extraire(folder, say=quiet)
    assert essentials(c)[:4] == essentials(reference)[:4]
    assert c["secteurs"]["source"] == "SplitTimeInfo" and c["conditions"]["air_c"] is None


def test_variable_renommee(tmp_path):
    def renomme(header, rows):
        for r in rows:
            r["TrackTemp"] = 30.0           # ancien nom seulement
        return header, rows

    folder, _ = make_course(tmp_path, transform=renomme)
    c = course_data.extraire(folder, say=quiet)
    assert c["conditions"]["piste_moyenne_c"] == 30.0


def test_trace_coupee_et_lignes_illisibles(tmp_path, reference):
    folder, _ = make_course(tmp_path)
    path = folder / "trace.jsonl.gz"
    lines = gzip.decompress(path.read_bytes()).decode("utf-8").splitlines()
    lines.insert(5, "{pas du json")
    lines.insert(9, "[1, 2, 3]")
    lines.insert(12, json.dumps({"type": "incident"}))     # marqueur sans instant
    data = gzip.compress(("\n".join(lines) + "\n").encode("utf-8"))
    path.write_bytes(data[: int(len(data) * 0.9)])        # PC éteint pendant l'écriture
    header, rows, _ = tr.read_raw(path)
    assert header["read_issues"] == {"bad_lines": 2, "truncated": True}
    assert 0 < len(rows) < len(lines)
    c = course_data.extraire(folder, say=quiet)
    assert c["extraction"]["lecture_trace"]["tronquee"] is True
    assert c["resultat"]["grille"] == reference["resultat"]["grille"]


def test_trace_illisible(tmp_path):
    p = tmp_path / "trace.jsonl.gz"
    p.write_bytes(b"\x1f\x8b pas du gzip")
    with pytest.raises(ValueError):
        tr.read_raw(p)


def test_nan_ecrit_en_null(tmp_path):
    def nan(header, rows):
        for i, r in enumerate(rows):
            r["Speed"] = float("nan") if i % 3 == 0 else 50.0
            r["CamCarIdx"] = header["player"]["car_idx"]
        header["scalar_vars"] = ["SessionTime", "Speed", "CamCarIdx"]
        return header, rows

    folder, _ = make_course(tmp_path, transform=nan)
    course_data.extraire(folder, say=quiet)
    pos = strict_json(gzip.decompress((folder / "positions.json.gz").read_bytes()))
    assert pos["camera"]["Speed"][0] is None and pos["camera"]["Speed"][1] == 50.0
    strict_json((folder / "course.json").read_bytes())


# ---------------------------------------------------------------- version d'iRacing dans chaque fichier

def test_version_dans_chaque_fichier(tmp_path):
    length, at = ellipse()

    def both(header, rows):
        return with_heading(length, at, noise=0.01)(*with_version(header, rows))

    folder, moments = make_course(tmp_path, transform=both)
    assert moments["iracing"]["version"] == VERSION_IR                    # moments.json
    c = course_data.extraire(folder, say=quiet)
    assert c["version"] == COURSE.version
    assert c["iracing"] == {"version": VERSION_IR, "source": "WeekendInfo", "build": "Release", "sdk": 2}
    assert c["session"]["version_simulateur"] == VERSION_IR              # champ 1.0 gardé
    assert POSITIONS.load(folder)["iracing"]["version"] == VERSION_IR
    circ = json.loads((folder / "circuit.json").read_text(encoding="utf-8"))
    assert circ["iracing"]["version"] == VERSION_IR
    idx = json.loads((folder.parent / "index.json").read_text(encoding="utf-8"))
    assert idx["version"] == "1.3" and idx["courses"][0]["iracing"]["version"] == VERSION_IR
    # analyse.json reprend la version notée dans course.json
    doc = perf.analyser_dossier(folder, racine=folder.parent.parent)
    assert doc["version"] == perf.VERSION == "1.5" and doc["iracing"]["version"] == VERSION_IR
    assert perf.charger(folder)["iracing"]["version"] == VERSION_IR


# ---------------------------------------------------------------- anciens fichiers

def test_ancien_course_json_lisible(tmp_path):
    folder, _ = make_course(tmp_path, transform=with_version)
    c = course_data.extraire(folder, say=quiet)
    ancien = copy.deepcopy(c)
    ancien["version"] = "1.0"
    del ancien["iracing"]
    del ancien["extraction"]["lecture_trace"]
    (folder / "course.json").write_text(json.dumps(ancien), encoding="utf-8")
    pos = json.loads(gzip.decompress((folder / "positions.json.gz").read_bytes()))
    pos["version"] = "1.0"
    del pos["iracing"]
    (folder / "positions.json.gz").write_bytes(gzip.compress(json.dumps(pos).encode("utf-8")))

    lu = course_data.load(folder)
    assert lu["version"] == "1.0"                                          # le fichier n'est pas réécrit
    assert lu["iracing"] == {"version": VERSION_IR, "source": "WeekendInfo", "build": None, "sdk": None}
    assert POSITIONS.load(folder)["iracing"]["version"] is None
    assert donnees.charger(folder).manifeste["iracing"]["version"] == VERSION_IR
    course_data.update_index(folder.parent)
    idx = json.loads((folder.parent / "index.json").read_text(encoding="utf-8"))
    assert idx["courses"][0]["iracing"]["version"] == VERSION_IR


def test_ancienne_trace_sans_version(tmp_path, reference):
    # les traces écrites avant ce changement n'ont ni « format », ni « iracing »
    folder, _ = make_course(tmp_path)
    with gzip.open(folder / "trace.jsonl.gz", "rt", encoding="utf-8") as f:
        brut = json.loads(f.readline())
    assert "iracing" not in brut and "version" not in brut
    header, _, _ = tr.read_raw(folder / "trace.jsonl.gz")   # complétée à la lecture (formats.TRACE)
    assert set(header["iracing"]) == set(compat.INFO_KEYS) and "version" not in header
    c = course_data.extraire(folder, say=quiet)
    assert essentials(c) == essentials(reference)


def test_version_plus_recente_refusee(tmp_path):
    folder, _ = make_course(tmp_path)
    c = course_data.extraire(folder, say=quiet)
    c["version"] = "2.0"
    (folder / "course.json").write_text(json.dumps(c), encoding="utf-8")
    with pytest.raises(ValueError):
        course_data.load(folder)


def test_detection_sur_trace_abimee(tmp_path):
    def abime(header, rows):
        for r in rows[::40]:
            r["CarIdxLapDistPct"] = None
        return header, rows

    folder, result = make_course(tmp_path, transform=abime)
    assert result["moments"] and highlights.summary(result)


def test_moment_illisible_retire_des_clips():
    retained = {"moments": [{"id": "m1", "type": "depart", "start_s": 10.0, "score": 90},
                            {"id": "m2", "type": "incident", "start_s": None, "score": 80}],
                "clips": [{"id": "c1", "moments": ["m1", "m2"]}]}
    full = {"moments": [{"id": "m01", "type": "depart", "start_s": 10.2, "end_s": 20.0, "score": 90}]}
    moments, clips = course_data.merge_moments(retained, full)
    assert [m["id"] for m in moments] == ["m1"] and clips[0]["moments"] == ["m1"]
