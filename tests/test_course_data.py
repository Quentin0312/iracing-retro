"""Tests de l'extraction des données de course (iretro/course_data/) et du
tracé du circuit (iretro/circuit.py), sur des courses simulées.

Lancer : python -m pytest tests
"""
import bisect
import gzip
import json
import os
import time
import math
import shutil

import pytest

from iretro import circuit, course_data, events, highlights, simulate, trace as tr
from iretro.course_data.__main__ import main
from iretro.course_data.metadata import metadata
from iretro.formats import COURSE, POSITIONS

WEEKEND = {
    "TrackID": 341, "TrackName": "spa 2024 up", "TrackDisplayName": "Circuit de Spa-Francorchamps",
    "TrackConfigName": "Grand Prix Pits", "TrackLength": "7.00 km", "TrackCity": "Stavelot",
    "TrackCountry": "Belgium", "SeriesID": 260, "SeasonID": 5012, "RaceWeek": 3, "SessionID": 111,
    "SubSessionID": 222, "TrackAirTemp": "21.3 C", "TrackSurfaceTemp": "33.0 C", "TrackSkies": "Partly Cloudy",
    "WeekendOptions": {"Date": "2026-07-14", "TimeOfDay": "2:00 pm", "StandingStart": 1},
}
SPLITS = {"Sectors": [{"SectorNum": 0, "SectorStartPct": 0.0}, {"SectorNum": 1, "SectorStartPct": 0.25},
                      {"SectorNum": 2, "SectorStartPct": 0.6}]}


def enrich(header, rows):
    """Infos de session complètes, comme les écrit le parcours du replay."""
    s = header["session"]
    s["WeekendInfo"] = WEEKEND
    s["SplitTimeInfo"] = SPLITS
    for d in s["DriverInfo"]["Drivers"]:
        d.update({"CarID": 132, "CarScreenName": "BMW M4 GT3", "CarClassID": 2708, "CarClassShortName": "GT3",
                  "IRating": 1500 + 100 * d["CarIdx"], "UserID": 1000 + d["CarIdx"]})
    return header, rows


def make_course(tmp_path, transform=None, score_min=None, late_results=None):
    folder = tmp_path / "courses" / "spa_course"
    folder.mkdir(parents=True)
    header, rows = enrich(*simulate.generate(simulate.demo_scenario()))
    if transform:
        header, rows = transform(header, rows)
    simulate.write(str(folder / "trace.jsonl.gz"), header, rows)
    if late_results:
        with gzip.open(folder / "trace.jsonl.gz", "at", encoding="utf-8") as f:
            f.write(json.dumps({"type": "session", "session": late_results}) + "\n")
    result = highlights.detect(tr.load(folder / "trace.jsonl.gz"))
    if score_min:
        result = highlights.filter_score(result, score_min)
    (folder / "moments.json").write_text(json.dumps(result), encoding="utf-8")
    return folder, result


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    folder, _ = make_course(tmp_path_factory.mktemp("demo"))
    return folder, course_data.extraire(folder, say=lambda *_: None)


def test_metadonnees(demo):
    _, c = demo
    assert c["format"] == "iretro.course" and c["version"] == COURSE.version
    assert c["circuit"]["nom_affiche"] == "Circuit de Spa-Francorchamps"
    assert c["circuit"]["longueur_m"] == 7000.0
    assert c["voiture"]["nom"] == "BMW M4 GT3"
    assert c["serie"] == {**c["serie"], "id": 260, "saison_id": 5012, "semaine": 3}
    assert c["cles"] == {"week_end": "5012-3", "combo": "341-132"}
    assert c["conditions"]["piste_c"] == 33.0
    assert c["plateau"]["partants"] == 10
    assert 1900 < c["plateau"]["sof_estime"] < 2000
    assert c["pilote"]["nom"] == "Moi"


def test_resultat_et_tours(demo):
    _, c = demo
    r = c["resultat"]
    assert (r["grille"], r["arrivee"], r["places_gagnees"]) == (5, 4, 1)
    me = next(v for v in c["voitures"] if v["car_idx"] == c["pilote"]["car_idx"])
    assert [lap["n"] for lap in me["tours"]] == list(range(1, 11))
    lap4 = me["tours"][3]
    assert lap4["hors_piste"] and not lap4["propre"], "tête-à-queue au tour 4"
    for lap in me["tours"][1:]:
        assert len(lap["secteurs_s"]) == 3
        assert abs(sum(lap["secteurs_s"]) - lap["temps_s"]) < 0.01
        assert 85 < lap["temps_s"] < 100
    res = me["resume"]
    assert res["tours_propres"] == 8
    assert res["tour_theorique_s"] <= res["meilleur_tour_s"] + 0.01
    assert r["ecart_meilleur_tour_s"] >= 0
    hugo = next(v for v in c["voitures"] if v["nom"] == "Hugo Blanc")
    assert any(lap["stand"] for lap in hugo["tours"])
    assert c["secteurs"]["source"] == "SplitTimeInfo"


def test_positions(demo):
    folder, c = demo
    p = POSITIONS.load(folder)
    assert p["format"] == "iretro.positions"
    n = len(p["t"])
    assert len(p["voitures"]) == 10
    for v in p["voitures"].values():
        assert len(v["distance"]) == len(v["surface"]) == len(v["stand"]) == n
    assert c["fichiers"]["positions"] == "courses/spa_course/positions.json.gz"


def test_relance_identique_et_fraicheur(demo):
    folder, c = demo
    assert course_data.is_up_to_date(folder)
    again = course_data.extraire(folder, say=lambda *_: None)
    strip = lambda x: {k: v for k, v in x.items() if k != "extraction"}  # noqa: E731
    assert strip(again) == strip(c)
    (folder / "moments.json").touch()
    import os
    t = (folder / "course.json").stat().st_mtime + 5
    os.utime(folder / "moments.json", (t, t))
    assert not course_data.is_up_to_date(folder)


