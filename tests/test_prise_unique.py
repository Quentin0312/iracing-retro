"""Prise unique (décision du 20/12/2026) : la course est filmée une seule fois, avec le plan de
caméras de toute la course, et les moments sont découpés dans cette vidéo.

Sans iRacing : plan de caméras (highlights), suivi du plan et datation des morceaux
(course_entiere), manifeste versionné (formats), découpe par le montage et l'extraction, contrôle
de la synchro sur une vraie vidéo générée par ffmpeg.
"""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from iretro import cameras
from iretro import course_entiere as ce
from iretro import events, highlights
from iretro import trace as tr
from iretro.formats import FULL_RACE, MOMENTS, passage, segment_at, video_sources, videos_covering
from iretro.retro import reprise

DONNEES = Path(__file__).resolve().parent / "donnees" / "oulton_park"
FFMPEG = shutil.which("ffmpeg")


@pytest.fixture(scope="module")
def oulton():
    trace = tr.load(DONNEES / "trace.jsonl.gz")
    return trace, highlights.detect(trace)


def role_at(plan, t):
    return next((p["role"] for p in plan if p["from_s"] <= t < p["to_s"]), None)


# ---------------------------------------------------------------- plan de caméras de la course

def test_plan_de_toute_la_course_sur_oulton_park(oulton):
    trace, d = oulton
    plan = d["race_camera_plan"]
    assert plan[0]["from_s"] == round(trace.t[0], 2) and plan[-1]["to_s"] == round(trace.t[-1], 2)
    assert all(a["to_s"] == b["from_s"] and a["role"] != b["role"] for a, b in zip(plan, plan[1:]))
    assert {p["role"] for p in plan} <= {"chase", "chase_back"}
    assert all(not cameras.is_forbidden(p["group"]) for p in plan)
    # dans chaque clip, exactement le plan du clip : un moment découpé est filmé comme son clip
    for c in d["clips"]:
        t = c["start_s"]
        while t < c["end_s"]:
            assert role_at(plan, t) == role_at(c["camera_plan"], t), (c["id"], t)
            t += 0.25


def test_plan_de_course_garde_les_clips_et_fond_les_bouts_trop_courts():
    class Cams:
        def __init__(self, base):
            self.base = base

        def segments(self, start, end):
            return [dict(p) for p in self.base]

    s = highlights.Settings()
    base = [{"from_s": 0.0, "to_s": 31.0, "role": "chase_back"}, {"from_s": 31.0, "to_s": 100.0, "role": "chase"}]
    clips = [{"start_s": 10.0, "end_s": 30.0, "camera_plan": [{"from_s": 10.0, "to_s": 30.0, "role": "chase"}]}]
    plan = highlights.race_camera_plan(clips, Cams(base), 0.0, 100.0, s)
    # 1 s de Chase reculée entre la fin du clip et la suite : fondue dans le plan d'avant
    assert plan == [{"from_s": 0.0, "to_s": 10.0, "role": "chase_back"}, {"from_s": 10.0, "to_s": 100.0, "role": "chase"}]

    base = [{"from_s": 0.0, "to_s": 100.0, "role": "chase"}]
    clips = [{"start_s": 40.0, "end_s": 41.0, "camera_plan": [{"from_s": 40.0, "to_s": 41.0, "role": "chase_back"}]}]
    plan = highlights.race_camera_plan(clips, Cams(base), 0.0, 100.0, s)
    # un plan de clip n'est jamais fondu, même court
    assert role_at(plan, 40.5) == "chase_back" and role_at(plan, 39) == role_at(plan, 42) == "chase"
    assert highlights.race_camera_plan(clips, Cams(base), 10.0, 10.0, s) == []


