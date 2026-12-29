"""Place en course (`trace.Standing`) et points d'incident inconnus : cas simulés.

Défauts vus sur les vraies courses du 21/12 : P7 à l'arrivée, P3 affichée, parce que les voitures
arrivées devant puis sorties de la session n'étaient plus comptées ; « 0 point d'incident » quand
le replay ne donne aucun compteur.
"""
import pytest

from iretro import course_data, events, highlights, race_view, simulate, trace as tr
from iretro.formats import TELEMETRY
from iretro.trace import Standing

LAPS = 3


def scenario(*gaps, player=2, **kw):
    """Course de trois tours ; un retard constant (s) par voiture, ou ses points clés."""
    cars = [simulate.Car(f"Pilote {i}", str(i), g if isinstance(g, list) else [(0, g)]) for i, g in enumerate(gaps)]
    return simulate.Scenario(cars=cars, player=player, laps=LAPS, **kw)


def leave_after_finish(sc, delay=5.0):
    """Chaque voiture quitte la session peu après son arrivée, comme dans les vraies courses."""
    end = sc.start_s + sc.laps * sc.lap_s
    for car in sc.cars:
        car.absent.append((end + car.gap(end) + delay, 1e9))
    return sc


def extract(tmp_path, sc, results=None, until_s=float("inf")):
    """La course extraite et sa vue ; `until_s` : le replay s'arrête là (je quitte la session)."""
    folder = tmp_path / "courses" / "course"
    folder.mkdir(parents=True)
    header, rows = simulate.generate(sc)
    rows = [r for r in rows if r["SessionTime"] <= until_s]
    if results is not None:
        header["session"]["SessionInfo"]["Sessions"][0]["ResultsPositions"] = results
    simulate.write(str(folder / "trace.jsonl.gz"), header, rows)
    course = course_data.extraire(folder, say=lambda *_: None)
    return course, race_view.build(folder, tmp_path)


def me_in(course):
    return next(v for v in course["voitures"] if v["car_idx"] == course["pilote"]["car_idx"])


def test_les_voitures_arrivees_devant_restent_devant(tmp_path):
    course, view = extract(tmp_path, leave_after_finish(scenario(0, 8, 20, 23)))
    assert me_in(course)["arrivee"] == 3 and view["finish_on_track"] == 3
    assert [lap["position"] for lap in view["laps"]] == [3] * LAPS
    tl = view["timeline"]
    after = [i for i in range(len(tl["position"])) if tl["start_s"] + i > me_in(course)["damier_s"] + 1]
    assert after and {tl["position"][i] for i in after} == {3}
    assert {tl["lap"][i] for i in after} == {LAPS}
    # l'écart sur la ligne ne bouge plus
    assert all(tl["ahead"][i] == 1 and tl["gap_ahead_s"][i] == pytest.approx(12, abs=0.3) for i in after)
    assert tl["behind"][after[-1]] == 3 and tl["gap_behind_s"][after[-1]] == pytest.approx(3, abs=0.3)


def test_overlay_et_evenements_gardent_la_place(tmp_path):
    trace = tr.from_rows(*simulate.generate(leave_after_finish(scenario(0, 8, 20, 20.6), delay=1.0)))
    race = events.find_race(trace)
    end = race.finish_s[2]
    assert {o["position"] for o in highlights.overlay(trace, race, end - 20, end + 5)} == {3}
    found = events.document(trace)["events"]
    assert [e["position_after"] for e in found if e["kind"] == "close_finish"] == [3]
    assert not [e for e in found if e["kind"] in ("overtake", "overtaken")]


def test_une_place_defaite_en_moins_de_3_s_ne_se_montre_pas():
    def shown(*places):
        return [places[k] for k in tr.steady([float(k) for k in range(len(places))], list(places))]
    assert shown(3, 3, 4, 4, 3, 3) == [3] * 6                    # perdue, reprise 2 s après
    assert shown(3, 4, 2, 3, 3) == [3] * 5
    assert shown(3, 3, 4, 4, 4, 3) == [3, 3, 4, 4, 4, 3]         # 3 s : elle a changé
    assert shown(6, 7, 9, 12, 14, 14) == [6, 7, 9, 12, 14, 14]   # un accident, toute la file passe : aussitôt
    assert shown(3, None, 4, 3, 2) == [3, None, 3, 3, 2]