def test_vignette_jamais_le_depart():
    clips = [{"id": "c1", "fichier": "courses/x/clips/c1.mp4", "video_debut_s": 10.0, "debut_s": 10.0},
             {"id": "c2", "fichier": None, "video_debut_s": None, "debut_s": 50.0}]
    moments = [{"type": "depart", "retenu": True, "clip": "c1", "score": 99, "peak_s": 12.0},
               {"type": "depassement_gagne", "retenu": True, "clip": "c1", "score": 80, "peak_s": 16.5},
               {"type": "bataille", "retenu": True, "clip": "c2", "score": 95, "peak_s": 55.0},
               {"type": "incident", "retenu": False, "clip": "c1", "score": 98, "peak_s": 14.0}]
    assert course_data.thumbnail({"clips": clips, "moments": moments}) == {"fichier": "courses/x/clips/c1.mp4", "instant_s": 6.5}
    # Seul le départ retenu : le clip filmé quand même, quelques secondes après son début
    assert course_data.thumbnail({"clips": clips, "moments": moments[:1]}) == {"fichier": "courses/x/clips/c1.mp4", "instant_s": 5.0}
    # … même quand ce clip est un morceau de la course entière, filmée dès l'attente sur la grille
    taken = [{"id": "c1", "fichier": "courses/x/course_entiere.mp4", "video_debut_s": 100.0, "debut_s": 291.0}]
    assert course_data.thumbnail({"clips": taken, "moments": moments[:1]}) == {"fichier": "courses/x/course_entiere.mp4", "instant_s": 196.0}
    full = {"fichier": "courses/x/course_entiere.mp4", "video_debut_s": 100.0, "video_fin_s": 1300.0}
    assert course_data.thumbnail({"clips": clips[1:], "moments": [], "videos": {"course_entiere": full}}) == {
        "fichier": "courses/x/course_entiere.mp4", "instant_s": 600.0}
    assert course_data.thumbnail({"clips": clips[1:], "moments": []}) is None


def test_ancienne_version_a_reextraire(tmp_path):
    """Un course.json d'une version plus ancienne du format se réécrit depuis la trace
    (le lot du soir gagne ainsi les champs ajoutés, comme le tour inachevé en 1.2)."""
    folder, _ = make_course(tmp_path)
    course_data.extraire(folder, say=lambda *_: None)
    assert course_data.is_up_to_date(folder)
    doc = json.loads((folder / "course.json").read_text(encoding="utf-8"))
    doc["version"] = "1.1"
    (folder / "course.json").write_text(json.dumps(doc), encoding="utf-8")
    assert not course_data.is_up_to_date(folder)


def test_index(demo):
    folder, _ = demo
    idx = json.loads((folder.parent / "index.json").read_text(encoding="utf-8"))
    (e,) = idx["courses"]
    assert e["id"] == "spa_course" and e["arrivee"] == 4 and e["circuit"].startswith("Circuit de Spa")
    c = json.loads((folder / "course.json").read_text(encoding="utf-8"))
    assert e["ecart_meilleur_tour_s"] == c["resultat"]["ecart_meilleur_tour_s"]


def test_date_de_l_archive_pas_du_replay_qui_a_repris_son_nom(tmp_path):
    folder, _ = make_course(tmp_path, score_min=80)
    archive, autre = tmp_path / "replays" / "spa.rpy", tmp_path / "iracing" / "spa.rpy"
    for f, jour in ((archive, 20), (autre, 22)):
        f.parent.mkdir(exist_ok=True)
        f.write_bytes(b"x")
        t = time.mktime((2026, 12, jour, 20, 0, 0, 0, 0, -1))
        os.utime(f, (t, t))
    (folder / "replay.json").write_text(json.dumps({"version": 1, "replay": "spa.rpy", "replay_archive": "replays/spa.rpy",
                                                    "origine": str(autre), "sha256": "ab", "taille": 3}))
    assert course_data.extraire(folder, say=lambda *_: None)["date"] == "2026-12-20T20:00:00"


def test_date_gardee_quand_le_replay_a_ete_efface(tmp_path):
    """Refaire une course dont l'archive n'est plus là ne la change ni de jour ni de semaine : la trace, elle,
    porte la date de sa dernière copie."""
    folder, _ = make_course(tmp_path, score_min=80)

    def dated(f, day):
        f.parent.mkdir(exist_ok=True)
        f.touch()
        t = time.mktime((2026, 12, day, 20, 0, 0, 0, 0, -1))
        os.utime(f, (t, t))

    archive, origin = tmp_path / "replays" / "spa.rpy", tmp_path / "iracing" / "spa.rpy"
    dated(archive, 20)
    dated(origin, 22)   # iRacing a donné le même nom à une autre course
    (folder / "replay.json").write_text(json.dumps({"version": 1, "replay": "spa.rpy", "replay_archive": "replays/spa.rpy",
                                                    "origine": str(origin), "sha256": "ab", "taille": 3}))
    extract = lambda: course_data.extraire(folder, say=lambda *_: None)["date"]  # noqa: E731
    assert extract() == "2026-12-20T20:00:00"
    archive.unlink()
    dated(folder / "trace.jsonl.gz", 24)
    assert extract() == "2026-12-20T20:00:00"
    # Le dossier a servi à une autre course : sa date ne vaut rien ici
    doc = json.loads((folder / "course.json").read_text(encoding="utf-8"))
    doc["session"]["subsession_id"] = 999
    (folder / "course.json").write_text(json.dumps(doc), encoding="utf-8")
    assert extract() == "2026-12-22T20:00:00"
    origin.unlink()
    (folder / "course.json").unlink()
    assert extract() == "2026-12-24T20:00:00"


def test_moments_retenus_et_clips_videos(tmp_path):
    folder, kept = make_course(tmp_path, score_min=80)
    (folder / "clips").mkdir()
    first = kept["clips"][0]["id"]
    (folder / "clips" / f"{first}.mp4").write_bytes(b"")
    (folder / "clips" / "captures.json").write_text(json.dumps({first: {"fichier": f"{first}.mp4", "debut_s": 25.3}}))
    (folder / "course_entiere.mp4").write_bytes(b"")
    (folder / "course_entiere.json").write_text(json.dumps({
        "version": 1, "fichier": "courses/spa_course/course_entiere.mp4", "debut_s": 12.5, "fin_s": 990.0,
        "camera": "Chase", "segments": [{"fichier": "courses/spa_course/course_entiere.mp4", "debut_s": 12.5,
                                         "fin_s": 990.0}]}))
    (folder / "replay.json").write_text(json.dumps({
        "version": 1, "replay": "spa.rpy", "replay_archive": "replays/spa.rpy", "sha256": "ab", "taille": 3}))
    c = course_data.extraire(folder, say=lambda *_: None)
    retenus = [m for m in c["moments"] if m["retenu"]]
    ecartes = [m for m in c["moments"] if not m["retenu"]]
    assert len(retenus) == len(kept["moments"])
    assert ecartes, "les moments sous le seuil restent dans les données"
    assert all(m["clip"] for m in retenus) and all(m["id"].startswith("x") for m in ecartes)
    clip = c["clips"][0]
    # filmée en entier : c'est elle qu'on montre, un ancien clip à part a pu être filmé en petite fenêtre
    assert clip["fichier"] == "courses/spa_course/course_entiere.mp4" and clip["video_debut_s"] == 12.5
    # Prise unique : les clips non filmés à part sont découpés dans la course entière
    assert len(c["clips"]) > 1
    for cl in c["clips"][1:]:
        assert cl["fichier"] == "courses/spa_course/course_entiere.mp4" and cl["video_debut_s"] == 12.5
    v = c["videos"]["course_entiere"]
    assert v["fichier"] == "courses/spa_course/course_entiere.mp4" and v["video_debut_s"] == 12.5
    assert c["replay"]["archive"] == "replays/spa.rpy"
    # Vignette de l'appli : au plus fort du meilleur moment hors départ, dans la vidéo qui le montre
    entry = course_data.index_entry(c)
    by_clip = {cl["id"]: cl for cl in c["clips"]}
    shown = [m for m in retenus if m["type"] not in ("depart", "arrivee")]
    if shown:
        best = max(shown, key=lambda m: m.get("score") or 0)
        cl = by_clip[best["clip"]]
        assert entry["vignette"] == {"fichier": cl["fichier"],
                                     "instant_s": round(max(1.0, best["peak_s"] - cl["video_debut_s"]), 2)}
    else:
        assert entry["vignette"] == {"fichier": clip["fichier"], "instant_s": 5.0}
    assert entry["categorie"] == c["serie"]["categorie"]