def test_fenetre_glissante_des_cameras_identique_au_calcul_d_avant(oulton):
    """Le plan de toute la course se calcule en un passage : même résultat qu'avant sur un clip."""
    trace, _ = oulton
    s = highlights.Settings()
    cams = highlights.GapCameras(trace, events.find_race(trace), s)
    start, end = 30.0, 260.0
    tr_, ks = trace, list(range(trace.index_at(start), trace.index_at(end + s.cam_lead_s) + 1))
    raw = []
    for k in ks:
        raw.append(cams.raw_role(k, raw[-1] if raw else None))
    old = []
    for i, k in enumerate(ks):                     # calcul d'avant, en O(n²)
        x = tr_.t[k]
        if x > end:
            break
        window = [raw[j] for j in range(i, len(ks)) if tr_.t[ks[j]] <= x + s.cam_lead_s]
        role = max(window, key=cameras.CAMERA_PRIORITY.__getitem__)
        a = max(start, x)
        if old and old[-1]["role"] == role:
            continue
        if old:
            old[-1]["to_s"] = a
        old.append({"from_s": a, "to_s": end, "role": role})
    old[0]["from_s"] = start
    old = [p for p in old if p["to_s"] > p["from_s"]]
    assert cams.segments(start, end) == old


# ---------------------------------------------------------------- filmage (fonctions pures)

def test_plan_resolu_et_camera_a():
    groupes = {"chase": 3, "far chase": 4, "tv1": 9}
    plan = [{"from_s": 0, "to_s": 10, "group": "Far Chase"}, {"from_s": 10, "to_s": 20, "group": "Gyro"},
            {"from_s": 20, "to_s": 30, "group": "TV1"}, {"from_s": 30, "to_s": 40, "group": "Far Chase"}]
    # caméra absente ou interdite : celle par défaut (jamais TV) ; voisins identiques fusionnés
    r = ce.plan_resolu(plan, groupes, "chase")
    assert r == [(0.0, 10.0, "far chase"), (10.0, 30.0, "chase"), (30.0, 40.0, "far chase")]
    assert ce.camera_a(r, -5, "chase") == "far chase"      # avant le plan : le premier
    assert ce.camera_a(r, 15, "chase") == "chase"
    assert ce.camera_a(r, 30, "chase") == "far chase"
    assert ce.camera_a(r, 99, "chase") == "far chase"      # après le damier : le dernier
    assert ce.camera_a(r, None, "chase") == "far chase"
    assert ce.camera_a([], 15, "chase") == "chase"
    assert ce.plan_resolu(None, groupes, "chase") == []


def test_chopper_filmee_seulement_si_le_plan_la_demande_pour_un_choc_en_chaine():
    groupes = {"chase": 3, "far chase": 4, "chopper": 9}
    plan = [{"from_s": 0, "to_s": 10, "role": "chase", "group": "Chopper"}, {"from_s": 10, "to_s": 20, "role": "above", "group": "Chopper"}]
    assert ce.plan_resolu(plan, groupes, "chase") == [(0.0, 10.0, "chase"), (10.0, 20.0, "chopper")]
    assert ce.choisir_camera("Chopper", groupes) == "chase"      # jamais la caméra par défaut


def test_morceaux_dates_bout_a_bout():
    segs = [{"fichier": "a", "debut_s": 3.0, "fin_s": None}, {"fichier": "b", "debut_s": None, "fin_s": None},
            {"fichier": "c", "debut_s": None, "fin_s": 900.0}]
    ce.dater_segments(segs, [400.0, 300.5, 197.0])
    assert [(s["debut_s"], s["fin_s"]) for s in segs] == [(3.0, 403.0), (403.0, 703.5), (703.5, 900.5)]   # vraie durée
    segs = [{"fichier": "a", "debut_s": 3.0, "fin_s": None}, {"fichier": "b", "debut_s": None, "fin_s": None}]
    ce.dater_segments(segs, [None, 10.0])                  # durée inconnue : la suite reste sans date
    assert segs[1]["debut_s"] is None
    segs = [{"fichier": "a", "debut_s": 3.0, "fin_s": None}, {"fichier": "b", "debut_s": None, "fin_s": None}]
    ce.dater_segments(segs, [400.0, 300.5], [{"from_s": 500.0, "to_s": 502.0}])      # 2 s que le replay n'a pas
    assert [(s["debut_s"], s["fin_s"]) for s in segs] == [(3.0, 403.0), (403.0, 705.5)]


