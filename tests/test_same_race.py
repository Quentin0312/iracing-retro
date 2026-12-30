"""Une même course dans deux fichiers de replay (iretro/same_race.py) : filmée une fois, sans rien perdre."""
import json
import os
import shutil

import pytest

from iretro import course_data, highlights, same_race, simulate, trace as tr
from iretro.course_entiere import fin_de_course
from iretro.formats import COURSE, FULL_RACE

from .test_course_data import enrich

FINISH_S = 946      # je passe sous le damier (simulate.demo_scenario) ; le replay entier va jusqu'à 1006 s


def read(root, name, begins_s=0, ends_s=2000, parked_s=None):
    """Le replay `name`, parcouru de `begins_s` à `ends_s` : son dossier et son relevé. `parked_s` : ma voiture
    s'arrête là en piste et n'en bouge plus."""
    header, rows = enrich(*simulate.generate(simulate.demo_scenario()))
    me = tr.from_rows(header, rows).player
    stop = next((r for r in rows if parked_s is not None and r["SessionTime"] >= parked_s), None)
    for r in rows if stop else []:
        if r["SessionTime"] >= parked_s:
            for key in ("CarIdxLapDistPct", "CarIdxLap", "CarIdxLapCompleted"):
                r[key][me] = stop[key][me]
    folder = root / "courses" / name
    folder.mkdir(parents=True)
    simulate.write(str(folder / "trace.jsonl.gz"), header, [r for r in rows if begins_s <= r["SessionTime"] <= ends_s])
    return folder, tr.load(folder / "trace.jsonl.gz")


def film(folder, begin_s, end_s):
    """Ce replay filmé de `begin_s` à `end_s`, puis analysé."""
    (folder / "course_entiere.mp4").write_bytes(b"x")
    FULL_RACE.write(folder, {"segments": [{"fichier": "course_entiere.mp4", "debut_s": begin_s, "fin_s": end_s}]})
    course_data.extraire(folder, say=lambda *_: None)


def check(folder, trace):
    """Le contrôle fait avant de filmer (`retro.main`) ; rend ce qu'il dit au journal."""
    said = []
    race = highlights.detect(trace)["race"]
    same_race.check(folder, trace, fin_de_course(race, trace.retired_s(trace.player)), say=said.append)
    return said


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    """La course enregistrée en sortant de la voiture, 10 s après mon arrivée, et filmée."""
    root = tmp_path_factory.mktemp("enregistree")
    folder, _ = read(root, "premier", ends_s=FINISH_S + 10)
    film(folder, 1.5, FINISH_S + 9)
    return root


@pytest.fixture
def root(saved, tmp_path):
    shutil.copytree(saved / "courses", tmp_path / "courses")
    return tmp_path


@pytest.mark.parametrize("span, longer", [
    ((0, 2000), True),       # enregistrée une deuxième fois en quittant la session
    ((60, 2000), False),     # sans le début, que la mémoire du replay n'a pas gardé
    ((0, FINISH_S + 5), False)])
def test_course_enregistree_deux_fois(root, span, longer):
    first = root / "courses" / "premier"
    before = (first / "trace.jsonl.gz").read_bytes()
    second, trace = read(root, "second", *span)
    after = (second / "trace.jsonl.gz").read_bytes()
    os.utime(second / "trace.jsonl.gz", (1000, 1000))      # lu un soir où son filmage a raté, avant l'analyse du premier
    with pytest.raises(same_race.AlreadyFilmed, match="premier"):
        check(second, trace)
    # un seul relevé reste, le plus long des deux ; les données de la course filmée sont alors à refaire
    assert not (second / "trace.jsonl.gz").exists()
    assert (first / "trace.jsonl.gz").read_bytes() == (after if longer else before) and after != before
    assert course_data.is_up_to_date(first) is not longer


def test_abandon_enregistre_deux_fois(tmp_path):
    """Arrêtée hors piste à 500 s, ma voiture y reste jusqu'au bout : la fin de la course des autres n'est pas à filmer."""
    first, _ = read(tmp_path, "premier", ends_s=560, parked_s=500)
    film(first, 1.5, 559)
    second, trace = read(tmp_path, "second", parked_s=500)
    with pytest.raises(same_race.AlreadyFilmed):
        check(second, trace)


def test_ma_course_finie_le_reste_n_est_pas_a_filmer(tmp_path):
    """La chaîne dit où elle finit ; ma voiture roule encore après, pour rentrer."""
    first, _ = read(tmp_path, "premier", ends_s=510)
    film(first, 1.5, 509)
    second, trace = read(tmp_path, "second")
    with pytest.raises(same_race.AlreadyFilmed):
        same_race.check(second, trace, 500)


@pytest.mark.parametrize("order", [("avant", "apres"), ("apres", "avant")])
def test_course_rejointe_apres_une_coupure(tmp_path, order):
    """Déconnecté à 400 s, revenu à 520 s : chaque replay est seul à montrer sa partie."""
    spans = {"avant": (0, 400), "apres": (520, 2000)}
    first, second = order
    folder, trace = read(tmp_path, first, *spans[first])
    film(folder, trace.t[0] + 1.5, trace.t[-1] - 0.9)
    folder, trace = read(tmp_path, second, *spans[second])
    said = check(folder, trace)
    assert len(said) == 1 and first in said[0]
    assert all((tmp_path / "courses" / name / "trace.jsonl.gz").exists() for name in spans)


@pytest.mark.parametrize("change", [
    {"session": {"subsession_id": 223}},                 # une autre session
    {"session": {"num_session_course": 1}},              # une autre course de la même session
    {"pilote": {"car_idx": 3}}])
def test_une_autre_course(root, change):
    path = root / "courses" / "premier" / COURSE.filename
    course = json.loads(path.read_text(encoding="utf-8"))
    for key, values in change.items():
        course[key].update(values)
    path.write_text(json.dumps(course), encoding="utf-8")
    second, trace = read(root, "second")
    assert check(second, trace) == [] and (second / "trace.jsonl.gz").exists()


@pytest.mark.parametrize("number", [0, None])
def test_hors_ligne_rien_ne_dit_que_c_est_la_meme(root, number):
    path = root / "courses" / "premier" / COURSE.filename
    course = json.loads(path.read_text(encoding="utf-8"))
    course["session"]["subsession_id"] = number
    path.write_text(json.dumps(course), encoding="utf-8")
    second, trace = read(root, "second")
    trace.subsession_id = number
    assert check(second, trace) == []


@pytest.mark.parametrize("segment, manifest", [
    ({"fichier": "effacee.mp4"}, {}),                    # vidéo absente
    ({}, {"complete": False}),                           # capture coupée, ou essai court
    ({"debut_s": None}, {}), ({"fin_s": None}, {}),      # vidéo non datée
    ({"fin_s": 700.0}, {})])                             # vidéo qui s'arrête avant mon arrivée
def test_l_autre_video_ne_montre_pas_tout(root, segment, manifest):
    first = root / "courses" / "premier"
    whole = FULL_RACE.read(first)["segments"][0]
    FULL_RACE.write(first, {"segments": [{**whole, **segment}], **manifest})
    second, trace = read(root, "second")
    assert len(check(second, trace)) == 1 and (second / "trace.jsonl.gz").exists()


def test_course_deja_analysee_garde_sa_page(root):
    second, trace = read(root, "second")
    course_data.extraire(second, say=lambda *_: None)
    assert check(second, trace) == [] and (second / "trace.jsonl.gz").exists()