def test_la_video_a_partager_montre_la_place_du_lecteur(tmp_path):
    """Deux voitures collées s'échangent la place une seconde et demie : elle clignotait dans la vidéo, en vert puis en
    rouge. Un vrai dépassement s'y voit à l'image où il se fait."""
    sc = scenario(0, 8, [(0, 8.4), (150, 8.4), (150.3, 7.8), (151.7, 7.8), (152, 8.4), (200, 8.4), (200.5, 7.6)], 20)
    tl = extract(tmp_path, sc)[1]["timeline"]
    trace = tr.load(tmp_path / "courses" / "course" / "trace.jsonl.gz")
    race = events.find_race(trace)
    assert {race.standing.position(2, trace.index_at(s)) for s in (149, 151, 153)} == {2, 3}   # image par image, elle change
    video = highlights.overlay(trace, race, 140, 230)
    passed = next(o["t"] for o in video if o["position"] == 2)
    assert 200 < passed < 201 and {o["position"] for o in video if o["t"] >= passed} == {2}
    assert {(o["position"], o["ahead"], o["behind"]) for o in video if o["t"] < passed} == {(3, "Pilote 1", "Pilote 3")}
    for o in video:
        i = round((o["t"] - tl["start_s"]) / tl["step_s"])
        assert o["position"] in tl["position"][i - 1:i + 2]


def test_la_video_garde_la_grille_jusqu_au_feu_vert():
    """Départ lancé sur deux files (Red Bull Ring, course 1) : ma voisine de file roule un peu devant moi, qui pars devant elle."""
    header, rows = simulate.generate(scenario(0, 8, 8.3, 20))
    header["session"]["SessionInfo"]["Sessions"].insert(0, {
        "SessionNum": 9, "SessionType": "Lone Qualify",
        "ResultsPositions": [{"CarIdx": c, "Position": i + 1} for i, c in enumerate((0, 2, 1, 3))]})
    trace = tr.from_rows(header, rows)
    race = events.find_race(trace)
    video = highlights.overlay(trace, race, race.start_s - 10, race.start_s + 10)
    around = [(o["position"], o["ahead"], o["gap_ahead_s"], o["behind"], o["gap_behind_s"]) for o in video if o["t"] <= race.start_s]
    assert set(around) == {(2, "Pilote 0", None, "Pilote 1", None)}
    assert {(o["position"], o["ahead"], o["behind"]) for o in video if o["t"] > race.start_s} == {(3, "Pilote 1", "Pilote 3")}


def test_voiture_a_un_tour_arrivee_avant_moi_reste_derriere(tmp_path):
    # la voiture 1 perd un tour : elle passe sous le damier avant moi, à un tour
    course, view = extract(tmp_path, leave_after_finish(scenario(0, [(0, 5), (120, 5), (200, 95)], 20), delay=8.0))
    lapped = next(v for v in course["voitures"] if v["car_idx"] == 1)
    assert lapped["damier_s"] < me_in(course)["damier_s"]
    assert (me_in(course)["arrivee"], lapped["arrivee"]) == (2, 3)


def test_etre_soi_meme_a_un_tour(tmp_path):
    course, view = extract(tmp_path, leave_after_finish(scenario(0, 8, [(0, 20), (120, 20), (200, 100)])))
    assert len(view["laps"]) == LAPS - 1 and me_in(course)["arrivee"] == 3


def test_abandon_devant_sa_place_se_gagne_en_le_depassant():
    sc = scenario(0, 8, 20)
    sc.cars[1].absent.append((150.0, 1e9))   # quitte la session en pleine course, 12 s devant moi
    trace = tr.from_rows(*simulate.generate(sc))
    standing = events.find_race(trace).standing
    assert [standing.position(2, trace.index_at(t)) for t in (149, 155, 170)] == [3, 3, 2]
    # partie, elle n'est plus ma voisine directe
    assert standing.neighbours(2, trace.index_at(155)) == (0, None)
    assert standing.position(1, trace.index_at(155)) is None