def test_decalages_et_bilan():
    changements = [{"t": 3.5, "group": "Chase"}, {"t": 101.0, "group": "Far Chase"},
                   {"t": 300.0, "group": "Chase"}, {"t": 2000.0, "group": "Far Chase"}]

    def trouver(attendu):          # la vidéo commence en vrai 0,25 s plus tôt qu'estimé
        return None if attendu > 250 else attendu + 0.25

    # 3,5 s : trop près du début ; 2000 s : après la fin de la vidéo
    m = ce.decalages(changements, debut_s=3.0, trouver=trouver, fin_video_s=600.0)
    assert m == [0.25]
    assert ce.bilan_synchro(m, 2) == {"checked": 2, "found": 1, "median_offset_s": 0.25, "max_offset_s": 0.25}
    assert ce.bilan_synchro([], 3) == {"checked": 3, "found": 0, "median_offset_s": None, "max_offset_s": None}
    beaucoup = [{"t": 10.0 + i, "group": "Chase"} for i in range(40)]
    assert len(ce.decalages(beaucoup, 0.0, lambda v: v, max_n=8)) == 8


# ---------------------------------------------------------------- manifeste de la course entière

def test_manifeste_versionne_et_ancien_fichier(tmp_path):
    seg = [{"fichier": "courses/c/course_entiere.mp4", "debut_s": 2.9, "fin_s": 806.4, "synchro": "coupe"}]
    m = ce.manifeste(seg, "Far Chase", "10", 2, camera_changes=[{"t": 4.5, "group": "Far Chase"}],
                     sync_check=ce.bilan_synchro([0.01, -0.02], 3))
    FULL_RACE.write(tmp_path, m)
    lu = FULL_RACE.load(tmp_path)
    assert lu["format"] == "iretro.full-race" and lu["version"] == FULL_RACE.version
    assert lu["camera_changes"] == [{"t": 4.5, "group": "Far Chase"}] and lu["sync_check"]["found"] == 2
    from jsonschema import Draft202012Validator
    schema = json.loads(FULL_RACE.schema.read_text(encoding="utf-8"))
    assert not list(Draft202012Validator(schema).iter_errors(json.loads((tmp_path / FULL_RACE.filename).read_text())))
    # fichier 1.0 (avant la prise unique) : une seule caméra
    (tmp_path / FULL_RACE.filename).write_text(json.dumps(
        {"version": 1, "fichier": "x.mp4", "debut_s": 1.0, "fin_s": 2.0, "camera": "Chase", "segments": []}))
    old = FULL_RACE.load(tmp_path)
    assert old["camera_changes"] is None and old["sync_check"] is None and old["version"] == 1
    assert not list(Draft202012Validator(schema).iter_errors(old))


def test_segment_at():
    doc = {"fichier": "a.mp4", "debut_s": 3.0, "fin_s": 900.0,
           "segments": [{"fichier": "a.mp4", "debut_s": 3.0, "fin_s": None},
                        {"fichier": "b.mp4", "debut_s": 403.0, "fin_s": None}]}
    assert segment_at(doc, 100.0) == {"fichier": "a.mp4", "debut_s": 3.0, "fin_s": 403.0}
    assert segment_at(doc, 500.0) == {"fichier": "b.mp4", "debut_s": 403.0, "fin_s": 900.0}
    assert segment_at(doc, 1.0) is None and segment_at(doc, 950.0) is None and segment_at(None, 5.0) is None
    # manifeste 1.0 sans morceaux, ou morceau suivant sans date
    assert segment_at({"fichier": "a.mp4", "debut_s": 3.0, "fin_s": None}, 50.0)["fichier"] == "a.mp4"
    # manifeste 1.0 coupé en deux fichiers, seul le premier daté : rien de sûr après son début
    doc["segments"][1]["debut_s"] = None
    assert segment_at(doc, 500.0) is None and segment_at(doc, 100.0) is None


def test_passage_a_cheval_sur_deux_morceaux():
    doc = {"fichier": "a.mp4", "debut_s": 3.0, "fin_s": 800.0,
           "segments": [{"fichier": "a.mp4", "debut_s": 3.0, "fin_s": 400.0},
                        {"fichier": "b.mp4", "debut_s": 400.0, "fin_s": 800.0}]}
    assert passage(doc, 200.0, 230.0) == {"fichier": "a.mp4", "debut_s": 3.0, "start_s": 200.0, "end_s": 230.0}
    assert passage(doc, 390.0, 410.0)["end_s"] == 400.0                  # coupé à la fin du morceau
    # presque rien dans le premier morceau : pris dans le suivant (le montage refuse moins de 0,5 s)
    assert passage(doc, 399.8, 420.0) == {"fichier": "b.mp4", "debut_s": 400.0, "start_s": 400.0, "end_s": 420.0}
    assert passage(doc, 799.8, 820.0) is None and passage(doc, 1.0, 2.0) is None


