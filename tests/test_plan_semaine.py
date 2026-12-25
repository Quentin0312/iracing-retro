"""Le résumé de la semaine en un fichier vidéo : son plan de montage."""
import json
import shutil
from pathlib import Path

import pytest

from iretro import montage, plan_semaine
from iretro.formats import MONTAGE_PLAN

OULTON = Path(__file__).parent / "donnees" / "oulton_park" / "trace.jsonl.gz"


def _moment(course, type_, start, video="courses/{}/course.mp4", offset=90.0):
    return {"id": f"{course}/e01", "course": course, "moment": "e01", "type": type_, "adversaire": "Anna Keller",
            "debut_s": start, "fin_s": start + 20,
            "video": {"fichier": video.format(course), "debut_video_s": start - offset, "fin_video_s": start - offset + 20}}


@pytest.fixture
def root(tmp_path):
    for course in ("a", "b"):
        folder = tmp_path / "courses" / course
        folder.mkdir(parents=True)
        (folder / "course.mp4").write_bytes(b"")
    shutil.copy(OULTON, tmp_path / "courses" / "a" / "trace.jsonl.gz")
    return tmp_path


def test_plan_de_la_semaine(root):
    doc = {"semaine": {"circuit": {"nom_affiche": "Oulton Park"}, "du": "2026-12-19T20:00:00", "au": "2026-12-21T20:00:00"},
           "montage": {"moments": [_moment("a", "overtake", 300.0), _moment("b", "finish", 400.0),
                                   _moment("b", "battle", 500.0, video="courses/{}/perdue.mp4")]}}
    plan, warnings = plan_semaine.build(doc, root)
    assert len(warnings) == 2 and "perdue.mp4" in warnings[1] and "trace de b absente" in warnings[0]
    first, second = plan["moments"]
    assert (first["titre"], first["note"], first["type"]) == ("Dépassement", "Anna Keller", "depassement_fait")
    assert first["clip_debut_session_s"] == 90.0      # la première image de la course entière
    assert first["tours_total"] == 7 and first["donnees"][0]["position"] >= 1
    assert second["titre"] == "Arrivée serrée" and "donnees" not in second

    MONTAGE_PLAN.write(root / "plan.json", plan)
    read = montage.charger_plan(root / "plan.json")
    assert [m.tours_total for m in read.moments] == [7, None]


def test_tous_les_types_d_action_ont_un_titre(root):
    """Les types d'`iretro.actions` : un type sans titre arrêterait la vidéo."""
    kinds = ("start", "overtake", "battle", "avoidance", "finish")
    plan, _ = plan_semaine.build({"montage": {"moments": [_moment("b", k, 300.0) for k in kinds]}}, root)
    assert [m["titre"] for m in plan["moments"]] == ["Départ", "Dépassement", "Bataille", "Incident évité", "Arrivée serrée"]


def test_l_approche_de_l_adversaire(root, monkeypatch):
    """Dite pour un duel, avec l'adversaire et le début de l'événement ; jamais pour un départ."""
    seen = []
    monkeypatch.setattr(plan_semaine, "closing_pace", lambda trace, car, before, faults:
                        seen.append((car, before, faults)) or {"s_per_lap": -0.7, "laps": 3})
    event = {"id": "e01", "kind": "battle", "start_s": 298.0, "peak_s": 310.0, "opponent": {"car_idx": 4, "name": "Anna Keller"}}
    fault = {"id": "e02", "kind": "mistake", "start_s": 200.0, "peak_s": 201.0, "end_s": 207.0, "opponent": None}
    doc = {"montage": {"moments": [_moment("a", "battle", 300.0)]}}
    for kind, pace in (("battle", {"s_par_tour": -0.7, "tours": 3}), ("start", None)):
        monkeypatch.setattr(plan_semaine.EVENTS.__class__, "read", lambda self, folder, k=kind: {"events": [{**event, "kind": k}, fault]})
        moment = plan_semaine.build(doc, root)[0]["moments"][0]
        assert (moment.get("bandeaux") or [{}])[0].get("rythme") == pace
    assert seen == [(4, 298.0, [(201.0, 207.0)])]


def test_une_trace_illisible_ne_prive_que_de_ses_donnees(root):
    (root / "courses" / "b" / "trace.jsonl.gz").write_bytes(b"coupee")
    plan, warnings = plan_semaine.build({"montage": {"moments": [_moment("b", "battle", 300.0)]}}, root)
    assert len(plan["moments"]) == 1 and "donnees" not in plan["moments"][0] and "illisible" in warnings[0]


def test_semaine_inconnue(root, capsys):
    assert plan_semaine.main(["1-1_1-1", "--racine", str(root)]) == 1
    assert "Semaine inconnue" in capsys.readouterr().err


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg absent")
def test_un_montage_rate_garde_la_video_d_avant(tmp_path, monkeypatch):
    from iretro.montage import rendu
    from iretro.montage_demo import _clip
    _clip(shutil.which("ffmpeg"), tmp_path / "a.mp4", 1.0, "320x180", False, "A")
    (tmp_path / "plan.json").write_text(json.dumps({"moments": [{"clip": "a.mp4"}]}), encoding="utf-8")
    (tmp_path / "out.mp4").write_bytes(b"avant")

    def fail(o, segments, titles, course, output, *rest):
        output.write_bytes(b"coupee")
        raise RuntimeError("disque plein")
    monkeypatch.setattr(rendu, "assembler", fail)
    with pytest.raises(RuntimeError):
        rendu.monter(tmp_path / "plan.json", tmp_path / "out.mp4", encodeur="x264")
    assert (tmp_path / "out.mp4").read_bytes() == b"avant"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.mp4", "out.mp4", "plan.json"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg absent")
def test_un_passage_trop_court_ou_petit_ne_gache_pas_la_video(tmp_path, capsys):
    from iretro.montage_demo import _clip
    for name, size in (("petit", "160x90"), ("grand", "320x180")):
        _clip(shutil.which("ffmpeg"), tmp_path / f"{name}.mp4", 1.0, size, False, "A")
    moments = [{"clip": "petit.mp4"}, {"clip": "grand.mp4"},
               {"clip": "grand.mp4", "clip_debut_session_s": 0, "debut_s": 50, "fin_s": 60}]
    (tmp_path / "plan.json").write_text(json.dumps({"moments": moments}), encoding="utf-8")
    result = montage.monter(tmp_path / "plan.json", tmp_path / "out.mp4", encodeur="x264", fondu=0,
                            qualite="partage")
    out = capsys.readouterr().out
    assert len(result["chapitres"]) == 2 and "moment 3" in out and "320x180" in out


def test_la_video_d_avant_ouverte_ailleurs(tmp_path, monkeypatch):
    from iretro.montage import rendu
    done, target = tmp_path / "finie.mp4", tmp_path / "out.mp4"
    done.write_bytes(b"nouvelle")

    def replace(src, dst):
        if Path(dst) == target:
            raise PermissionError("ouvert")
        Path(src).replace(dst)
    monkeypatch.setattr(rendu, "replace_file", replace)
    assert rendu._mettre_en_place(done, target).read_bytes() == b"nouvelle"