def test_partir_des_stands_places_apres_la_ligne():
    """Red Bull Ring, course 4 : deux voitures dans leur stand, juste après la ligne, comptaient devant le
    peloton lancé, avec un écart de 197 s, jusqu'à ce qu'il passe à leur hauteur."""
    t = [0.0, 1.0, 2.0, 3.0]
    dist = {0: [-0.02, 0.0, 0.05, 0.1], 1: [-0.01, 0.01, 0.06, 0.11], 2: [0.03, 0.03, 0.03, 0.04]}
    pit = {0: [0] * 4, 1: [0] * 4, 2: [1, 1, 1, 0]}
    waiting = tr.waiting_in_pits(t, dist, pit, 0.5)
    assert waiting == {2: 3.0}
    s = Standing(t, dist, {}, waiting)
    assert [s.position(0, k) for k in range(4)] == [2] * 4
    assert [s.position(2, k) for k in range(4)] == [3] * 4
    assert s.neighbours(0, 0) == (1, None) and s.neighbours(2, 0) == (None, None)
    assert s.neighbours(0, 3) == (1, 2)      # sortie des stands derrière moi : voisine normale
    assert tr.waiting_in_pits(t, dist, {2: [1] * 4}, 0.5) == {2: float("inf")}


def test_vraie_place_des_voisins_apres_un_abandon(tmp_path):
    """Un abandon devant moi garde sa place : la voiture d'avant est ma voisine, à sa place à elle."""
    sc = scenario(0, 8, 20, 30)
    sc.cars[1].absent.append((150.0, 1e9))
    trace = tr.from_rows(*simulate.generate(sc))
    shown = {o["t"]: o for o in highlights.overlay(trace, events.find_race(trace), 140, 175)}
    at = lambda t: shown[min(shown, key=lambda x: abs(x - t))]  # noqa: E731
    assert "ahead_position" not in at(145) and (at(155)["position"], at(155)["ahead_position"]) == (3, 1)
    # dépassé par moi, pas encore par celui qui me suit
    assert at(172)["position"] == 2 and "ahead_position" not in at(172) and at(172)["behind_position"] == 4
    tl = extract(tmp_path, sc)[1]["timeline"]
    i = round((155 - tl["start_s"]) / tl["step_s"])
    assert [tl[k][i] for k in ("position", "ahead", "ahead_position", "behind_position")] == [3, 0, 1, 4]


def test_une_voiture_perdue_de_vue_un_instant_garde_sa_place():
    """Red Bull Ring, course 4 : devant moi, une voiture disparaît 2,7 s du replay puis réapparaît devant."""
    t = [float(k) for k in range(8)]
    me = [0.01 * k for k in range(8)]
    ahead = [0.015 + 0.01 * k for k in range(8)]
    lost = [*ahead[:3], None, None, None, *ahead[6:]]
    s = Standing(t, {0: me, 1: lost}, {})
    assert [s.position(0, k) for k in range(8)] == [2] * 8
    assert {s.neighbours(0, k) for k in range(8)} == {(1, None)}
    # remorquée au stand (en arrière), ou réapparue bien trop loin : le trou reste
    for back in (0.0, 0.5):
        towed = [*ahead[:3], None, None, None, back, back]
        assert tr.without_blinks(t, towed) == towed


def test_arrivee_serree_ordre_de_passage_sur_la_ligne(tmp_path):
    # moins d'un échantillon d'écart avec le vainqueur, dans les deux sens
    for me, place in ((0, 1), (1, 2)):
        course, _ = extract(tmp_path / str(me), leave_after_finish(scenario(0, 0.1, 9, player=me)))
        assert me_in(course)["arrivee"] == place
        assert all(v["damier_s"] is not None for v in course["voitures"])


def test_standing_sans_arrivee_connue():
    s = Standing([0.0, 1.0], {1: [0.1, 0.2], 2: [None, 0.3]}, {})
    assert (s.position(1, 0), s.position(1, 1), s.position(2, 0), s.position(2, 1)) == (1, 2, None, 1)


def rows_of(*incidents):
    return [{"CarIdx": i, "Position": i + 1, "ClassPosition": i, "Incidents": n} for i, n in enumerate(incidents)]