def test_moments_1_1_lu_en_1_2(tmp_path, oulton):
    _, d = oulton
    old = {k: v for k, v in d.items() if k != "race_camera_plan"}
    old["version"] = "1.1"
    (tmp_path / "moments.json").write_text(json.dumps(old), encoding="utf-8")
    assert MOMENTS.load(tmp_path)["race_camera_plan"] is None
    assert ce.plan_de_moments(tmp_path) is None
    MOMENTS.write(tmp_path, d)
    assert ce.plan_de_moments(tmp_path) == d["race_camera_plan"]


# ---------------------------------------------------------------- découpe des moments

def test_montage_decoupe_dans_la_course_entiere(tmp_path):
    from iretro.plan_montage import construire
    racine = tmp_path / "iRacingRetro"
    course = racine / "courses" / "c"
    clips = course / "clips"
    clips.mkdir(parents=True)
    (clips / "c01.mp4").write_bytes(b"")                       # filmé à part avant : gardé
    (clips / "captures.json").write_text(json.dumps({"c01": {"fichier": "c01.mp4", "debut_s": 38.1}}))
    for n in ("course_entiere.mp4", "course_entiere-02.mp4"):
        (course / n).write_bytes(b"")
    manifeste = {"fichier": "courses/c/course_entiere.mp4", "debut_s": 3.0, "fin_s": 800.0, "segments": [
        {"fichier": "courses/c/course_entiere.mp4", "debut_s": 3.0, "fin_s": 400.0},
        {"fichier": "courses/c/course_entiere-02.mp4", "debut_s": 400.0, "fin_s": 800.0}]}
    detection = {"race": {"laps": 8}, "player": {"name": "Moi"}, "moments": [], "clips": [
        {"id": "c01", "start_s": 40.0, "end_s": 60.0, "moments": []},
        {"id": "c02", "start_s": 200.0, "end_s": 230.0, "moments": []},
        {"id": "c03", "start_s": 390.0, "end_s": 410.0, "moments": []},     # à cheval sur deux morceaux
        {"id": "c04", "start_s": 500.0, "end_s": 520.0, "moments": []},
        {"id": "c05", "start_s": 399.8, "end_s": 404.0, "moments": []}]}
    plan, avert = construire(detection, clips, manifeste, racine)
    e = {m["source"]["clip"]: m for m in plan["moments"]}
    # filmée en entier : c'est elle qu'on monte, un ancien clip a pu être filmé en petite fenêtre
    assert Path(e["c01"]["clip"]).name == "course_entiere.mp4" and e["c01"]["clip_debut_session_s"] == 3.0
    assert Path(e["c02"]["clip"]).name == "course_entiere.mp4" and e["c02"]["clip_debut_session_s"] == 3.0
    assert (e["c02"]["debut_s"], e["c02"]["fin_s"]) == (200.0, 230.0)
    assert e["c03"]["fin_s"] == 400.0 and any("c03" in w for w in avert)    # coupé à la fin du morceau
    assert Path(e["c04"]["clip"]).name == "course_entiere-02.mp4" and e["c04"]["clip_debut_session_s"] == 400.0
    assert Path(e["c05"]["clip"]).name == "course_entiere-02.mp4" and e["c05"]["debut_s"] == 400.0
    # sans course entière : comme avant, les clips non filmés sont sautés
    plan, avert = construire(detection, clips)
    assert [m["source"]["clip"] for m in plan["moments"]] == ["c01"] and len(avert) == 4
    assert Path(plan["moments"][0]["clip"]).name == "c01.mp4" and plan["moments"][0]["clip_debut_session_s"] == 38.1


def test_course_d_avant_la_prise_unique_pas_refilmee(tmp_path):
    from iretro.formats import MOMENTS
    from iretro.retro import clips_deja_filmes
    clips = tmp_path / "clips"
    clips.mkdir()
    assert not clips_deja_filmes(tmp_path)
    MOMENTS.write(tmp_path, {"moments": [], "clips": [{"id": "c01"}, {"id": "c02"}]})
    (clips / "captures.json").write_text(json.dumps({"c01": {"fichier": "c01.mp4"}, "c02": {"fichier": "c02.mp4"}}))
    (clips / "c01.mp4").write_bytes(b"")
    assert not clips_deja_filmes(tmp_path)       # il en manque un
    (clips / "c02.mp4").write_bytes(b"")
    assert clips_deja_filmes(tmp_path)