def test_clips_sans_course_entiere(tmp_path):
    """Course filmée clip par clip sans course entière : un clip non capturé n'a pas de vidéo."""
    folder, kept = make_course(tmp_path, score_min=80)
    c = course_data.extraire(folder, say=lambda *_: None)
    assert c["clips"] and all(cl["fichier"] is None and cl["video_debut_s"] is None for cl in c["clips"])


def test_resultats_officiels_en_fin_de_trace(tmp_path):
    results = {"SessionInfo": {"Sessions": [{"SessionNum": 0, "SessionType": "Race", "ResultsPositions": [
        {"CarIdx": 4, "Position": 3, "ClassPosition": 2, "Incidents": 4}]}]}}
    folder, _ = make_course(tmp_path, late_results=results)
    c = course_data.extraire(folder, say=lambda *_: None)
    assert c["resultat"]["arrivee"] == 3 and c["resultat"]["incidents"] == 4
    me = next(v for v in c["voitures"] if v["car_idx"] == 4)
    assert me["arrivee_classe_officielle"] == 3, "ClassPosition compte à partir de 0"
    assert highlights.detect(tr.load(folder / "trace.jsonl.gz"))["race"]["finish_position"] == 3
    assert c["circuit"]["id"] == 341, "les infos de l'en-tête sont gardées"


def test_main_code_retour(tmp_path):
    assert main([str(tmp_path / "absent")]) == 1


# ---------------------------------------------------------------- tracé du circuit