@pytest.mark.parametrize("incidents, mine", [
    ((0, 0, 0), None),   # aucun compteur dans le replay : inconnu
    ((4, 0, 0), 0),      # les autres en ont : un vrai 0
    ((0, 1, 3), 3),
])
def test_points_d_incident_inconnus_ou_vrai_zero(tmp_path, incidents, mine):
    course, view = extract(tmp_path, scenario(0, 8, 20), rows_of(*incidents))
    assert course["resultat"]["incidents"] == view["incidents"] == mine
    assert me_in(course)["incidents"] == mine


def test_points_d_incident_de_ma_telemetrie_a_defaut_du_replay(tmp_path):
    """Red Bull Ring, course 3 : le replay ne donne aucun point, ma télémétrie en compte 9."""
    course, _ = extract(tmp_path, scenario(0, 8, 20), rows_of(0, 0, 0))
    folder = tmp_path / "courses" / "course"
    finish = me_in(course)["damier_s"]
    assert course["resultat"]["incidents"] is None
    for last_s, shown in ((finish + 1, 9), (finish - 60, None)):   # enregistrement arrêté en route : inconnu
        TELEMETRY.write(folder, {"format": TELEMETRY.name, "version": TELEMETRY.version,
                                 "channels": {"t": [1.0, last_s], "incident_count": [0, 9]}})
        assert race_view.build(folder, tmp_path)["incidents"] == shown


def test_replay_coupe_avant_mon_arrivee_place_sur_la_ligne_inconnue(tmp_path):
    course, view = extract(tmp_path, scenario(0, 8, 20, end_after_s=10.0), rows_of(1, 0, 0))
    assert me_in(course)["damier_s"] is None
    assert view["finish_on_track"] is None and view["finish"] == 3


def timed(sc, before_s=20.0):
    """Course au temps : le damier sort `before_s` avant l'arrivée du premier."""
    header, rows = simulate.generate(sc)
    header["session"]["SessionInfo"]["Sessions"][0]["SessionLaps"] = "unlimited"
    end = sc.start_s + sc.laps * sc.lap_s
    for row in rows:
        if end - before_s <= row["SessionTime"] < end:
            row["SessionState"] = 5
    return tr.from_rows(header, rows)


def test_course_au_temps_victoire_prise_dans_le_dernier_tour():
    # je suis 1 s derrière le leader quand le temps expire (280 s), 0,5 s devant lui sur la ligne
    trace = timed(scenario([(0, 0), (282, 0), (292, 1.5)], [(0, 1.0)], 20, player=1, end_after_s=120))
    race = events.find_race(trace)
    assert race.finish_s[1] == pytest.approx(301, abs=0.5) and race.finish_s[0] == pytest.approx(301.5, abs=0.5)
    assert race.laps == LAPS
    assert race.standing.position(1, trace.index_at(330)) == 1


def test_course_au_temps_leader_qui_abandonne_dans_le_dernier_tour():
    # la voiture 2, à un tour, passe la ligne avant le nouveau premier : elle doit encore finir après lui
    sc = scenario([(0, 0)], [(0, 10)], [(0, 5), (120, 5), (200, 95)], player=1, end_after_s=150)
    sc.cars[0].absent.append((290.0, 1e9))
    sc.laps += 1   # le simulateur arrête les voitures après son dernier tour : il lui en faut un de plus
    race = events.find_race(timed(sc, before_s=110))   # damier à 280 s, dans le troisième tour
    assert 0 not in race.finish_s and race.laps == LAPS
    assert race.finish_s[1] == pytest.approx(310, abs=0.5) and race.finish_s[2] > race.finish_s[1]


def test_tour_de_l_overlay_apres_une_arrivee_a_un_tour():
    trace = tr.from_rows(*simulate.generate(scenario(0, 8, [(0, 20), (120, 20), (200, 100)])))
    race = events.find_race(trace)
    end = race.finish_s[2]
    assert highlights.overlay(trace, race, end - 3, end + 5)[-1]["lap"] == LAPS - 1


# ---------------------------------------------------------------- partir avant la fin

def result_rows(*laps, order=None):
    """Résultats d'iRacing gardés par le replay : tours bouclés de chaque voiture, et leur ordre."""
    order = order or range(len(laps))
    return [{"CarIdx": c, "Position": i + 1, "ClassPosition": i, "LapsComplete": laps[c], "Incidents": 0}
            for i, c in enumerate(order)]