def test_extraction_decoupe_comme_le_montage(tmp_path):
    from iretro.course_data import clip_entries
    racine = tmp_path
    course = racine / "courses" / "c"
    course.mkdir(parents=True)
    for n in ("course_entiere.mp4", "course_entiere-02.mp4"):
        (course / n).write_bytes(b"")
    manifeste = {"fichier": "courses/c/course_entiere.mp4", "debut_s": 3.0, "fin_s": 800.0, "segments": [
        {"fichier": "courses/c/course_entiere.mp4", "debut_s": 3.0, "fin_s": 400.0},
        {"fichier": "courses/c/course_entiere-02.mp4", "debut_s": 400.0, "fin_s": 800.0}]}
    clips = [{"id": "c02", "start_s": 200.0, "end_s": 230.0, "duration_s": 30.0},
             {"id": "c03", "start_s": 390.0, "end_s": 410.0, "duration_s": 20.0}]
    e = {c["id"]: c for c in clip_entries(clips, {}, course, racine, manifeste)}
    assert (e["c02"]["fichier"], e["c02"]["video_debut_s"], e["c02"]["fin_s"]) == ("courses/c/course_entiere.mp4", 3.0, 230.0)
    assert (e["c03"]["fin_s"], e["c03"]["duree_s"]) == (400.0, 10.0)      # la vidéo s'arrête là
    (course / "clips").mkdir()                   # anciens clips à part : seulement où la course entière manque
    for n in ("c02.mp4", "c03.mp4"):
        (course / "clips" / n).write_bytes(b"")
    e = {c["id"]: c["fichier"] for c in clip_entries(clips, {}, course, racine, manifeste)}
    assert e == {"c02": "courses/c/course_entiere.mp4", "c03": "courses/c/clips/c03.mp4"}


def test_passage_vu_dans_son_clip_seulement():
    manifeste = {"videos": {"course_entiere": {"segments": [
        {"fichier": "ce.mp4", "video_debut_s": 3.0, "video_fin_s": 800.0}]}},
        "clips": [{"id": "c02", "fichier": "ce.mp4", "video_debut_s": 3.0, "debut_s": 200.0, "fin_s": 230.0},
                  {"id": "c01", "fichier": "c01.mp4", "video_debut_s": 38.4, "debut_s": 40.0, "fin_s": 60.0}]}
    src = video_sources(manifeste)
    assert [v["source"] for v in videos_covering(src, 100.0, 105.0)] == ["course_entiere"]
    v = {x["id"]: x for x in videos_covering(src, 210.0, 215.0)}
    assert v["c02"]["debut_video_s"] == 207.0 and v[None]["debut_video_s"] == 207.0
    assert videos_covering(src, 50.0, 55.0)[1] == {"source": "clip", "id": "c01", "fichier": "c01.mp4",
                                                   "debut_video_s": 11.6, "fin_video_s": 16.6}


def test_reprise(tmp_path):
    out = tmp_path / "videos" / "c.mp4"
    d = tmp_path / "courses" / "c"
    d.mkdir(parents=True)
    assert reprise(d, out) == (False, False)
    out.parent.mkdir()
    out.write_bytes(b"x")                                     # vidéo d'un autre essai, course pas filmée
    assert reprise(d, out) == (False, False)
    (d / "course_entiere.mp4").write_bytes(b"v")
    FULL_RACE.write(d, ce.manifeste([{"fichier": "courses/c/course_entiere.mp4", "debut_s": 3.0, "fin_s": 800.0}],
                                    "Chase", "10", 2))
    os.utime(out, (time.time() - 3600, time.time() - 3600))  # noqa: TID251
    assert reprise(d, out) == (True, False)     # vidéo plus ancienne que la course filmée
    os.utime(out, (time.time() + 10, time.time() + 10))  # noqa: TID251
    assert reprise(d, out) == (True, True)
    FULL_RACE.write(d, ce.manifeste([{"fichier": "courses/c/course_entiere.mp4", "debut_s": 3.0, "fin_s": 300.0}],
                                    "Chase", "10", 2, complete=False))      # iRacing a lâché en plein filmage
    assert reprise(d, out) == (False, False)


