"""La chaîne de iretro.seen_laps : quels tours lire dans une course, lequel des miens leur sert de référence, avec quelles séances, et ce
qui est écrit. Les films et la lecture elle-même : tests/test_seen_laps.py."""
import gzip
import json
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from jsonschema import Draft202012Validator

from iretro import batch_state, common
from iretro.formats import COURSE, DRIVEN_LAP, DRIVING, SEEN_LAPS, TELEMETRY, TRACE, tape_time
from iretro.formats.trace import LINE_HEADER, LINE_SAMPLE
from iretro.ini_iracing import lire_section
from iretro.iracing import videos
from iretro.seen_laps import __main__ as cli
from iretro.seen_laps import chain, checks, cut_short, filming, knowledge, lap_video, race, reading
from iretro.seen_laps.camera_set import ABOVE, CHASE
from iretro.seen_laps.film import FORMAT, UnreadableFilm
from iretro.telemetrie import extraction
from iretro.telemetrie.synthetique import ecrire_ibt

from . import voiture_simulee as sim

ME, FAST, OTHER_CAR, SLOW = 3, 5, 7, 8
RAY, FERRARI = 163, 173
OULTON, SPA = 180, 525
START_S, FRAME_0 = 30.0, 41000      # l'image 0 de la session : la course commence bien après le début du replay
DAY = datetime(2026, 12, 20, 20, 0, tzinfo=timezone.utc)
YAML = """WeekendInfo:
 TrackID: {track}
 TrackLength: 2.0 km
 SubSessionID: {sub}
DriverInfo:
 DriverCarIdx: 3
 Drivers:
 - CarIdx: 3
   CarID: {car}
"""


def lap(n, seconds, clean=True):
    start = START_S + (n - 1) * 110
    return {"n": n, "debut_s": start, "fin_s": start + seconds, "temps_s": seconds, "temps_officiel_s": seconds, "propre": clean}