def test_quitter_la_course_ne_fait_pas_tomber_le_drapeau(tmp_path):
    """Red Bull Ring, 24/12 : je quitte la course au quatrième tour. Le dernier passage du premier sur la ligne
    passait pour l'arrivée : un vainqueur, des écarts figés, « Tour 3 / 4 » pour une course de 9 tours."""
    sc = scenario(0, 8, 20, 30, 40)
    sc.cars[4].absent.append((110.0, 1e9))   # partie avant moi, un tour de moins
    left_s = 260.0                           # dans le troisième tour, 12 s derrière la voiture 1
    course, view = extract(tmp_path, sc, result_rows(2, 2, 2, 2, 0), until_s=left_s)
    assert course["chrono"]["damier_s"] is None and course["resultat"]["tours_course"] is None
    assert all(v["damier_s"] is None for v in course["voitures"])
    # les voitures encore en course finiront devant moi ; celle partie avant moi reste derrière
    assert {v["car_idx"]: v["arrivee"] for v in course["voitures"]} == {0: 1, 1: 2, 3: 3, 2: 4, 4: 5}
    assert course["resultat"]["arrivee"] == 4 and me_in(course)["arrivee_officielle"] is None
    assert view["winner"] is None and view["field"]["won"] is None and view["finish_on_track"] is None
    assert view["laps_total"] == 3 and max(view["timeline"]["lap"][-5:]) == 3    # « Tour 3 / 3 », le dernier commencé
    assert view["race"]["end_s"] == pytest.approx(left_s, abs=0.5)               # ma course se voit jusqu'au bout
    assert view["timeline"]["gap_ahead_s"][-1] == pytest.approx(12, abs=0.3)

    trace = tr.load(tmp_path / "courses" / "course" / "trace.jsonl.gz")
    race = events.document(trace)["race"]
    assert (race["checkered_s"], race["finish_s"], race["laps"]) == (None, None, None)
    moments = highlights.detect(trace)["race"]
    assert (moments["checkered_s"], moments["laps"], moments["finish_position"]) == (None, None, 4)


def test_quitter_la_course_pres_de_la_ligne_n_est_pas_une_arrivee_serree(tmp_path):
    """Le tour où tout le monde passait la ligne avant mon départ se lisait comme le dernier : fausse arrivée
    serrée, faux dernier tour."""
    header, rows = simulate.generate(scenario(0, 8, 20, 20.3))
    trace = tr.from_rows(header, [r for r in rows if r["SessionTime"] <= 240])
    found = events.document(trace)["events"]
    assert not [e for e in found if e["kind"] == "close_finish" or "last_lap" in e["tags"]]


def test_abandon_au_dernier_tour_le_replay_s_arrete_avant_les_autres(tmp_path):
    """Oulton Park, 19/12 17h40 : accidenté au dernier tour, je pars avant l'arrivée des autres. Les résultats
    gardés par le replay me donnaient encore 7e ; 12e au classement d'iRacing."""
    sc = scenario(0, 8, 20, [(0, 30), (100, 30), (200, 50)], [(0, 40), (100, 40), (200, 70)], end_after_s=35.0)
    sc.cars[2].absent.append((285.0, 1e9))
    course, view = extract(tmp_path, sc, result_rows(3, 3, 2, 2, 2))
    assert {v["car_idx"]: v["arrivee"] for v in course["voitures"]} == {0: 1, 1: 2, 3: 3, 4: 4, 2: 5}
    assert course["resultat"]["arrivee"] == view["finish"] == 5 and view["finish_on_track"] is None
    assert [v["arrivee_officielle"] for v in course["voitures"]] == [1, 2, None, None, None]
    assert view["winner"]["car_idx"] == 0


def test_un_abandon_se_classe_a_l_instant_de_son_dernier_tour(tmp_path):
    """Comme iRacing (Oulton Park, course 3) : partie avec deux tours bouclés, une voiture reste devant celle
    qui finit avec deux tours, bouclés plus tard."""
    sc = scenario(0, [(0, 5), (120, 5), (200, 100)], 8)
    sc.cars[2].absent.append((280.0, 1e9))   # trois tours en vue, deux bouclés
    course, _ = extract(tmp_path, sc)
    assert {v["car_idx"]: (len(v["tours"]), v["arrivee"]) for v in course["voitures"]} == {0: (3, 1), 2: (2, 2), 1: (2, 3)}