# ---------------------------------------------------------------- synchro en cours de vidéo

@pytest.mark.skipif(not FFMPEG, reason="ffmpeg absent")
def test_changement_de_camera_retrouve_dans_la_video(tmp_path):
    from iretro import synchro
    video = tmp_path / "v.mp4"
    # 12 s de vidéo : une image fixe, coupe franche à 8,5 s (comme un changement de caméra)
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=8.5",
                    "-f", "lavfi", "-i", "smptebars=size=320x180:rate=30:duration=3.5",
                    "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]", "-pix_fmt", "yuv420p",
                    str(video)], check=True)
    vu = synchro.trouver_coupe_vers(video, 8.7)
    assert vu is not None and abs(vu - 8.5) < 0.05
    assert synchro.trouver_coupe_vers(video, 4.0) is None         # rien de franc autour de 4 s
    # contrôle de la synchro : la vidéo commence 0,2 s plus tôt que la date estimée
    m = ce.decalages([{"t": 8.5 - synchro.LATENCE_CAMERA_S + 3.0 - 0.2, "group": "Chase"}], debut_s=3.0,
                     trouver=lambda v: synchro.trouver_coupe_vers(video, v), fin_video_s=12.0)
    assert len(m) == 1 and abs(m[0] - 0.2) < 0.05


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg absent")
def test_coupe_faible_chase_vers_chase_reculee(tmp_path):
    """Chase / Chase reculée : même décor, seule la taille de la voiture change ; score de scène
    vers 0,1 (mesuré le 20/12 : 0,06 à 0,15), sous l'ancien seuil de 0,12."""
    from iretro import synchro
    video = tmp_path / "v.mp4"
    voiture = "drawbox=color=red:t=fill:"
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc=size=320x180:rate=30:duration=8,noise=alls=6:allf=t,"
                    f"{voiture}x=130:y=110:w=60:h=40:enable='lt(t,5)',"
                    f"{voiture}x=100:y=90:w=120:h=80:enable='gte(t,5)'",
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    scores = synchro.scores_de_coupe(video, 6.0, 4.0)
    assert scores[0][0] > 4.0                                   # 1re image après -ss écartée (faux score)
    coupe = max(scores, key=lambda x: x[1])
    assert abs(coupe[0] - 5.0) < 0.05 and 0.05 < coupe[1] < 0.12
    assert abs(synchro.trouver_coupe_vers(video, 5.05) - 5.0) < 0.05
    assert abs(synchro.trouver_coupe_vers(video, 5.6, 1.0, contraste=1.5) - 5.0) < 0.05
    assert synchro.trouver_coupe_vers(video, 3.0) is None


def test_consensus_des_changements_de_camera():
    assert ce.consensus([0.63, 0.65, 0.61, -0.4, 0.9]) == 0.63         # fausses coupes isolées écartées
    assert ce.consensus([0.63]) is None                                  # une seule mesure : pas assez
    assert ce.consensus([0.1, 0.12, 0.8, 0.82]) is None                  # deux groupes aussi grands : doute
    assert ce.consensus([]) is None


def test_dater_par_changements():
    """Début estimé faux de +0,63 s (essai du 20/12) : le passage large trouve le décalage, le
    passage étroit l'affine ; une fausse coupe isolée ne pèse pas."""
    vrai = 0.64
    appels = []

    def mesurer(debut, marge, contraste):
        appels.append(marge)
        reste = vrai - (10.0 - debut)                 # décalage qu'il reste à corriger
        if abs(reste) > marge:
            return []
        return [round(reste + e, 3) for e in (0.01, -0.01, 0.0, 0.02)] + ([-0.9] if marge > 0.5 else [])

    ecart, mesures = ce.dater_par_changements(10.0, mesurer)
    assert appels == [ce.MARGE_LARGE_S, ce.MARGE_ETROITE_S]
    assert abs(ecart - vrai) < 0.02 and max(abs(m) for m in mesures) < 0.05
    assert ce.dater_par_changements(10.0, lambda d, m, c: [0.3]) == (None, [0.3])   # une seule coupe : pas assez