def a_race(root, name, days=0, mine=(107.0, 105.5, 106.0), wet=None, circuit=OULTON, sub=1, frozen=(), told=True):
    """Une course : le plus rapide de tous n'a pas la même voiture, et mon tour le plus rapide n'est pas propre. `frozen` : les trous de
    son replay, le jeu s'étant figé ; `told` : course.json les connaît."""
    cars = {ME: (RAY, [lap(n + 1, s) for n, s in enumerate(mine)] + [lap(9, 101.0, clean=False)]),
            FAST: (RAY, [lap(1, 106.5), lap(2, 104.6)]), SLOW: (RAY, [lap(1, 109.0)]), OTHER_CAR: (FERRARI, [lap(1, 96.0)])}
    folder = root / "courses" / name
    folder.mkdir(parents=True)
    COURSE.write(folder, {
        "id": name, "date": (DAY + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S"), "session": {"subsession_id": sub, "num_session_course": 2},
        "circuit": {"id": circuit, "nom": "oulton international", "nom_affiche": "Oulton Park", "configuration": "International"},
        "voiture": {"id": RAY}, "pilote": {"car_idx": ME}, "conditions": {"wet_track_pct": wet}, "replay": {"fichier": f"{name}.rpy"},
        "videos": {"course_entiere": {"time_jumps": list(frozen) if told else []}},
        "voitures": [{"car_idx": c, "voiture_id": car, "tours": laps} for c, (car, laps) in cars.items()]})
    header = {"type": LINE_HEADER, "format": TRACE.name, "version": TRACE.version, "race_session_num": 2, "session": {"WeekendInfo": {
        "TrackLatitude": "53.180009 m", "TrackLongitude": "-2.612779 m", "TrackNorthOffset": "3.0267 rad"}}}
    rows = [{"type": LINE_SAMPLE, "SessionNum": 2, "SessionTime": t, "ReplayFrameNum": round(FRAME_0 + 60 * tape_time(t, frozen))}
            for t in range(0, 1200, 2)]
    rows += [{"type": LINE_SAMPLE, "SessionNum": 1, "SessionTime": t, "ReplayFrameNum": 60 * t} for t in range(0, 600, 5)]     # les qualifications
    TRACE.path(folder).write_bytes(gzip.compress("\n".join(json.dumps(x) for x in (header, *rows)).encode()))
    TELEMETRY.path(folder).write_bytes(b"")
    return folder


def an_ibt(where, name, sub=1, track=OULTON, car=RAY, seconds=600, wet=1, days=0, qualifying=0):
    """`qualifying` : il a commencé tant de secondes plus tôt, aux qualifications. L'heure de session y repart de zéro."""
    before, count = qualifying * 60, (qualifying + seconds) * 60
    times = [k / 60 for k in (*range(before), *range(count - before))]
    return ecrire_ibt(where / f"{name}.ibt", [("SessionTime", 5, "s", times), ("SessionNum", 2, "", [1] * before + [2] * (count - before)),
                                              ("TrackWetness", 2, "", [1] * (count - 1) + [wet])],
                      YAML.format(track=track, sub=sub, car=car), date=DAY + timedelta(days=days))


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """Mes replays et mes enregistrements ; les données de l'outil juste à côté."""
    (tmp_path / "ibt").mkdir()
    (tmp_path / "replay").mkdir()
    monkeypatch.setattr(extraction, "dossier_ibt_defaut", lambda: tmp_path / "ibt")
    monkeypatch.setattr(race, "replay_dir", lambda: tmp_path / "replay")
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    return tmp_path


def with_replay(pc, *names):
    for name in names:
        (pc / "replay" / f"{name}.rpy").write_bytes(b"")


# ---------------------------------------------------------------- quels tours

def test_le_plus_rapide_est_un_tour_propre_sur_ma_voiture(tmp_path):
    course = COURSE.load(a_race(tmp_path, "une"))
    car, best = race.fastest(course)
    assert (car, best["n"]) == (FAST, 2)
    assert [x["n"] for x in race.clean_laps(course, ME)] == [2, 3, 1]
    assert race.fastest(COURSE.load(a_race(tmp_path, "deux", mine=(104.0,)))) is None, "le plus rapide, c'est moi"


def test_un_tour_se_retrouve_dans_le_replay(tmp_path):
    folder = a_race(tmp_path, "une")
    course = COURSE.load(folder)
    found = race.found(folder, course, *race.fastest(course))
    assert (found.car, found.me) == (FAST, False)
    assert (found.first, found.last) == (FRAME_0 + 60 * 140, FRAME_0 + round(60 * 244.6))
    with pytest.raises(race.NothingToRead, match="trace"):
        race.found(folder, course, ME, {"n": 40, "debut_s": 5000.0, "fin_s": 5100.0})


def test_un_tour_pendant_lequel_le_jeu_s_est_fige_ne_se_lit_pas(tmp_path):
    frozen = [{"from_s": 181.0, "to_s": 183.0}]                 # pendant le meilleur tour du plus rapide
    folder = a_race(tmp_path, "une", mine=(107.0,), frozen=frozen)
    course = COURSE.load(folder)
    car, best = race.fastest(course)
    assert (car, best["n"]) == (FAST, 1), "le meilleur de ceux que le replay a en entier"
    before, after = race.found(folder, course, car, best), race.found(folder, course, ME, lap(9, 101.0))
    assert (before.first, after.first) == (FRAME_0 + 60 * 30, FRAME_0 + 60 * (910 - 2)), "après le trou, chaque image est deux secondes plus tôt"
    folder = a_race(tmp_path, "ancienne", mine=(107.0,), frozen=frozen, told=False)
    with pytest.raises(race.NothingToRead, match="figé"):
        race.found(folder, course, *race.fastest(COURSE.load(folder)))


def test_la_reference_est_mon_meilleur_tour_enregistre(pc):
    folder = a_race(pc, "une")
    course = COURSE.load(folder)
    with_replay(pc, "une")
    an_ibt(pc / "ibt", "entier")
    one = race.reference(folder, course)
    assert (one.replay, one.lap.lap["n"], one.lap.me, one.recording.name) == ("une.rpy", 2, True, "entier.ibt")
    assert race.reference(folder, course, besides=2).lap.lap["n"] == 3, "un tour ne se lit pas sur lui-même"


def test_la_reference_se_cherche_dans_la_course_pas_aux_qualifications(pc):
    folder = a_race(pc, "une")
    course = COURSE.load(folder)
    with_replay(pc, "une")
    an_ibt(pc / "ibt", "parti-tot", qualifying=600, seconds=100)         # pas un seul de mes tours de course n'y tient
    with pytest.raises(race.NothingToRead):
        race.reference(folder, course)
    an_ibt(pc / "ibt", "entier", qualifying=60)
    one = race.reference(folder, course)
    assert (one.recording.name, one.session) == ("entier.ibt", 2)


def test_sans_mon_enregistrement_la_reference_vient_de_la_course_la_plus_proche(pc):
    folder = a_race(pc, "une")
    for name, days, sub in (("loin", 9, 9), ("pres", 2, 2), ("mouillee", 1, 3), ("ailleurs", 1, 4), ("replay-perdu", 1, 5)):
        a_race(pc, name, days, sub=sub, wet=60.0 if name == "mouillee" else None, circuit=SPA if name == "ailleurs" else OULTON)
        an_ibt(pc / "ibt", name, sub, track=SPA if name == "ailleurs" else OULTON, days=days)
    with_replay(pc, "une", "loin", "pres", "mouillee", "ailleurs")
    course = COURSE.load(folder)
    assert race.reference(folder, course).replay == "pres.rpy"
    (pc / "replay" / "pres.rpy").unlink()
    assert race.reference(folder, course).replay == "loin.rpy"
    (pc / "replay" / "loin.rpy").unlink()
    with pytest.raises(race.NothingToRead, match="replay et sa télémétrie"):
        race.reference(folder, course)


def test_ce_qui_apprend_vient_d_autres_seances_au_sec(pc):
    course = COURSE.load(a_race(pc, "une"))
    an_ibt(pc / "ibt", "la-course")
    for name, more in {"veille": {"days": -1}, "semaine": {"days": 7}, "pluie": {"wet": 4}, "courte": {"seconds": 60},
                       "autre-voiture": {"car": FERRARI}, "autre-circuit": {"track": SPA}}.items():
        an_ibt(pc / "ibt", name, sub=2, **more)
    assert [p.stem for p in knowledge.other_recordings(course)] == ["veille", "semaine"]
    for name in ("veille", "semaine"):
        (pc / "ibt" / f"{name}.ibt").unlink()
    with pytest.raises(knowledge.NotEnoughKnown, match="séances au sec"):
        knowledge.other_recordings(course)


def test_un_autre_se_juge_avec_les_memes_reperes_que_moi(tmp_path):
    """Les siens et les miens doivent se comparer. Mon tour de contrôle, lui, ne prend rien à la course qu'il vérifie."""
    axle = {"full_deg": 5.0, "grip_g": 1.5, "aero_per_ms2": 0.0, "limit_seen": True, "usual": 0.4, "usual_p90": 0.6}
    run = sim.race(sim.WORKSHOP[0], sim.TRACKS["atelier-2"](), 2, 9)
    folders = {}
    for name, ratio in (("une", 13.0), ("autre", 14.0)):
        folders[name] = tmp_path / "courses" / name
        folders[name].mkdir(parents=True)
        measured = {"rear_axle_m": 1.4, "steering_ratio": ratio, "aero_per_ms2": 0.0, "aero_source": "ride height", "samples": 9000,
                    "front": axle, "rear": axle}
        DRIVING.write(folders[name], {"car": {"vehicle": {"id": RAY, "front_weight": 0.45}, "source": "race", "measured": measured}})
        TELEMETRY.write(folders[name], {"channels": run["channels"]})
    course = {"id": "une", "voiture": {"id": RAY}}
    his, mine = (knowledge.car_references(folders["une"], course, same_race=same) for same in (True, False))
    assert (his.measured["steering_ratio"], mine.measured["steering_ratio"]) == (13.0, 14.0)
    assert his.max_braking == mine.max_braking > 0.5 and his.max_lat == mine.max_lat > 0.5 and his.grip == mine.grip > 0.5 and his.front_weight == 0.45
    TELEMETRY.path(folders["une"]).unlink()
    assert knowledge.car_references(folders["une"], course, same_race=True) == mine, "sans ma télémétrie, ceux d'une autre course"
    TELEMETRY.path(folders["autre"]).unlink()
    DRIVING.path(folders["autre"]).unlink()
    with pytest.raises(knowledge.NotEnoughKnown, match="repères"):
        knowledge.car_references(folders["une"], course, same_race=True)


# ---------------------------------------------------------------- la chaîne

class AFilm(SimpleNamespace):
    """`blind` : ses changements de caméra ne s'y voient pas."""
    @property
    def span(self):
        if self.blind:
            raise UnreadableFilm("ses changements de caméra ne se voient pas")
        return range(66, 6467)


@pytest.fixture
def filmed(pc, monkeypatch):
    """Une course prête à lire. iRacing, les films et la lecture sont remplacés : le journal dit ce qui leur a été demandé."""
    folder = a_race(pc, "une")
    with_replay(pc, "une")
    an_ibt(pc / "ibt", "la-course")
    an_ibt(pc / "ibt", "veille", sub=2, days=-1)
    log = SimpleNamespace(opened=[], shot=[], watched=[], read=[], judged=[], failed=set(), unreadable=set(), missed=set(), held=set(),
                          blind={})         # film -> combien de prises

    @contextmanager
    def opened(replay, track, say):
        log.opened.append((replay, track))
        yield SimpleNamespace(ir="ir", sound=None)

    def shoot(ir, car, view, first, last, where, say):
        log.shot.append((car, view, last - first, where.name))
        if where.name in log.missed:
            raise filming.NotFilmed("iRacing n'a pas écrit de vidéo")
        where.mkdir(parents=True, exist_ok=True)
        (where / "film.mp4").write_bytes(b"")
        log.blind[where.name] = log.blind.get(where.name, 0) - 1
        return kept(where)

    def take(session, lap, where, folder, say):
        log.watched.append((lap.car, lap.lap["n"], where.name))
        if where.name in log.missed:
            raise filming.NotFilmed("iRacing n'a pas écrit de vidéo")
        if where.name in log.held:
            raise PermissionError("un antivirus tient le film")
        file = folder / race.video_name(lap.car, lap.lap["n"])
        file.write_bytes(b"x")
        return {"path": file.relative_to(pc).as_posix(), "start_s": 135.0, "end_s": 249.6}

    def kept(where):
        if not where.is_dir():
            raise UnreadableFilm(f"{where.name} : pas de film")
        return AFilm(car=int(where.name.split("-")[0]) if "-" in where.name else ME, start_time=0.0, blind=log.blind.get(where.name, 0) >= 0)

    def read(above, behind, against, track, pedals, workers):
        if above.car in log.unreadable:
            raise UnreadableFilm("3-H60 : la voiture n'était pas dans le décor")
        log.read.append((above.car, behind is not None))
        return SimpleNamespace(car=above.car), None

    monkeypatch.setattr(filming, "sim_ouvert", lambda: False)       # celui de ce PC sert peut-être
    monkeypatch.setattr(filming, "opened", opened)
    monkeypatch.setattr(filming, "shoot", shoot)
    monkeypatch.setattr(lap_video, "take", take)
    monkeypatch.setattr(chain, "keep_awake", lambda *a, **k: None)
    monkeypatch.setattr(chain, "from_ibt", lambda path, session=None: path)
    monkeypatch.setattr(chain.Film, "kept", kept)
    monkeypatch.setattr(knowledge, "car_references", lambda folder, course, same_race: "de cette course" if same_race else "d'autres courses")
    monkeypatch.setattr(knowledge, "learn", lambda recordings, centre: SimpleNamespace(
        track=SimpleNamespace(length_m=4307.0), pedals=SimpleNamespace(wrong=0.04)))
    monkeypatch.setattr(reading, "reference", lambda *a: "référence")
    monkeypatch.setattr(reading, "read", read)
    monkeypatch.setattr(reading, "lap", lambda drive, track, start, n, official_s, corners, car: log.judged.append((drive.car, car)) or a_lap(n, official_s))
    monkeypatch.setattr(checks, "check", lambda placed, drive, *a: [checks.Check("temps", 9.0 if drive.car in log.failed else 0.0, 1.0)])
    return folder, log


def a_lap(n, seconds):
    points = [0.0, 1.0]
    return {"lap": n, "time_s": seconds, "start_s": 140.0, "x_m": points, "y_m": points, "t_s": points, "speed_kmh": [100.0, 101.0],
            "throttle": [1.0, 1.0], "brake": [0.0, 0.0], "steering_deg": points, "phases": [], "gears": [], "techniques": []}


def test_la_chaine_ecrit_le_plus_rapide_et_mon_tour_de_controle(filmed):
    folder, log = filmed
    laps = chain.read_race(folder, control=True, say=lambda *_: None)
    assert log.opened == [("une.rpy", "oulton international")], "un seul lancement d'iRacing"
    assert log.shot == [(ME, "H60", 6360, "reference"), (ME, "H60", 6330, "3-H60"), (ME, "E01", 6330, "3-E01"),
                        (FAST, "H60", 6276, "5-H60"), (FAST, "E01", 6276, "5-E01")]
    assert log.watched == [(FAST, 2, "5-Chase")], "le mien est déjà dans la course entière"
    assert log.judged == [(ME, "d'autres courses"), (FAST, "de cette course")]
    doc = SEEN_LAPS.load(folder)
    assert [(x["car_idx"], x["me"], x["data"], x["lap"]) for x in doc["laps"]] == [(ME, True, "any_car", 2), (FAST, False, "any_car", 2)] and len(laps) == 2
    assert [x["video"] for x in doc["laps"]] == [None, {"path": "courses/une/seen_lap-5-2.mp4", "start_s": 135.0, "end_s": 249.6}]
    assert doc["track"] == {"id": OULTON, "name": "Oulton Park", "config": "International", "length_m": 4307.0, "origin": [53.180009, -2.612779]}
    assert not (folder / chain.FILMS).exists(), "les films ne restent pas"
    schema = json.loads(DRIVEN_LAP.schema.read_text(encoding="utf-8"))
    assert not [e.message for e in Draft202012Validator(schema).iter_errors(doc)]


def test_sans_ma_telemetrie_mon_tour_se_lit_aussi(filmed):
    """Le plus rapide n'aurait rien à quoi se comparer. Les deux se jugent avec les mêmes repères : la course n'en a pas à elle."""
    folder, log = filmed
    assert [x["me"] for x in chain.read_race(folder, say=lambda *_: None)] == [False]
    TELEMETRY.path(folder).unlink()
    assert [(x["me"], x["lap"]) for x in chain.read_race(folder, say=lambda *_: None)] == [(True, 2), (False, 2)]
    assert log.shot[-5][:3] == (ME, "H60", 6360), "jamais lu sur lui-même : la référence est un autre de mes tours"


def test_un_tour_qui_rate_un_controle_n_est_pas_ecrit(filmed):
    folder, log = filmed
    log.failed.add(FAST)
    assert chain.read_race(folder, say=lambda *_: None) == [] and not SEEN_LAPS.path(folder).exists()
    log.failed.clear()
    log.unreadable.add(ME)
    said = []
    assert [x["car_idx"] for x in chain.read_race(folder, control=True, say=said.append)] == [FAST], "un film illisible n'arrête pas les autres"
    assert any("pas dans le décor" in line for line in said)


def test_un_film_sans_heure_est_repris(filmed):
    folder, log = filmed
    log.blind = {"5-H60": 1, "5-E01": 2}
    assert len(chain.read_race(folder, say=lambda *_: None)) == 1
    assert [name for *_, name in log.shot] == ["reference", "5-H60", "5-H60", "5-E01", "5-E01"]
    assert log.read == [(FAST, False)], "celui de derrière reste illisible : le tour se lit sans ses feux stop"


def test_un_film_rate_ne_perd_pas_les_autres(filmed):
    folder, log = filmed
    log.missed = {"5-E01"}
    assert len(chain.read_race(folder, say=lambda *_: None)) == 1 and log.read == [(FAST, False)], "sans la vue de derrière, le tour se lit"
    assert [name for *_, name in log.shot].count("5-E01") == chain.TRIES
    log.missed = {"5-H60"}
    assert [x["car_idx"] for x in chain.read_race(folder, control=True, say=lambda *_: None)] == [ME]
    log.missed, log.shot[:] = {"reference"}, []
    with pytest.raises(filming.NotFilmed, match="mon tour"):
        chain.read_race(folder, say=lambda *_: None)
    assert len(log.shot) == chain.TRIES, "sans mon tour, rien d'autre ne se lirait"


def test_la_video_d_un_tour_ne_se_filme_qu_une_fois(filmed):
    """Relire un tour garde la sienne. Seule, elle se filme sans rien relire ; celle d'un tour qui n'est plus lu s'efface."""
    folder, log = filmed
    log.missed = {"5-Chase"}
    assert [x["video"] for x in chain.read_race(folder, say=lambda *_: None)] == [None], "sans elle, le tour se lit quand même"
    assert not chain.film_laps(folder, say=lambda *_: None) and log.watched == [(FAST, 2, "5-Chase")] * 2 * chain.TRIES
    log.missed, log.held = set(), {"5-Chase"}
    assert not chain.film_laps(folder, say=lambda *_: None), "un fichier occupé non plus n'arrête rien"
    log.held, log.shot[:], log.watched[:], log.opened[:] = set(), [], [], []
    (stale := folder / "seen_lap-7-1.mp4").write_bytes(b"x")
    assert cli.main([str(folder), "--video"]) == 0 and log.opened == [("une.rpy", "oulton international")]
    assert log.shot == [] and log.watched == [(FAST, 2, "5-Chase")] and not (folder / chain.FILMS).exists()
    before = SEEN_LAPS.load(folder)["laps"][0]
    assert before["video"]["path"] == "courses/une/seen_lap-5-2.mp4" and (folder / "seen_lap-5-2.mp4").exists()
    assert chain.film_laps(folder, say=lambda *_: None) and len(log.opened) == 1, "déjà filmée"
    assert chain.read_race(folder, say=lambda *_: None)[0]["video"] == before["video"] and len(log.watched) == 1 and not stale.exists()
    (folder / "seen_lap-5-2.mp4").unlink()
    assert chain.film_laps(folder, say=lambda *_: None) and len(log.watched) == 2, "effacée, elle se refait"


def test_une_lecture_ratee_ne_laisse_pas_sa_video(filmed, monkeypatch):
    """Filmée avant que le tour se lise, elle n'appartiendrait à aucun. Celle qu'on regarde pendant ce temps attend la fois suivante."""
    folder, log = filmed

    def unreadable(*_):
        raise UnreadableFilm("référence : ses changements de caméra ne se voient pas")
    with monkeypatch.context() as patch:
        patch.setattr(reading, "reference", unreadable)
        assert cli.main([str(folder)]) == 1
    assert log.watched and not list(folder.glob("seen_lap-*"))
    (old := folder / "seen_lap-7-1.mp4").write_bytes(b"x")
    removed = []

    def refused(file):
        removed.append(file.name)
        raise PermissionError("l'appli la montre")
    with monkeypatch.context() as patch:
        patch.setattr(race, "remove_file", refused)
        assert cli.main([str(folder)]) == 0 and removed == [old.name]
    assert cli.main([str(folder)]) == 0 and sorted(p.name for p in folder.glob("seen_lap-*")) == ["seen_lap-5-2.mp4"]


def test_des_tours_illisibles_ne_font_effacer_aucune_video(filmed):
    """Écrits par une version plus récente : rien ne dit quelles vidéos sont à eux, et leur replay n'est peut-être plus là."""
    folder, _ = filmed
    chain.read_race(folder, say=lambda *_: None)
    file = SEEN_LAPS.path(folder)
    file.write_text(json.dumps({**json.loads(file.read_text(encoding="utf-8")), "version": "9.0"}), encoding="utf-8")
    race.sweep(folder)
    assert (folder / "seen_lap-5-2.mp4").exists()


def test_les_films_gardes_se_relisent_sans_iracing(filmed):
    folder, log = filmed
    chain.read_race(folder, keep=True, say=lambda *_: None)
    assert (folder / chain.FILMS / "5-H60" / "film.mp4").exists()
    log.opened.clear()
    assert len(chain.read_race(folder, film=False, say=lambda *_: None)) == 1 and not log.opened
    assert not (folder / chain.FILMS).exists()


def test_rien_ne_s_ouvre_s_il_n_y_a_rien_a_lire(filmed, capsys):
    folder, log = filmed
    course = COURSE.load(folder)
    COURSE.write(folder, {**course, "conditions": {**course["conditions"], "wet_track_pct": 80.0}})
    assert cli.main([str(folder)]) == cli.NONE and "mouillée" in capsys.readouterr().out
    course["voitures"] = [v for v in course["voitures"] if v["car_idx"] == ME]
    COURSE.write(folder, course)
    assert cli.main([str(folder)]) == cli.NONE and "plus rapide" in capsys.readouterr().out
    assert not log.opened


def test_un_replay_efface_ou_remplace_ne_s_ouvre_pas(filmed, capsys):
    """iRacing ouvrirait, sans le dire, celui dont le nom ressemble le plus."""
    folder, log = filmed
    replay = race.replay_dir() / "une.rpy"
    COURSE.write(folder, {**COURSE.load(folder), "replay": {"fichier": replay.name, "taille": 12}})
    assert cli.main([str(folder)]) == cli.NONE and "un autre a pris son nom" in capsys.readouterr().out
    replay.unlink()
    assert cli.main([str(folder)]) == cli.NONE and "n'est plus là" in capsys.readouterr().out
    assert not log.opened
    replay.write_bytes(bytes(12))
    assert cli.main([str(folder)]) == 0


def test_rien_ne_se_filme_pendant_une_analyse(filmed, pc):
    folder, log = filmed
    assert cli.main([str(folder), "--garder-films"]) == 0 and batch_state.read_lock(pc / "lot") is None
    log.opened.clear()
    with batch_state.Lock(pc / "lot"):
        with pytest.raises(SystemExit, match="lot tourne"):
            cli.main([str(folder)])
        assert cli.main([str(folder), "--sans-filmer"]) == 0, "relire des films n'ouvre pas iRacing"
    assert not log.opened


def test_l_analyse_lit_le_plus_rapide_sous_son_propre_verrou(filmed, pc):
    folder, log = filmed
    with batch_state.Lock(pc / "lot"):
        assert cli.main([str(folder), "--lot"]) == 0 and log.opened and SEEN_LAPS.load(folder)["laps"][0]["video"]
        log.opened.clear()
        assert cli.main([str(folder), "--lot"]) == 0 and not log.opened, "déjà lu et filmé"


def test_un_echec_se_dit_et_ne_laisse_pas_de_film(filmed, capsys):
    folder, log = filmed
    log.missed = {"reference"}
    assert cli.main([str(folder)]) == 1 and "pas écrit de vidéo" in capsys.readouterr().out
    assert not (folder / chain.FILMS).exists()


KILLED = """
import sys, time
from pathlib import Path
from iretro import common
films, common.DATA_DIR, video = map(Path, sys.argv[1:])
from iretro.seen_laps import filming
filming.sim_ouvert = lambda: False
with filming.temporary(films):
    (films / "reference").mkdir(parents=True)
    (films / "reference" / "film.mp4").write_bytes(b"x")
    (films / "5-H60").mkdir()
    video.write_bytes(b"x")
    print("filme", flush=True)
    time.sleep(60)
"""


def test_la_lecture_suivante_efface_ce_qu_une_lecture_tuee_net_a_laisse(filmed, pc, monkeypatch):
    """Ses films, et la vidéo qu'iRacing écrivait. Rien d'autre : ni les vidéos de Quentin, ni des films gardés exprès."""
    folder, _ = filmed
    his, left, kept = pc / "videos", pc / "courses" / "tuee" / chain.FILMS, pc / "courses" / "gardee" / chain.FILMS / "film.mp4"
    his.mkdir()
    kept.parent.mkdir(parents=True)
    for file in (kept, his / "avant.mp4"):
        file.write_bytes(b"x")
    with subprocess.Popen([sys.executable, "-c", KILLED, left, pc, his / "partielle.mp4"], stdout=subprocess.PIPE) as reading_it:
        assert reading_it.stdout.readline().strip() == b"filme"
        reading_it.kill()
    (his / "apres.mp4").write_bytes(b"x")
    (unfinished := left.parent / "seen_lap-5-2.part.mp4").write_bytes(b"x")
    created = videos.created
    monkeypatch.setattr(videos, "created", lambda p: created(p) + 3600 * (p.name == "apres.mp4"))
    monkeypatch.setattr(filming, "IRACING_VIDEOS", his)
    monkeypatch.setattr(filming, "sim_ouvert", lambda: True)            # celui qu'elle avait ouvert : il écrit encore
    with pytest.raises(filming.NotFilmed, match="déjà ouvert"):
        chain.read_race(folder, say=lambda *_: None)
    assert left.exists() and (his / "partielle.mp4").exists()
    monkeypatch.setattr(filming, "sim_ouvert", lambda: False)
    chain.read_race(folder, say=lambda *_: None)
    assert not left.exists() and not unfinished.exists() and kept.exists() and sorted(p.name for p in his.iterdir()) == ["apres.mp4", "avant.mp4"]
    assert not cut_short()


def test_la_commande_reussit(filmed):
    folder, _ = filmed
    assert cli.main([str(folder), "--controle"]) == 0 and len(SEEN_LAPS.load(folder)["laps"]) == 2


# ---------------------------------------------------------------- iRacing

class LoadingGame:
    """Un replay dont le SDK répond déjà, mais qui n'obéit qu'au troisième ordre : il charge encore."""
    def __init__(self):
        self.orders, self.frame = [], 7

    def replay_set_play_speed(self, speed):
        pass

    def replay_set_play_position(self, mode, frame):
        self.orders.append(frame)
        self.frame = frame if len(self.orders) == 3 else self.frame

    def freeze_var_buffer_latest(self):
        pass

    def __getitem__(self, name):
        return self.frame


def test_un_ordre_perdu_pendant_le_chargement_se_redonne(monkeypatch):
    monkeypatch.setitem(sys.modules, "irsdk", SimpleNamespace(RpyPosMode=SimpleNamespace(begin=0)))
    monkeypatch.setattr(filming, "AGAIN_S", 0.02)
    game = LoadingGame()
    filming._go_to(game, 65319, 60)
    assert game.orders == [65319] * 3 and game.frame == 65319
    with pytest.raises(filming.NotFilmed, match="l'image 12"):
        filming._go_to(game, 12, 0.05)


def test_le_film_attend_la_premiere_camera(game, tmp_path, monkeypatch):
    """La vidéo se date sur deux changements de caméra. Dans une vraie prise, le premier ordre s'est perdu : la voiture était déjà vue par la
    caméra du tour, et le premier changement manquait."""
    monkeypatch.setattr(filming, "AGAIN_S", 0.0)
    on_air = []
    monkeypatch.setattr(filming, "_play", lambda ir, *_: on_air.append(ir["CamGroupNumber"]) or ([70, 230], 0.0))
    filming.shoot(game(lost=2), FAST, CHASE, 100, 200, tmp_path / "5-Chase", lambda *_: None)
    assert on_air == [1], "d'en haut, avant le tour"


class FilmingGame:
    """iRacing pendant un film : il obéit (sauf aux `lost` premiers changements de caméra), et dépose sa vidéo quand la capture s'arrête."""
    def __init__(self, folder, size, rate, lost=0):
        self.folder, self.size, self.rate, self.lost = folder, size, rate, lost
        self.told = {"SessionNum": 2, "DriverInfo": {"Drivers": [{"CarIdx": FAST, "CarNumber": "07"}]}, "CamCarIdx": FAST, "CamGroupNumber": 0}

    def __getitem__(self, name):
        return self.told[name]

    def __getattr__(self, name):
        return lambda *_: None

    def cam_switch_num(self, number, group, camera):
        assert number == "07"
        self.lost -= 1
        if self.lost < 0:
            self.told["CamGroupNumber"] = group

    def video_capture(self, order):
        if order == "end":
            out = cv2.VideoWriter(str(self.folder / "spa.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), self.rate, self.size)
            for _ in range(4):
                out.write(np.zeros((*self.size[::-1], 3), np.uint8))
            out.release()


@pytest.fixture
def game(tmp_path, monkeypatch):
    """De quoi filmer sans iRacing : `game(taille, images par seconde)`."""
    modes = SimpleNamespace(start_video_capture="start", end_video_capture="end")
    monkeypatch.setitem(sys.modules, "irsdk", SimpleNamespace(VideoCaptureMode=modes, CameraState=SimpleNamespace(ui_hidden=0)))
    seconds = iter(range(10 ** 6))
    monkeypatch.setattr(videos, "time", SimpleNamespace(time=lambda: next(seconds), sleep=lambda _: None))
    monkeypatch.setattr(filming, "time", SimpleNamespace(sleep=lambda _: None, monotonic=time.monotonic))
    monkeypatch.setattr(filming, "camera_groups", lambda ir: [{"name": name, "num": k} for k, name in enumerate((CHASE, ABOVE))])
    monkeypatch.setattr(filming, "CarRecorder", lambda number: SimpleNamespace(start=lambda: None, stop=lambda: None, save=lambda *_: None))
    monkeypatch.setattr(filming, "read_car_frames", lambda folder, cars: "relevé")
    monkeypatch.setattr(filming, "_go_to", lambda *_: None)
    monkeypatch.setattr(filming, "_play", lambda *_: ([70, 230], 0.0))
    monkeypatch.setattr(filming, "IRACING_VIDEOS", tmp_path / "videos")
    (tmp_path / "videos").mkdir()
    (tmp_path / "videos" / "a-moi.mp4").write_bytes(b"x")
    return lambda size=FORMAT[:2], rate=FORMAT[2], lost=0: FilmingGame(tmp_path / "videos", size, rate, lost)


def test_un_film_se_range_dans_son_dossier(game, tmp_path):
    folder = tmp_path / "5-H60"
    film = filming.shoot(game(), FAST, ABOVE, 100, 200, folder, lambda *_: None)
    assert (film.video, film.cuts, film.format) == (folder / "film.mp4", (70, 230), FORMAT)
    assert json.loads((folder / "film.json").read_text())["car"] == FAST
    assert [p.name for p in (tmp_path / "videos").iterdir()] == ["a-moi.mp4"]


def test_une_video_d_une_autre_taille_ne_sert_pas(game, tmp_path):
    """La lecture compte en pixels et en images. La prise d'avant ne passe pas pour celle-ci."""
    folder = tmp_path / "5-H60"
    filming.shoot(game(), FAST, ABOVE, 100, 200, folder, lambda *_: None)
    with pytest.raises(filming.NotFilmed, match="640x360 à 30"):
        filming.shoot(game((640, 360), 30), FAST, ABOVE, 100, 200, folder, lambda *_: None)
    assert not (folder / "film.json").exists()


def test_un_film_interrompu_ne_laisse_rien_chez_iracing(game, tmp_path, monkeypatch):
    def stopped(*_):
        raise KeyboardInterrupt
    monkeypatch.setattr(filming, "_play", stopped)
    with pytest.raises(KeyboardInterrupt):
        filming.shoot(game(), FAST, ABOVE, 100, 200, tmp_path / "5-H60", lambda *_: None)
    assert [p.name for p in (tmp_path / "videos").iterdir()] == ["a-moi.mp4"]


def test_mon_jeu_de_cameras_ne_reste_pas(tmp_path, monkeypatch):
    """Posé juste avant l'ouverture, avec la vidéo qu'il me faut, les réglages mis de côté ; retiré à la fin, même après une erreur, sans
    toucher à ceux de Quentin."""
    from iretro import ecran_capture
    docs, state = tmp_path / "iRacing", []
    monkeypatch.setattr(ecran_capture, "IRACING_DOCS", docs)
    monkeypatch.setattr(ecran_capture, "mettre_de_cote", lambda name: state.append(name) or docs / name)
    his = docs / "cameras" / "tracks" / "oulton" / "chase.cam"
    left = docs / "cameras" / "tracks" / "spa" / "iretro-mesure.cam"       # d'une lecture coupée net
    for file in (his, left):
        file.parent.mkdir(parents=True)
        file.write_bytes(b"MACT")
    (docs / "camera.ini").write_bytes(b"")
    (docs / "app.ini").write_bytes(b"[Video]\r\nvideoFramerate=1\t; 0 = 60, 1 = 30\r\n")

    class Session:
        ir = "ir"

        def __init__(self, say):
            state.append("ouvre")

        def open(self, replay, prepare):
            prepare()
            return self.ir

        def fill_screen(self):
            state.append("plein écran")

        def close(self):
            state.append("ferme")

    monkeypatch.setattr(filming, "ReplaySession", Session)
    monkeypatch.setattr(filming, "sim_ouvert", lambda: False)
    monkeypatch.setattr(filming, "_go_to", lambda *_: state.append("chargé"))
    ours = docs / "cameras" / "tracks" / "oulton" / "international" / "iretro-mesure.cam"
    with pytest.raises(RuntimeError, match="panne"):
        with filming.opened("une.rpy", "oulton international", print):
            assert ours.exists() and b"iretro-mesure.cam" in (docs / "camera.ini").read_bytes()
            assert lire_section((docs / "app.ini").read_text(), "Video") == {"videoFramerate": "0", "vidCaptureEnable": "1", "videoImgSize": "1"}
            raise RuntimeError("panne")
    assert state == ["ouvre", "camera.ini", "app.ini", "chargé", "plein écran", "ferme"]
    assert not ours.parent.exists() and not left.parent.exists() and his.exists()

    monkeypatch.setattr(filming, "sim_ouvert", lambda: True)
    with pytest.raises(filming.NotFilmed, match="déjà ouvert"):
        with filming.opened("une.rpy", "oulton international", print):
            pass
    assert len(state) == 6, "Quentin est peut-être en course : rien n'est touché"
