"""Un replay qui n'a pas gardé toute la course : ce qu'il ne montre pas reste inconnu, le reste est juste.

iRacing ne garde que la fin d'une course longue (mémoire du replay), et `scan_replay` accepte ces replays.
Le premier relevé y passait pour le départ : faux événement « départ », grille lue en pleine course, premier
tour d'une demi-minute, voitures d'un même tour séparées d'un tour au classement.
"""
import copy

import pytest

from iretro import course_data, events, race_view, simulate, trace as tr, weather
from iretro.formats import time_jumps, video_sources, videos_covering

from .test_course_data import depart_lance, enrich

LAPS = 6


def scenario():
    """Je pars troisième et je passe devant la voiture 1 au quatrième tour ; la 3 est à un tour à la fin."""
    gaps = ([(0, 0)], [(0, 6), (380, 6), (400, 9)], [(0, 7)], [(0, 20), (30, 20), (570, 115)], [(0, 32)])
    return simulate.Scenario(cars=[simulate.Car(f"Pilote {i}", str(i), g) for i, g in enumerate(gaps)], player=2,
                             laps=LAPS)


def extract(folder, header, rows):
    """course.json, la vue de la course et ses événements."""
    folder = folder / "courses" / "course"
    folder.mkdir(parents=True)
    path = folder / "trace.jsonl.gz"
    simulate.write(str(path), header, rows)
    course = course_data.extraire(folder, say=lambda *_: None)
    return course, race_view.build(folder, folder.parents[1]), events.document(tr.load(path))


def laps_of(course):
    """Mes tours et ceux des autres : {voiture: {numéro du tour: le tour}}."""
    return {car["car_idx"]: {lap["n"]: lap for lap in car["tours"]} for car in course["voitures"]}


@pytest.fixture(scope="module")
def whole(tmp_path_factory):
    """La même course, replay entier."""
    return extract(tmp_path_factory.mktemp("entiere"), *enrich(*simulate.generate(scenario())))


@pytest.mark.parametrize("begins_s, first", [
    (75.0, 2),     # au milieu du premier tour : les voitures de sa seconde moitié passaient pour garées sur la grille
    (230.0, 4)])   # dans le troisième tour
def test_replay_qui_commence_apres_le_depart(tmp_path, whole, begins_s, first):
    header, rows = enrich(*simulate.generate(scenario()))
    course, view, found = extract(tmp_path, header, [r for r in rows if r["SessionTime"] >= begins_s])
    result = course["resultat"]
    assert (result["grille"], result["places_gagnees"], view["grid"]) == (None, None, None)
    assert {car["grille"] for car in course["voitures"]} == {None}
    assert not [e for e in found["events"] if e["kind"] == "start"]
    # tours, classement et arrivée : ceux de la course entière, à partir du premier tour vu du début à la fin
    laps, expected = laps_of(course), laps_of(whole[0])
    assert min(laps[2]) == min(lap["n"] for lap in found["laps"]) == first
    for car, mine in laps.items():
        assert mine.keys() == {n for n in expected[car] if n >= min(mine)}
        for n, lap in mine.items():
            assert (lap["temps_s"], lap["position"]) == (expected[car][n]["temps_s"], expected[car][n]["position"])
    assert [car["arrivee"] for car in course["voitures"]] == [car["arrivee"] for car in whole[0]["voitures"]]
    assert (result["tours"], result["tours_course"]) == (LAPS, LAPS)
    counted = [(e["kind"], e["peak_s"]) for e in found["events"] if e["counted"]]
    assert counted == [(e["kind"], e["peak_s"]) for e in whole[2]["events"] if e["counted"]] != []


