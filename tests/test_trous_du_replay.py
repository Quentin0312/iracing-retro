"""Le jeu s'est figé pendant la course : le replay n'a pas ces secondes, la vidéo non plus.

La vraie course d'Oulton Park, à laquelle il manque trois passages : quel que soit le fichier ou l'écran qui la montre,
un instant de la course doit tomber sur l'image de cet instant, avant comme après chaque trou.
"""
import gzip
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from iretro import course_data, events, highlights, moments_view, plan_montage, plan_semaine, race_view, simulate, trace as tr
from iretro.formats import (COURSE, FULL_RACE, MOMENTS, SCHEMAS_DIR, passage, session_time, tape_time, time_jumps, video_sources,
                            video_time, videos_covering)
from iretro.semaine.videos import fenetre_video

OULTON = Path(__file__).parent / "donnees" / "oulton_park" / "trace.jsonl.gz"
RACE = 2                                                       # numéro de la session de course
HOLES = [(55.0, 57.0), (380.0, 381.5), (732.5, 733.5)]         # dans une bataille, un incident évité et un ralenti
JUMPS = [{"from_s": a, "to_s": b} for a, b in HOLES]
BEGINS_S, ENDS_S = 3.2, 785.0                                  # ce que montre la vidéo
FILM = f"courses/figee/{FULL_RACE.filename.replace('.json', '.mp4')}"

# L'heure de session de chaque image de la vidéo, à 60 images par seconde : ce qu'on voit vraiment, sans passer par le code essayé.
IMAGES = [k / 60 for k in range(round(BEGINS_S * 60), round(ENDS_S * 60)) if not any(round(a * 60) < k <= round(b * 60) for a, b in HOLES)]


def shown(video_s):
    """L'instant de la course qu'on voit après `video_s` secondes de vidéo."""
    return pytest.approx(IMAGES[min(round(video_s * 60), len(IMAGES) - 1)], abs=0.02)


def frozen(rows):
    """Les relevés d'un jeu qui s'est figé : ceux des trous manquent, les images du replay se suivent quand même."""
    kept = [r for r in rows if r.get("SessionNum") != RACE or not any(a < r["SessionTime"] < b for a, b in HOLES)]
    first = next(r["ReplayFrameNum"] - round(r["SessionTime"] * 60) for r in kept if r.get("SessionNum") == RACE)
    return [r if r.get("SessionNum") != RACE else
            {**r, "ReplayFrameNum": first + round((r["SessionTime"] - sum(b - a for a, b in HOLES if r["SessionTime"] >= b)) * 60)} for r in kept]


@pytest.fixture(scope="module")
def root(tmp_path_factory):
    root = tmp_path_factory.mktemp("retro")
    folder = root / "courses" / "figee"
    folder.mkdir(parents=True)
    with gzip.open(OULTON, "rt", encoding="utf-8") as f:
        lines = [json.loads(line) for line in f]
    simulate.write(str(folder / "trace.jsonl.gz"), lines[0], frozen([x for x in lines if x["type"] == "s"]))
    MOMENTS.write(folder, highlights.filter_score(highlights.detect(tr.load(folder / "trace.jsonl.gz")), 25))
    (root / FILM).write_bytes(b"")
    film = {"fichier": FILM, "debut_s": BEGINS_S, "fin_s": ENDS_S}
    FULL_RACE.write(folder, {**film, "camera": "Chase", "car_number": "1", "session_num": RACE, "complete": True, "segments": [film],
                             "camera_changes": None, "sync_check": None, "time_jumps": JUMPS})
    events.build(folder, say=lambda *_: None)
    course_data.extraire(folder, say=lambda *_: None)
    return root


@pytest.fixture(scope="module")
def folder(root):
    return root / "courses" / "figee"


@pytest.fixture(scope="module")
def course(folder):
    return COURSE.load(folder)


def test_l_horloge_de_la_video():
    """Sans les secondes qui manquent, et retour ; sans trou, celle de la course, au bit près."""
    for t in (0.0, 54.99, 55.0, 57.01, 200.123, 380.0, 381.51, 740.0):
        assert session_time(tape_time(t, JUMPS), JUMPS) == pytest.approx(t)
        assert tape_time(t, []) == session_time(t, []) == t and video_time(t, BEGINS_S, []) == t - BEGINS_S
    assert {round(tape_time(t, JUMPS), 6) for t in (55.0, 55.7, 57.0)} == {55.0}       # aucune image ne montre ces instants
    for video_s in (0.0, 51.7, 51.9, 400.0, 760.0):
        assert session_time(tape_time(BEGINS_S, JUMPS) + video_s, JUMPS) == pytest.approx(shown(video_s))