def test_arretee_en_piste_jusqu_au_bout_elle_n_a_pas_boucle_son_tour(tmp_path):
    """La session close, la voiture en panne au bord de la piste ne finira plus : ses tours bouclés la classent."""
    sc = scenario(0, 5, [(0, 12), (285, 12), (900, 627)])
    sc.cars[1].absent.append((280.0, 1e9))
    course, _ = extract(tmp_path, sc)
    assert [(len(v["tours"]), v["arrivee"]) for v in course["voitures"]] == [(3, 1), (2, 2), (2, 3)]


def test_restee_a_son_stand_une_voiture_ne_finit_devant_personne():
    header, rows = simulate.generate(scenario(0, 8, 20, 30))
    rows = [r for r in rows if r["SessionTime"] <= 260]   # je pars dans le troisième tour
    for r in rows:   # la voiture 3 ne quitte jamais son stand
        r["CarIdxLapDistPct"][3], r["CarIdxTrackSurface"][3], r["CarIdxOnPitRoad"][3] = 0.02, tr.IN_PIT_STALL, True
        r["CarIdxLap"][3], r["CarIdxLapCompleted"][3] = 1, 0
    trace = tr.from_rows(header, rows)
    assert events.find_race(trace).finish_positions(trace) == {0: 1, 1: 2, 2: 3, 3: 4}


@pytest.mark.parametrize("laps, finish", [(3, 1), (2, 2)])
def test_resultats_du_replay_penalite_ou_perimes(tmp_path, laps, finish):
    """Définitifs, ils donnent ma place avec les pénalités. D'avant mon arrivée (il m'y manque un tour), ils ne
    disent rien : l'appli annonçait une pénalité."""
    course, view = extract(tmp_path, scenario(0, 8, 20, player=1), result_rows(3, laps, 3, order=(1, 0, 2)))
    assert (course["resultat"]["arrivee"], view["finish"], view["finish_on_track"]) == (finish, finish, 2)


@pytest.mark.parametrize("absent_s", [8.0, 14.0])
def test_absente_en_passant_le_damier_elle_ne_repasse_pas_devant(tmp_path, absent_s):
    """La voiture 1 suit le premier et disparaît du replay sur la ligne : on ne sait pas quand elle a fini, mais
    son tour de rentrée ne la met devant personne."""
    sc = scenario(0, 8, 40)
    line = sc.start_s + sc.laps * sc.lap_s + 8
    sc.cars[1].absent.append((line - absent_s / 2, line + absent_s / 2))
    course, view = extract(tmp_path, sc)
    assert [v["arrivee"] for v in course["voitures"]] == [1, 2, 3]
    assert course["voitures"][1]["damier_s"] is None
    assert view["timeline"]["position"][-1] == 3


def test_le_pilote_suivi_par_un_spectateur_n_est_pas_parti():
    """Le replay s'arrête quand celui qui l'enregistre s'en va, pas le pilote que l'on suit."""
    header, rows = simulate.generate(scenario(0, 8, 20))
    rows = [r for r in rows if r["SessionTime"] <= 250]
    header["player"]["car_idx"], header["session"]["DriverInfo"]["DriverCarIdx"] = 1, 2
    trace = tr.from_rows(header, rows)
    assert events.find_race(trace).finish_positions(trace) == {0: 1, 1: 2, 2: 3}
    header["player"]["car_idx"], header["session"]["DriverInfo"]["DriverCarIdx"] = 1, 1
    trace = tr.from_rows(header, rows)
    assert events.find_race(trace).finish_positions(trace) == {0: 1, 2: 2, 1: 3}