def ellipse(a=1500.0, b=700.0, n=20000):
    """Circuit elliptique paramétré par l'avancement réel (abscisse curviligne)."""
    pts = [(a * math.cos(2 * math.pi * i / n), b * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
    cum = [0.0]
    for p, q in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.dist(p, q))
    total = cum[-1]

    def at(pct):
        s = (pct % 1.0) * total
        i = min(bisect.bisect_right(cum, s), n) - 1
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        return (x0, y0), math.atan2(x1 - x0, y1 - y0)  # cap horaire depuis le nord

    return total, at


def with_heading(length_m, at, noise=0.0):
    def transform(header, rows):
        header["session"]["WeekendInfo"] = {**WEEKEND, "TrackLength": f"{length_m / 1000:.4f} km"}
        header["scalar_vars"] = ["SessionTime", "CamCarIdx", "YawNorth"]
        player = header["player"]["car_idx"]
        for k, r in enumerate(rows):
            pct = r["CarIdxLapDistPct"][player]
            if pct < 0:
                continue
            h = at(pct)[1] + noise * math.sin(k * 1.7)
            r["YawNorth"] = (h + math.pi) % (2 * math.pi) - math.pi
            r["CamCarIdx"] = player if k % 50 else 0  # parfois la caméra est ailleurs
        return header, rows
    return transform


def test_trace_du_circuit(tmp_path):
    length, at = ellipse()
    folder, _ = make_course(tmp_path, transform=with_heading(length, at, noise=0.01))
    c = course_data.extraire(folder, say=lambda *_: None)
    assert c["fichiers"]["circuit"] == "courses/spa_course/circuit.json"
    m = json.loads((folder / "circuit.json").read_text(encoding="utf-8"))
    assert m["tours_utilises"] >= 7
    assert abs(m["longueur_tracee_m"] - length) / length < 0.002
    assert m["fermeture_moyenne_m"] < 5
    (x0, y0), _ = at(0.0)
    errs = []
    for pct in [i / 20 for i in range(20)]:
        (x, y), _ = at(pct)
        rx, ry = circuit.position_on_map(m, pct)
        errs.append(math.dist((rx, ry), (x - x0, y - y0)))
    assert max(errs) < 5, f"écart au vrai tracé : {max(errs):.1f} m"


def test_trace_du_circuit_sans_tour_propre(tmp_path, monkeypatch):
    """Abandon après trois tours tous sortis de la piste (Red Bull Ring, 24/12) : la carte est là quand même."""
    from iretro.course_data import laps
    length, at = ellipse()
    first, _ = make_course(tmp_path, transform=with_heading(length, at))
    course_data.extraire(first, say=lambda *_: None)
    known = json.loads((first / "circuit.json").read_text(encoding="utf-8"))

    monkeypatch.setattr(laps, "is_clean_lap", lambda *a, **k: False)
    # une autre course sur ce circuit : son tracé, fait sur des tours propres
    second = first.parent / "spa_course2"
    shutil.copytree(first, second, ignore=shutil.ignore_patterns("circuit.json", "course.json"))
    c = course_data.extraire(second, say=lambda *_: None)
    assert c["fichiers"]["circuit"] == "courses/spa_course2/circuit.json"
    assert json.loads((second / "circuit.json").read_text(encoding="utf-8")) == known

    # première course sur ce circuit : un seul de mes tours, celui qui se referme le mieux
    shutil.rmtree(first)
    (second / "circuit.json").unlink()
    course_data.extraire(second, say=lambda *_: None)
    alone = json.loads((second / "circuit.json").read_text(encoding="utf-8"))
    assert alone["tours_utilises"] == 1
    assert max(math.dist(a[1:], b[1:]) for a, b in zip(alone["points"], known["points"])) < 10


def test_pas_de_trace_sans_cap(demo):
    folder, c = demo
    assert c["fichiers"]["circuit"] is None and not (folder / "circuit.json").exists()


def test_longueur_du_circuit():
    assert circuit.track_length_m({"TrackLength": "4.01 km"}) == pytest.approx(4010)
    assert circuit.track_length_m({"TrackLength": "2.5 mi"}) == pytest.approx(4023.36)
    assert circuit.track_length_m({}) is None


# ---------------------------------------------------------------- tours aberrants (8 courses d'Oulton Park)

def course_de(tmp_path, sc, transform=None):
    """course.json d'une course simulée, voiture par voiture."""
    folder = tmp_path / "courses" / "course"
    folder.mkdir(parents=True)
    header, rows = enrich(*simulate.generate(sc))
    if transform:
        header, rows = transform(header, rows)
    simulate.write(str(folder / "trace.jsonl.gz"), header, rows)
    c = course_data.extraire(folder, say=lambda *_: None)
    return c, {v["car_idx"]: v for v in c["voitures"]}


def test_retour_au_stand_ne_cree_pas_de_tour_fantome(tmp_path):
    """Voiture remorquée au stand : elle disparaît puis réapparaît dans son stand,
    juste après la ligne. iRacing compte le départ comme un tour bouclé
    (CarIdxLapCompleted = tours bouclés + 1, vu sur Oulton Park) : se recaler sur
    ce compteur au retour ajoutait un tour fantôme de 25,9 s (course 6)."""
    sc = simulate.clean_scenario()
    lap_s = sc.lap_s

    def remorquage(header, rows):
        for row in rows:
            for name in ("CarIdxLapCompleted", "CarIdxLap"):
                row[name] = [v + 1 if v >= 0 else v for v in row[name]]
            if 200 <= row["SessionTime"] < 203:  # déconnectée le temps du remorquage
                row["CarIdxLapDistPct"][3], row["CarIdxTrackSurface"][3] = -1.0, -1
                row["CarIdxLapCompleted"][3] = row["CarIdxLap"][3] = -1
            elif row["SessionTime"] >= 203:  # reste dans son stand, juste après la ligne (tour 2 en cours)
                row["CarIdxLapDistPct"][3], row["CarIdxTrackSurface"][3] = 0.017, 1
                row["CarIdxOnPitRoad"][3] = True
                row["CarIdxLapCompleted"][3], row["CarIdxLap"][3] = 2, 3
        return header, rows

    _, cars = course_de(tmp_path, sc, remorquage)
    assert [lap["n"] for lap in cars[3]["tours"]] == [1], [lap["temps_s"] for lap in cars[3]["tours"]]
    assert all(lap["temps_s"] > 0.8 * lap_s for v in cars.values() for lap in v["tours"][1:])


def test_remorquage_a_travers_la_ligne_compte_son_tour(tmp_path):
    """Oulton Park, course 8 : remorquée à 81 % d'un tour, la voiture réapparaît dans son stand
    juste après la ligne ; iRacing lui compte ce tour 70 s plus tard, à l'arrêt. Sans lui, ce tour
    et le suivant étaient fusionnés et les numéros suivants décalés de un."""
    sc = simulate.clean_scenario()
    lap_s = sc.lap_s
    t_off = sc.start_s + 1.8 * lap_s
    t_count, t_go, stall = t_off + 30, t_off + 40, 0.017

    def remorquage(header, rows):
        for row in rows:
            t = row["SessionTime"]
            if t < t_off:
                continue
            if t < t_off + 3:  # remorquage
                pct, surf, done = -1.0, -1, -1
            else:
                run = stall + max(t - t_go, 0.0) / lap_s
                pct, surf = run % 1.0, 1 if t < t_go else 3
                done = 1 if t < t_count else 2 + int(run)
            row["CarIdxLapDistPct"][3], row["CarIdxTrackSurface"][3] = pct, surf
            row["CarIdxOnPitRoad"][3] = surf == 1
            row["CarIdxLapCompleted"][3], row["CarIdxLap"][3] = done, done + 1 if done >= 0 else -1
        return header, rows

    _, cars = course_de(tmp_path, sc, remorquage)
    tours = cars[3]["tours"]
    assert [lap["n"] for lap in tours][:3] == [1, 2, 3]
    assert abs(tours[1]["fin_s"] - t_count) < 1.0 and tours[1]["stand"] and not tours[1]["propre"]
    assert abs(tours[2]["fin_s"] - (t_go + (1 - stall) * lap_s)) < 1.0
    assert tours[3]["n"] == 4 and abs(tours[3]["temps_s"] - lap_s) < 1.0


def depart_lance(sc):
    """Tour de formation avant le feu vert ; compteurs d'iRacing à -1, puis à 0 un peu avant le feu vert
    pour tout le monde, ligne passée ou non (relevé sur les courses du Red Bull Ring du 22/12)."""
    def transform(header, rows):
        n = len(sc.cars)
        waiting = [r for r in rows if r["SessionTime"] < sc.start_s]
        grid = next(r for r in rows if r["SessionTime"] >= sc.start_s)["CarIdxLapDistPct"]
        for r in waiting:
            left = (sc.start_s - r["SessionTime"]) / sc.start_s * 0.95   # part du tour de formation à faire
            started = sc.start_s - r["SessionTime"] < 1.0
            r["CarIdxLapDistPct"] = [(p - left) % 1.0 for p in grid]
            r["CarIdxLap"], r["CarIdxLapCompleted"] = [1 if started else 0] * n, [0 if started else -1] * n
        return header, rows
    return transform


def test_le_tour_de_formation_ne_compte_pas(tmp_path):
    """Départ lancé : au feu vert, certaines voitures ont déjà passé la ligne, d'autres pas encore. Le tour
    de formation comptait comme un tour : premier tour de 0,481 s, numéros décalés, arrivée 12e au lieu
    de 14e (Red Bull Ring du 22/12, course 4)."""
    sc = simulate.clean_scenario()
    for i, car in enumerate(sc.cars):
        car.gaps = [(sc.start_s, 1.5 * i - 2.0), (1000, 1.5 * i - 2.0)]   # deux voitures ont déjà passé la ligne
    _, attendu = course_de(tmp_path / "arrete", sc)
    course, cars = course_de(tmp_path / "lance", sc, depart_lance(sc))
    assert course["resultat"]["tours_course"] == sc.laps
    for c, car in cars.items():
        assert [lap["n"] for lap in car["tours"]] == list(range(1, sc.laps + 1))
        assert car["tours"][0]["premier_tour"] and not car["tours"][0]["propre"]
        assert car["tours"][0]["temps_s"] > 0.8 * sc.lap_s
        assert car["arrivee"] == attendu[c]["arrivee"] == c + 1
        assert car["resume"]["tours_propres"] == attendu[c]["resume"]["tours_propres"]


def test_depart_des_stands_derriere_tout_le_monde(tmp_path):
    """Restée au stand, après la ligne, une voiture était comptée devant tout le peloton : je partais 7e au
    lieu de 5e (Red Bull Ring, course 4)."""
    sc = simulate.clean_scenario()

    def au_stand(header, rows):
        header, rows = depart_lance(sc)(header, rows)
        for r in rows:
            if r["SessionTime"] < sc.start_s + 1.0:
                for c, pct in ((3, 0.034), (4, 0.037)):
                    r["CarIdxLapDistPct"][c], r["CarIdxOnPitRoad"][c], r["CarIdxTrackSurface"][c] = pct, True, 1
        return header, rows

    course, cars = course_de(tmp_path, sc, au_stand)
    assert {c: v["grille"] for c, v in cars.items()} == {0: 1, 1: 2, 2: 3, 5: 4, 4: 5, 3: 6}
    assert course["resultat"]["grille"] == 3
    start = next(e for e in events.document(tr.load(tmp_path / "courses" / "course" / "trace.jsonl.gz"))["events"]
                 if e["kind"] == "start")
    assert start["position_before"] == 3


def test_place_de_depart_selon_les_qualifications(tmp_path):
    """Départ lancé sur deux files : ma voisine de file passe devant moi avant le feu vert, ma place de départ
    reste celle des qualifications (Red Bull Ring, course 1 : 5e au lieu de 4e). Une voiture absente au feu
    vert ne compte pas, une voiture sans qualification part derrière les autres."""
    sc = simulate.clean_scenario()
    sc.cars[0].absent.append((0, sc.start_s + 5))

    def qualifiees(header, rows):
        header["session"]["SessionInfo"]["Sessions"].insert(0, {
            "SessionNum": 9, "SessionType": "Lone Qualify",
            "ResultsPositions": [{"CarIdx": c, "Position": i + 1} for i, c in enumerate((0, 2, 1, 4, 5))]})
        return header, rows

    _, cars = course_de(tmp_path, sc, qualifiees)
    assert {c: v["grille"] for c, v in cars.items()} == {0: None, 2: 1, 1: 2, 4: 3, 5: 4, 3: 5}


def test_voiture_absente_un_instant_pendant_le_tour_de_formation(tmp_path):
    """Elle revient dans la seconde moitié du tour, compteur à -1 : le tour de formation ne doit lui être
    retiré qu'une fois (Red Bull Ring, course 4 : deux voitures avec un tour de moins qu'iRacing)."""
    sc = simulate.clean_scenario()
    sc.cars[3].gaps = [(sc.start_s, -0.5), (1000, -0.5)]   # vient de passer la ligne au feu vert

    def clignote(header, rows):
        header, rows = depart_lance(sc)(header, rows)
        for r in rows:
            if 18 <= r["SessionTime"] < 20:   # vers 60 % du tour de formation
                r["CarIdxLapDistPct"][3], r["CarIdxTrackSurface"][3] = -1.0, -1
        return header, rows

    _, cars = course_de(tmp_path, sc, clignote)
    assert [len(c["tours"]) for c in cars.values()] == [sc.laps] * len(sc.cars)
    assert cars[3]["arrivee"] == 1


@pytest.mark.parametrize("absente_s, remorquee", [(1.0, None), (8.0, None), (2.0, 0.6), (2.0, 0.85)])
def test_absence_sur_la_ligne_d_arrivee(tmp_path, absente_s, remorquee):
    """Une voiture qui clignote sur la ligne garde son heure de damier et sa place (Red Bull Ring, course 4 :
    trois voitures classées 1re, 1re et 3e au lieu de 3e, 6e et 9e). Remorquée ou absente plus longtemps, on
    ne sait pas quand elle a passé la ligne."""
    sc = simulate.clean_scenario()
    line = sc.start_s + sc.laps * sc.lap_s + sc.cars[3].gap(1000)

    def clignote(header, rows):
        for r in rows:
            t = r["SessionTime"]
            if abs(t - line) < absente_s / 2 or (remorquee and line - 40 < t < line - absente_s / 2):
                if remorquee and t < line - absente_s / 2:
                    r["CarIdxLapDistPct"][3] = remorquee
                else:
                    r["CarIdxLapDistPct"][3], r["CarIdxTrackSurface"][3] = -1.0, -1
        return header, rows

    _, cars = course_de(tmp_path, sc, clignote)
    if absente_s < 5 and not remorquee:
        assert cars[3]["damier_s"] == pytest.approx(line, abs=0.3) and cars[3]["arrivee"] == 4
    else:
        assert cars[3]["damier_s"] is None


@pytest.mark.parametrize("damier_s", [None, 0.5])
def test_le_premier_absent_un_instant_sur_la_ligne(damier_s):
    """Le vainqueur clignote sur la ligne, avec le damier au même moment ou non (course au temps) : même
    vainqueur, même nombre de tours, même arrivée des autres que sans absence."""
    def race(blink):
        sc = simulate.clean_scenario()
        header, rows = simulate.generate(sc)
        line = sc.start_s + (sc.laps - 1 if damier_s else sc.laps) * sc.lap_s
        if damier_s:   # course au temps : le damier sort juste après le passage du premier, qui a encore un tour
            header["session"]["SessionInfo"]["Sessions"][0]["SessionLaps"] = "unlimited"
        for r in rows:
            if damier_s:
                r["SessionState"] = r["SessionState"] if r["SessionTime"] < line else 4 if \
                    r["SessionTime"] < line + damier_s else 5
            if blink and abs(r["SessionTime"] - line) < 1.0:
                r["CarIdxLapDistPct"][0], r["CarIdxTrackSurface"][0] = -1.0, -1
        return events.find_race(tr.from_rows(header, rows))
    expected, found = race(False), race(True)
    assert found.laps == expected.laps == 5
    assert found.finish_s == pytest.approx(expected.finish_s, abs=0.3)


@pytest.mark.parametrize("pct, au_stand, distance", [(0.4, False, -0.6), (0.02, True, 0.02), (0.96, True, -0.04)])
def test_tour_de_formation_voiture_attardee_ou_au_stand(pct, au_stand, distance):
    """En tête-à-queue pendant le tour de formation, une voiture est loin derrière au feu vert, pas en tête ;
    restée au stand, elle n'a pas fait ce tour : elle garde sa distance."""
    sc = simulate.clean_scenario()
    header, rows = depart_lance(sc)(*simulate.generate(sc))
    for r in rows:
        if r["SessionTime"] < sc.start_s + 1.0:
            r["CarIdxLapDistPct"][3], r["CarIdxOnPitRoad"][3] = pct, au_stand
    trace = tr.from_rows(header, rows)
    k = trace.index_at(sc.start_s)
    assert trace.dist[3][k] == pytest.approx(distance)
    assert trace.dist[2][k] == pytest.approx(-12 / sc.lap_s, abs=0.01)


@pytest.mark.parametrize("avance_s, sessionlaps", [(30, None), (88.5, "unlimited")])
def test_course_au_temps_le_dernier_tour_du_vainqueur_compte(tmp_path, avance_s, sessionlaps):
    """Course au temps (Oulton Park : 12 min) : le damier sort à la fin du temps,
    le vainqueur finit au passage de ligne suivant. Son dernier tour était
    perdu, et avec lui le meilleur tour de la course dans 4 courses sur 8.
    Si le temps s'écoule juste après son passage (1,5 s), seul SessionLaps
    dit que c'est une course au temps. Une voiture qui passe la ligne entre la
    fin du temps et l'arrivée du vainqueur doit encore faire un tour."""
    sc = simulate.clean_scenario()
    sc.cars[5].gaps = [(sc.start_s, 30.0), (300, 75.0), (1000, 75.0)]  # passe la ligne avant l'arrivée du vainqueur
    sc.end_after_s = 120.0
    checkered = sc.start_s + sc.laps * sc.lap_s

    def au_temps(header, rows):
        if sessionlaps:
            header["session"]["SessionInfo"]["Sessions"][0]["SessionLaps"] = sessionlaps
        for row in rows:
            if checkered - avance_s <= row["SessionTime"] < checkered:
                row["SessionState"] = 5
        return header, rows

    c, cars = course_de(tmp_path, sc, au_temps)
    assert [len(v["tours"]) for v in cars.values()] == [sc.laps] * len(sc.cars)
    assert c["resultat"]["tours_course"] == sc.laps
    assert abs(cars[0]["damier_s"] - checkered) < 1.0
    assert cars[5]["damier_s"] > checkered


def test_tour_inacheve_note_a_part(tmp_path):
    """Oulton Park, 19/12 17h40 : je sors de piste au tour 7, je m'arrête dans l'herbe
    à 62 % du tour puis je disparais sans repasser la ligne. iRacing compte 6 tours
    (LapsComplete) : `tours` en garde 6, et le tour 7 est noté inachevé à part, avec sa
    sortie de piste. Une voiture qui prend le damier n'a pas de tour inachevé."""
    sc = simulate.clean_scenario()
    lap_s = sc.lap_s
    t_off = sc.start_s + (sc.laps - 1) * lap_s + 0.55 * lap_s  # vers 55 % du dernier tour

    stop = []

    def arret(header, rows):
        for row in rows:
            t = row["SessionTime"]
            if t_off <= t < t_off + 10:  # hors piste, s'arrête
                if not stop:
                    stop.append(row["CarIdxLapDistPct"][3])
                row["CarIdxLapDistPct"][3], row["CarIdxTrackSurface"][3] = stop[0], 0
                row["CarIdxLapCompleted"][3], row["CarIdxLap"][3] = sc.laps - 1, sc.laps
            elif t >= t_off + 10:  # quitte la course
                row["CarIdxLapDistPct"][3], row["CarIdxTrackSurface"][3] = -1.0, -1
                row["CarIdxLapCompleted"][3] = row["CarIdxLap"][3] = -1
        return header, rows

    c, cars = course_de(tmp_path, sc, arret)
    assert len(cars[3]["tours"]) == sc.laps - 1 and cars[3]["resume"]["tours"] == sc.laps - 1
    lap = cars[3]["unfinished_lap"]
    assert lap["n"] == sc.laps and lap["off_track"] and not lap["pit"]
    assert lap["start_s"] == cars[3]["tours"][-1]["fin_s"]
    assert 0.1 < stop[0] < 0.9 and abs(lap["distance"] - stop[0]) < 0.002
    assert t_off + 9 < lap["end_s"] < t_off + 10.5
    assert all(v["unfinished_lap"] is None for i, v in cars.items() if i != 3)


def test_tour_inacheve_s_arrete_quand_la_voiture_disparait(tmp_path):
    """Arrêtée au dernier tour puis remorquée dans son stand plus loin sur le tour :
    le tour inachevé s'arrête là où elle a disparu, pas à la place du stand."""
    sc = simulate.clean_scenario()
    lap_s = sc.lap_s
    t_off = sc.start_s + (sc.laps - 1) * lap_s + 0.3 * lap_s
    stop = []

    def remorquee(header, rows):
        for row in rows:
            t = row["SessionTime"]
            if t_off <= t < t_off + 5:
                if not stop:
                    stop.append(row["CarIdxLapDistPct"][3])
                row["CarIdxLapDistPct"][3], row["CarIdxTrackSurface"][3] = stop[0], 0
                row["CarIdxLapCompleted"][3], row["CarIdxLap"][3] = sc.laps - 1, sc.laps
            elif t_off + 5 <= t < t_off + 8:  # remorquage
                row["CarIdxLapDistPct"][3], row["CarIdxTrackSurface"][3] = -1.0, -1
                row["CarIdxLapCompleted"][3] = row["CarIdxLap"][3] = -1
            elif t >= t_off + 8:  # dans son stand, juste avant la ligne
                row["CarIdxLapDistPct"][3], row["CarIdxTrackSurface"][3] = 0.95, 1
                row["CarIdxOnPitRoad"][3] = True
                row["CarIdxLapCompleted"][3], row["CarIdxLap"][3] = sc.laps - 1, sc.laps
        return header, rows

    _, cars = course_de(tmp_path, sc, remorquee)
    lap = cars[3]["unfinished_lap"]
    assert abs(lap["distance"] - stop[0]) < 0.002 and lap["end_s"] < t_off + 5.5


def test_tour_inacheve_absent_d_un_fichier_1_1():
    """Un course.json 1.1 relu reçoit unfinished_lap = null pour chaque voiture."""
    doc = COURSE.check({"format": "iretro.course", "version": "1.1", "iracing": {},
                        "voitures": [{"car_idx": 0, "tours": [], "resume": {}}]})
    assert doc["voitures"][0]["unfinished_lap"] is None


def test_tour_non_chronometre_par_iracing_pas_propre(tmp_path):
    """Un tour dont iRacing n'a pas donné le chrono (CarIdxLastLapTime inchangé au
    passage de la ligne) n'entre pas dans le meilleur tour, sauf pour une voiture
    dont iRacing ne donne aucun chrono."""
    sc = simulate.clean_scenario()

    def chronos(header, rows):
        for row in rows:
            lapc = row["CarIdxLapCompleted"]
            row["CarIdxLastLapTime"] = [90.0 + 0.01 * (n - 1 if (i == 1 and n == 3) else n) if n > 0 and i != 2
                                        else -1.0 for i, n in enumerate(lapc)]
        return header, rows

    _, cars = course_de(tmp_path, sc, chronos)
    tours = cars[1]["tours"]
    assert tours[2]["temps_officiel_s"] is None and not tours[2]["propre"]
    assert all(lap["propre"] for lap in tours[1:] if lap["n"] != 3)
    assert cars[1]["resume"]["meilleur_tour_n"] != 3
    # voiture sans aucun chrono d'iRacing : ses tours gardent le temps mesuré
    assert cars[2]["resume"]["tours_propres"] == sc.laps - 1


def test_detection_actuelle_fait_foi_pour_les_moments_retenus():
    """Batailles retenues à la capture avec l'ancienne règle (tout le peloton) :
    seules celles que la détection actuelle trouve encore restent, avec leur clip."""
    def bataille(mid, car, a, b):
        return {"id": mid, "type": "bataille", "start_s": a, "end_s": b, "score": 70,
                "opponent": {"car_idx": car}}
    retained = {"moments": [bataille("m01", 3, 100, 140), bataille("m02", 5, 100, 130),
                            bataille("m03", 7, 101, 135), {"id": "m04", "type": "depassement_gagne",
                                                          "start_s": 200.4, "end_s": 203, "score": 80}],
                "clips": [{"id": "c01", "moments": ["m01", "m02", "m03"]}, {"id": "c02", "moments": ["m04"]}]}
    full = {"moments": [bataille("m01", 3, 104, 138), bataille("m02", 9, 300, 320),
                        {"id": "m03", "type": "depassement_gagne", "start_s": 200.0, "end_s": 202.5, "score": 80}]}
    moments, clips = course_data.merge_moments(retained, full)
    assert [(m["id"], m["retenu"], m["clip"]) for m in moments] == [
        ("m01", True, "c01"), ("m04", True, "c02"), ("x02", False, None)]
    assert moments[0]["start_s"] == 104, "les bornes viennent de la détection actuelle"
    assert [c["moments"] for c in clips] == [["m01"], ["m04"]], "les clips restent, sans les moments disparus"


def test_deux_batailles_filmees_que_la_detection_reunit():
    """Le clip de chaque morceau cite la bataille réunie : aucun ne perd son bandeau."""
    def bataille(mid, a, b):
        return {"id": mid, "type": "bataille", "start_s": a, "end_s": b, "score": 70, "opponent": {"car_idx": 3}}
    retained = {"moments": [bataille("m03", 0, 26), bataille("m04", 27, 60)],
                "clips": [{"id": "c01", "moments": ["m03"]}, {"id": "c02", "moments": ["m04"]}]}
    moments, clips = course_data.merge_moments(retained, {"moments": [bataille("m03", 0, 60)]})
    assert [(m["id"], m["clip"]) for m in moments] == [("m03", "c01")]
    assert [c["moments"] for c in clips] == [["m03"], ["m03"]]


def test_perte_de_controle_requalifiee_reste_dans_la_video():
    """Tête-à-queue capturé comme « incident, contact avec Simon Fowler », que la détection
    actuelle requalifie en erreur sans adversaire : c'est le même moment, toujours dans son clip."""
    retained = {"moments": [{"id": "m05", "type": "incident", "start_s": 175.7, "end_s": 195.5, "score": 90,
                             "opponent": {"car_idx": 4}, "tags": ["contact_probable"]}],
                "clips": [{"id": "c03", "moments": ["m05"]}]}
    full = {"moments": [{"id": "m05", "type": "erreur", "start_s": 174.6, "end_s": 195.5, "score": 90,
                         "opponent": None, "tags": ["perte_de_controle"]}]}
    moments, _ = course_data.merge_moments(retained, full)
    assert [(m["id"], m["type"], m["retenu"], m["clip"]) for m in moments] == [("m05", "erreur", True, "c03")]


def test_contact_attribue_a_une_autre_voiture_reste_dans_la_video():
    retained = {"moments": [{"id": "m07", "type": "incident", "start_s": 404.0, "end_s": 420.0, "score": 83,
                             "opponent": {"car_idx": 1}}], "clips": [{"id": "c04", "moments": ["m07"]}]}
    full = {"moments": [{"id": "m07", "type": "incident", "start_s": 402.4, "end_s": 420.0, "score": 83,
                         "opponent": {"car_idx": 6}}]}
    moments, _ = course_data.merge_moments(retained, full)
    assert [(m["id"], m["retenu"], m["opponent"]["car_idx"]) for m in moments] == [("m07", True, 6)]


def test_autre_faute_proche_ne_prend_pas_le_clip():
    """Une petite erreur jamais capturée, voisine d'un incident capturé que la détection ne
    trouve plus, ne prend pas son clip : même faute = débuts à moins de 5 s."""
    retained = {"moments": [{"id": "m04", "type": "incident", "start_s": 108.0, "end_s": 125.0, "score": 80}],
                "clips": [{"id": "c04", "moments": ["m04"]}]}
    full = {"moments": [{"id": "m09", "type": "erreur", "start_s": 100.0, "end_s": 110.0, "score": 45}]}
    moments, _ = course_data.merge_moments(retained, full)
    assert [(m["retenu"], m["clip"]) for m in moments] == [(False, None)]


def test_incident_evite_devenu_contact_reste_dans_la_video():
    """Filmé comme incident évité (replay seul), requalifié en incident par le verdict d'iRacing
    (contact avec la même voiture) : le même moment, toujours dans son clip."""
    scene = {"id": "m06", "event_id": "e09", "start_s": 377.0, "end_s": 389.0, "score": 70, "opponent": {"car_idx": 5}}
    retained = {"moments": [{**scene, "type": "incident_evite"}], "clips": [{"id": "c04", "moments": ["m06"]}]}
    moments, _ = course_data.merge_moments(retained, {"moments": [{**scene, "type": "incident"}]})
    assert [(m["id"], m["type"], m["retenu"], m["clip"]) for m in moments] == [("m06", "incident", True, "c04")]


def test_un_evenement_de_plus_ne_decale_pas_les_moments_filmes():
    """Une règle changée depuis la capture trouve une bataille de plus au tour 4 : tous les id suivants se décalent. Mon
    accident et les trois pilotes qui m'y doublent gardent chacun leur nom et leur clip (Oulton Park, course 8 : l'accident
    prenait le nom du premier dépassement, et le dernier n'était plus dans la vidéo)."""
    def moment(n, typ, start, end, car=None):
        return {"id": f"m{n:02}", "event_id": f"e{n:02}", "type": typ, "start_s": start, "end_s": end, "score": 60,
                "opponent": None if car is None else {"car_idx": car}}
    def crash(n):
        return [moment(n, "incident", 484.7, 504.5), moment(n + 1, "depassement_perdu", 484.9, 496.9, 1),
                moment(n + 2, "depassement_perdu", 485.4, 497.4, 11), moment(n + 3, "depassement_perdu", 490.7, 502.7, 7)]
    retained = {"moments": [moment(8, "depassement_gagne", 330.0, 342.0, 1), *crash(9)],
                "clips": [{"id": "c04", "moments": ["m08"]}, {"id": "c05", "moments": ["m09", "m10", "m11", "m12"]}]}
    full = {"moments": [moment(8, "depassement_gagne", 330.0, 342.0, 1), moment(9, "bataille", 394.0, 410.0, 1), *crash(10)]}
    moments, clips = course_data.merge_moments(retained, full)
    assert [(m["id"], m["event_id"], m["type"], m["clip"]) for m in moments] == [
        ("m08", "e08", "depassement_gagne", "c04"), ("x09", "e09", "bataille", None), ("m09", "e10", "incident", "c05"),
        ("m10", "e11", "depassement_perdu", "c05"), ("m11", "e12", "depassement_perdu", "c05"),
        ("m12", "e13", "depassement_perdu", "c05")]
    assert [m["retenu"] for m in moments] == [True, False, True, True, True, True]
    assert clips == retained["clips"]


def test_tour_propre_une_seule_definition():
    """Tour propre (vocabulaire) : compté par iRacing, hors premier tour, stand, tour non chronométré
    ou secteur manquant. Rien d'autre ne le retire (pression, attaque, trafic : air libre à part)."""
    from iretro.course_data import is_clean_lap
    assert is_clean_lap(True, 3, pit=False, untimed=False, sectors=[30.1, 31.2, 29.8])
    assert not is_clean_lap(False, 3, pit=False, untimed=False, sectors=[30.1, 31.2, 29.8])   # sortie ou incident
    assert not is_clean_lap(None, 3, pit=False, untimed=False, sectors=[30.1])
    assert not is_clean_lap(True, 1, pit=False, untimed=False, sectors=[30.1])                # départ
    assert not is_clean_lap(True, 3, pit=True, untimed=False, sectors=[30.1])                 # stand
    assert not is_clean_lap(True, 3, pit=False, untimed=True, sectors=[30.1])                 # non chronométré
    assert not is_clean_lap(True, 3, pit=False, untimed=False, sectors=[30.1, None])          # secteur manquant


def test_partants_de_toutes_les_classes():
    """À deux classes, une place compte toutes les voitures : 7e sur 5 partants, sinon. La force du plateau reste celle
    de ma classe."""
    drivers = [{"CarIdx": 0, "CarIsPaceCar": 1}, {"CarIdx": 1, "CarClassID": 1, "IRating": 1500},
               {"CarIdx": 2, "CarClassID": 1, "IRating": 1500}, {"CarIdx": 3, "CarClassID": 2, "IRating": 5000},
               {"CarIdx": 4, "CarClassID": 2, "IRating": 5000}, {"CarIdx": 5, "CarClassID": 2, "IsSpectator": 1}]
    field = metadata({"DriverInfo": {"Drivers": drivers}}, 1, [])["plateau"]
    assert (field["partants"], field["sof_estime"]) == (4, 1500)


def test_ciel_pendant_la_course():
    """Le ciel qu'il a fait le plus longtemps, lu dans le replay ; inconnu quand il ne le donne pas."""
    def sky(*values):
        return metadata({}, 0, [{"Skies": v} for v in values])["conditions"]["sky"]
    assert sky(2, 2, 3) == "mostly_cloudy" and sky(0) == "clear"
    assert sky() is None and sky(None, 9) is None
    assert COURSE.check({"format": "iretro.course", "version": "1.7", "conditions": {}})["conditions"]["sky"] is None


def test_vent_pluie_et_piste_mesures_pendant_la_course():
    """Lus dans le replay : la session, chargée au sec, annonce encore 0 % sous l'averse."""
    announced = {"WeekendInfo": {"TrackPrecipitation": "0 %", "TrackWindVel": "1.00 m/s", "TrackWindDir": "3.14 rad"}}
    rows = [{"WindVel": 4.0, "WindDir": math.radians(angle), "Precipitation": 0.4, "TrackWetness": wet}
            for angle, wet in ((340, 0), (30, 5), (340, 3), (30, 2))]        # 0 : pas encore connue ; 2 : presque sèche
    seen = metadata(announced, 0, rows)["conditions"]
    assert seen["pluie_pct"] == 0 and seen["measured_rain_pct"] == 40 and seen["wet_track_pct"] == 66.7
    assert seen["measured_wind_ms"] == 4 and seen["measured_wind_from_deg"] == 5     # entre 340° et 30° : au nord, pas au sud
    old = COURSE.check({"format": "iretro.course", "version": "1.9", "conditions": {}})["conditions"]
    for unknown in (metadata(announced, 0, [{"WindVel": None}])["conditions"], old):
        assert not any(unknown[k] is not None for k in ("measured_wind_ms", "measured_wind_from_deg", "measured_rain_pct", "wet_track_pct"))


@pytest.mark.parametrize("retires", [False, True])
def test_averse_hors_de_ma_course(tmp_path, demo, retires):
    """Seule compte la météo de ma course : ni ce qui la précède, ni ce qui suit mon arrivée ou mon abandon."""
    _, before = demo
    me, laps = before["pilote"]["car_idx"], next(v for v in before["voitures"] if v["car_idx"] == before["pilote"]["car_idx"])["tours"]
    start, end = before["chrono"]["depart_s"], laps[4 if retires else -1]["fin_s"]

    def shower(header, rows):
        for r in rows:
            r["TrackWetness"] = 1 if start <= r["SessionTime"] <= end else 6
            if retires and r["SessionTime"] > end:
                r["CarIdxLapDistPct"][me], r["CarIdxTrackSurface"][me] = -1, tr.NOT_IN_WORLD
        return header, rows

    folder, _ = make_course(tmp_path, transform=shower)
    assert course_data.extraire(folder, say=lambda *_: None)["conditions"]["wet_track_pct"] == 0