def test_trous_retrouves_dans_la_trace(folder):
    found = tr.load(folder / "trace.jsonl.gz").time_jumps
    assert len(found) == len(HOLES) and tr.load(OULTON).time_jumps == []
    for hole, (a, b) in zip(found, HOLES):
        assert hole["from_s"] == pytest.approx(a, abs=0.14)                              # à un relevé près
        assert hole["to_s"] - hole["from_s"] == pytest.approx(b - a, abs=0.02)           # à l'image près


STEP = 16                                       # lecture en x16 : une image relevée sur seize


@pytest.mark.parametrize("name, times, images, expected", [
    ("chaque image", [k / 60 for k in range(400)], range(400), []),
    ("heure au centième", [round(k * STEP / 60, 2) for k in range(400)], range(0, 400 * STEP, STEP), []),
    ("image datée de travers", [k * STEP / 60 + (0.08 if k % 50 == 7 else 0) for k in range(400)], range(0, 400 * STEP, STEP), []),
    ("un seul relevé loin des autres", [k * STEP / 60 + (3.0 if k == 200 else 0) for k in range(400)], range(0, 400 * STEP, STEP), []),
    ("sans numéro d'image", [k / 60 for k in range(400)], [None] * 400, []),
    ("numéros qui ne bougent pas", [k / 60 for k in range(400)], [0] * 400, []),
    ("numéros d'une autre cadence", [k / 60 + (2.0 if k > 200 else 0) for k in range(400)], [k // 2 for k in range(400)], []),
    ("aucun relevé", [], [], []),
    ("un seul relevé", [1.0], [60], []),
    ("figé une fois", [round(k * STEP / 60 + (1.95 if k >= 200 else 0), 2) for k in range(400)], range(0, 400 * STEP, STEP), [1.95]),
    ("figé deux fois de suite", [k * STEP / 60 + (1.5 if k >= 200 else 0) + (2.0 if k >= 206 else 0) for k in range(400)],
     range(0, 400 * STEP, STEP), [1.5, 2.0]),
])
def test_ce_qui_est_un_trou(name, times, images, expected):
    found = tr.find_time_jumps(times, list(images))
    assert [round(h["to_s"] - h["from_s"], 2) for h in found] == [pytest.approx(x, abs=0.02) for x in expected]


def test_un_fichier_d_avant_n_a_pas_de_trou(tmp_path, folder, course):
    old = json.loads((folder / FULL_RACE.filename).read_text(encoding="utf-8"))
    del old["time_jumps"]
    (tmp_path / FULL_RACE.filename).write_text(json.dumps({**old, "version": "1.2"}), encoding="utf-8")
    assert FULL_RACE.load(tmp_path)["time_jumps"] == []
    old = json.loads(json.dumps({**course, "version": "1.12"}))
    del old["videos"]["course_entiere"]["time_jumps"]
    (tmp_path / COURSE.filename).write_text(json.dumps(old), encoding="utf-8")
    assert time_jumps(COURSE.load(tmp_path)) == [] and time_jumps({"videos": {"course_entiere": None}}) == time_jumps({}) == []


def test_un_passage_se_mesure_sur_la_video():
    """Trois secondes de course dont deux et demie manquent : il ne reste rien à montrer."""
    film = {"segments": [{"fichier": "a.mp4", "debut_s": 0.0, "fin_s": 100.0}], "time_jumps": [{"from_s": 50.0, "to_s": 52.6}]}
    assert passage(film, 49.9, 52.9) is None
    assert passage(film, 49.0, 53.0) == {"fichier": "a.mp4", "debut_s": 0.0, "start_s": 49.0, "end_s": 53.0}


def test_mes_moments(folder):
    moments = moments_view.race_moments(folder)
    crossed = [m for m in moments if any(m["start_s"] < a and b < m["end_s"] for a, b in HOLES)]
    assert len(crossed) == 2                                                             # les deux premiers trous sont dedans
    for m in moments:
        assert m["videos"] and all((m["start_s"], m["peak_s"], m["end_s"]) == (shown(v["start_s"]), shown(v["peak_s"]), shown(v["end_s"]))
                                   for v in m["videos"])


def test_la_semaine_et_l_analyse(course):
    sources = video_sources(course)
    for start, end, peak in ((20.0, 30.0, 25.0), (50.0, 60.0, 58.0), (300.0, 310.0, 301.0), (700.0, 760.0, 750.0)):
        for v in videos_covering(sources, start, end):
            assert (start, end) == (shown(v["debut_video_s"]), shown(v["fin_video_s"]))
        videos, _, _ = fenetre_video(course, start, end, peak)
        assert videos and all(peak == shown(v["peak_video_s"]) for v in videos)


def test_la_vignette(course):
    best = max((m for m in course["moments"] if m["retenu"] and m["type"] not in ("depart", "arrivee")), key=lambda m: m["score"])
    assert best["peak_s"] > HOLES[0][1]
    assert best["peak_s"] == shown(course_data.index_entry(course)["vignette"]["instant_s"])


def drawn(moment, t):
    """L'instant de la course qu'on voit quand le montage en est à l'instant `t` de ce moment."""
    return shown(t - moment["clip_debut_session_s"])


def test_le_montage_de_la_course(folder, root):
    kept = MOMENTS.load(folder)
    plan, warnings = plan_montage.construire(kept, folder / "clips", FULL_RACE.load(folder), root)
    clips, begins = {c["id"]: c for c in kept["clips"]}, {m["id"]: m["start_s"] for m in kept["moments"]}
    assert not warnings and len(plan["moments"]) == len(clips)
    assert sum(any(c["start_s"] < a and b < c["end_s"] for a, b in HOLES) for c in clips.values()) == 3
    for m in plan["moments"]:
        clip = clips[m["source"]["clip"]]
        assert (clip["start_s"], clip["end_s"]) == (drawn(m, m["debut_s"]), drawn(m, m["fin_s"]))
        assert [x["t"] for x in clip["overlay"] if not any(a < x["t"] < b for a, b in HOLES)] == [
            drawn(m, d["t"]) for d, x in zip(m["donnees"], clip["overlay"], strict=True) if not any(a < x["t"] < b for a, b in HOLES)]
        assert sorted(max(begins[i], clip["start_s"]) for i in clip["moments"]) == [drawn(m, b["t"]) for b in m["bandeaux"]]
        assert [(r["from_s"], r["to_s"]) for r in clip["slow_motion"]] == [(drawn(m, r["debut_s"]), drawn(m, r["fin_s"])) for r in m["ralentis"]]
    assert any(r["from_s"] < a and b < r["to_s"] for c in clips.values() for r in c["slow_motion"] for a, b in HOLES)


def test_le_resume_de_la_semaine(course, root):
    start, end = 50.0, 60.0
    (video, *_), _, _ = fenetre_video(course, start, end, 52.0)
    moment = {"id": "figee/e01", "course": "figee", "moment": "e01", "type": "battle", "adversaire": None, "debut_s": start, "fin_s": end, "video": video}
    plan, warnings = plan_semaine.build({"montage": {"moments": [moment]}}, root)
    (m,) = plan["moments"]
    assert not warnings and m["donnees"] and (start, end) == (drawn(m, m["debut_s"]), drawn(m, m["fin_s"]))
    assert m["fin_s"] - m["debut_s"] == pytest.approx(end - start - 2.0)


def test_le_lecteur_d_une_course(course, folder, root):
    """Il reçoit les trous, et seulement quand il y en a ; il en tire l'horloge de la vidéo (`playlist.ts`)."""
    assert race_view.videos(course, root)["time_jumps"] == JUMPS
    view = race_view.build(folder, root)
    schema = json.loads((SCHEMAS_DIR / "race-view.schema.json").read_text(encoding="utf-8"))
    assert not list(Draft202012Validator(schema).iter_errors(json.loads(json.dumps(view))))
    without = {**course, "videos": {**course["videos"], "course_entiere": {**course["videos"]["course_entiere"], "time_jumps": []}}}
    assert "time_jumps" not in race_view.videos(without, root)