@pytest.mark.parametrize("seen, places", [
    ("au stand", {0: 1, 1: 2, 3: 3, 2: 4}),      # arrivée à son stand il y a 5 s : elle repartira
    ("garée", {0: 1, 1: 2, 2: 3, 3: 4}),         # depuis 40 s : elle a abandonné
    ("perdue de vue", {0: 1, 1: 2, 3: 3, 2: 4}),
])
def test_arret_au_stand_ou_absence_d_un_instant_quand_je_pars(seen, places):
    """Une voiture à son stand, ou absente, au dernier relevé n'a pas forcément abandonné."""
    left_s = 260.0
    since = left_s - (40 if seen == "garée" else 5)
    header, rows = simulate.generate(scenario(0, 8, 20, 30))
    rows = [r for r in rows if r["SessionTime"] <= left_s]
    stop = next(r["CarIdxLapDistPct"][3] for r in rows if r["SessionTime"] >= since)
    for r in rows:
        if r["SessionTime"] >= since and seen == "perdue de vue":
            r["CarIdxLapDistPct"][3], r["CarIdxTrackSurface"][3] = -1, tr.NOT_IN_WORLD
        elif r["SessionTime"] >= since:
            r["CarIdxLapDistPct"][3], r["CarIdxTrackSurface"][3], r["CarIdxOnPitRoad"][3] = stop, tr.IN_PIT_STALL, True
    trace = tr.from_rows(header, rows)
    assert events.find_race(trace).finish_positions(trace) == places


@pytest.mark.parametrize("before_s", [0.1, 0.4])
def test_a_un_tour_passee_juste_avant_le_vainqueur_elle_roule_encore(before_s):
    """Passée juste avant le vainqueur, même entre les deux mêmes relevés, une voiture à un tour a encore un tour à
    faire : elle n'est pas arrivée, et finira devant moi, arrêté dans le dernier tour."""
    sc = scenario(0.2, 8, 20, [(0, 40), (100, 40), (270, 90.2 - before_s)], end_after_s=35.0)
    sc.cars[2].absent.append((285.0, 1e9))
    header, rows = simulate.generate(sc)
    trace = tr.from_rows(header, rows)
    race = events.find_race(trace)
    assert race.finish_s.keys() == race.standing.finish_s.keys() == {0, 1}
    assert race.finish_positions(trace) == {0: 1, 1: 2, 3: 3, 2: 4}


def test_l_etat_reste_de_la_session_d_avant_n_est_pas_un_drapeau():
    header, rows = simulate.generate(scenario(0, 8, 20))
    rows[0]["SessionState"] = tr.STATE_COOLDOWN
    race = events.find_race(tr.from_rows(header, rows))
    assert race.laps == LAPS and race.checkered_s == pytest.approx(300, abs=1)


def test_vainqueur_officiel_connu_meme_si_je_pars_avant_les_autres(tmp_path):
    """La première passée a pris une pénalité, je pars avant que les derniers arrivent : ma place officielle n'est
    pas connue, celle du vainqueur l'est."""
    sc = scenario(0, 8, 20, [(0, 30), (100, 30), (200, 50)], end_after_s=35.0)
    sc.cars[2].absent.append((285.0, 1e9))
    course, view = extract(tmp_path, sc, result_rows(3, 3, 2, 2, order=(1, 0, 2, 3)))
    assert me_in(course)["arrivee_officielle"] is None and view["winner"]["car_idx"] == 1


def test_ligne_passee_pendant_une_absence_le_tour_garde_son_heure():
    """Perdue de vue 7 s sur la ligne, la voiture 1 a quand même bouclé ce tour avant la 2 : partie ensuite, elle
    reste devant."""
    sc = scenario(0, 8, 20, 40)
    sc.cars[1].absent += [(214.0, 221.0), (260.0, 1e9)]
    sc.cars[2].absent.append((270.0, 1e9))
    header, rows = simulate.generate(sc)
    trace = tr.from_rows(header, rows)
    assert trace.crossing_time(1, 2.0) is None
    assert events.find_race(trace).finish_positions(trace) == {0: 1, 3: 2, 1: 3, 2: 4}


def test_resultats_lus_meme_sans_le_type_de_la_session(tmp_path):
    """Infos de session abîmées : le numéro relevé par la lecture du replay suffit à retrouver ses résultats."""
    header, rows = simulate.generate(scenario(0, 8, 20))
    session = header["session"]["SessionInfo"]["Sessions"][0]
    session["ResultsPositions"], header["race_session_num"] = result_rows(3, 3, 3, order=(1, 0, 2)), session["SessionNum"]
    del session["SessionType"]
    trace = tr.from_rows(header, rows)
    assert {c: r["Position"] for c, r in events.find_race(trace).final_results(trace).items()} == {1: 1, 0: 2, 2: 3}