def test_course_rejointe_apres_une_coupure_racontee_en_entier(tmp_path, whole):
    """Deux replays, chacun sa partie : la course entière retrouve sa grille, ses tours et ses résultats. Ici ils se
    chevauchent, pour que rien ne manque."""
    header, rows = enrich(*simulate.generate(scenario()))
    first, _, _ = extract(tmp_path / "avant", header, [r for r in rows if r["SessionTime"] <= 400])
    last, _, _ = extract(tmp_path / "apres", header, [r for r in rows if r["SessionTime"] >= 230])
    first["conditions"]["wet_track_pct"] = 40.0                       # il ne pleut plus quand je reviens
    joined = course_data.join_parts([first, last])
    assert weather.is_wet(joined) and not weather.is_wet(last)
    assert first["resultat"]["tours"] < LAPS and last["resultat"]["grille"] is None
    assert joined["resultat"] == whole[0]["resultat"]
    assert {n: laps.keys() for n, laps in laps_of(joined).items()} == {n: laps.keys() for n, laps in laps_of(whole[0]).items()}
    assert [car["resume"] for car in joined["voitures"]] == [car["resume"] for car in whole[0]["voitures"]]


def test_deux_videos_chacune_ses_trous(whole):
    """Le jeu s'est figé avant et après la coupure : chaque instant reste sur son image, dans l'une et l'autre vidéo."""
    def part(name, begins_s, ends_s, *holes):
        film = {"fichier": name, "video_debut_s": begins_s, "video_fin_s": ends_s}
        return {**whole[0], "clips": [], "videos": {"course_entiere": {
            **film, "camera": "Chase", "segments": [film], "time_jumps": [{"from_s": a, "to_s": b} for a, b in holes]}}}

    joined = course_data.join_parts([part("a.mp4", 0.0, 300.0, (100.0, 102.0), (310.0, 311.0)), part("b.mp4", 330.0, 600.0, (400.0, 403.0))])
    assert [j["from_s"] for j in time_jumps(joined)] == [100.0, 400.0]            # le deuxième n'est dans aucune vidéo
    seen = [videos_covering(video_sources(joined), t, t + 10)[0] for t in (50.0, 120.0, 350.0, 420.0)]
    assert [(v["fichier"], v["debut_video_s"]) for v in seen] == [("a.mp4", 50.0), ("a.mp4", 118.0), ("b.mp4", 20.0), ("b.mp4", 87.0)]


def test_abandon_avant_que_je_rejoigne_la_course(tmp_path):
    """Absente du second replay, cette voiture garde ses tours, mais pas sa place du moment de ma coupure."""
    sc = scenario()
    sc.cars[0].absent.append((300, 2000))
    header, rows = enrich(*simulate.generate(sc))
    first, _, _ = extract(tmp_path / "avant", header, [r for r in rows if r["SessionTime"] <= 290])
    last, _, _ = extract(tmp_path / "apres", header, [r for r in rows if r["SessionTime"] >= 310])
    leader = course_data.join_parts([first, last])["voitures"][0]
    assert first["voitures"][0]["arrivee"] == 1 and 0 not in laps_of(last)
    assert (leader["arrivee"], [lap["n"] for lap in leader["tours"]]) == (None, [1, 2])


def test_replay_arrete_avant_le_depart(tmp_path):
    """Session quittée pendant la mise en grille : le tour de formation devenait une course."""
    sc = scenario()
    header, rows = depart_lance(sc)(*simulate.generate(sc))
    with pytest.raises(tr.NoRaceReplay):
        tr.from_rows(header, [r for r in rows if r["SessionTime"] < sc.start_s - 1])


def test_etat_illisible_juste_avant_le_feu_vert():
    """Un seul relevé sans état de session cachait le feu vert : le tour de formation comptait comme un tour."""
    sc = scenario()
    header, rows = depart_lance(sc)(*simulate.generate(sc))
    damaged = copy.deepcopy(rows)
    k = next(k for k, r in enumerate(rows) if r["SessionState"] == tr.STATE_RACING)
    damaged[k - 1]["SessionState"] = None
    assert events.document(tr.from_rows(header, damaged)) == events.document(tr.from_rows(header, rows))


def test_absent_au_feu_vert_je_n_ai_pas_pris_le_depart(tmp_path):
    """Course rejointe en route : pas d'événement « départ », et mes tours ont les numéros de ceux des autres."""
    sc = scenario()
    sc.cars[2].absent.append((0, sc.start_s + 60))
    course, view, found = extract(tmp_path, *enrich(*simulate.generate(sc)))
    assert not [e for e in found["events"] if e["kind"] == "start"]
    assert view["grid"] is None and course["voitures"][0]["grille"] == 1
    assert max(laps_of(course)[2]) == LAPS
