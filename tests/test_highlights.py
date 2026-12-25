"""Tests de la détection des moments forts sur des courses simulées.

Lancer : python -m pytest tests
"""
import json

import pytest

from iretro import cameras, events, highlights, simulate, trace as tr
from iretro.highlights.__main__ import main
from iretro.simulate import Car


def run(sc, markers=None, transform=None):
    header, rows = simulate.generate(sc)
    if transform:
        header, rows = transform(header, rows)
    t = tr.from_rows(header, rows, markers)
    return highlights.detect(t)


def of_type(result, typ):
    return [m for m in result["moments"] if m["type"] == typ]


def near(moments, time_s, tol=8.0, opponent=None):
    return [m for m in moments if abs(m["peak_s"] - time_s) <= tol
            and (opponent is None or (m["opponent"] or {}).get("car_idx") == opponent)]


@pytest.fixture(scope="module")
def demo():
    return run(simulate.demo_scenario())


def test_course_resume(demo):
    r = demo["race"]
    assert r["laps"] == 10
    assert r["grid_position"] == 5
    assert r["finish_position"] == 4
    assert abs(r["start_s"] - 30) < 1
    assert 89 < r["ref_lap_s"] < 93


def test_depart_toujours_present(demo):
    (m,) = of_type(demo, "depart")
    assert m["score"] >= 90
    assert m["start_s"] < 30 < m["end_s"]


def test_depassements_gagnes(demo):
    gained = of_type(demo, "depassement_gagne")
    assert near(gained, 131, opponent=3), "dépassement sur Bruno"
    assert near(gained, 458, opponent=5), "je repasse Emma"
    carla = near(gained, 585, tol=10, opponent=2)
    assert carla and "erreur_adverse" in carla[0]["tags"]
    assert len(gained) == 3


def test_depassements_subis(demo):
    lost = of_type(demo, "depassement_perdu")
    during_spin = [m for m in lost if "pendant_mon_incident" in m["tags"]]
    assert {m["opponent"]["car_idx"] for m in during_spin} == {5, 7}
    felix = near(lost, 708, tol=10, opponent=6)
    assert felix and not felix[0]["tags"], "Félix me passe proprement"
    assert felix[0]["position_before"] == felix[0]["position_after"] - 1


def test_passage_au_stand_pas_un_depassement(demo):
    hugo = [m for m in demo["moments"] if m["type"].startswith("depassement")
            and m["opponent"]["car_idx"] == 7 and m["peak_s"] > 600]
    assert hugo == []


def test_tete_a_queue(demo):
    """Tête-à-queue seul : toujours un incident, comme iRacing le noterait (décision du 21/12, écart N°5)."""
    spin = near(of_type(demo, "incident"), 330, tol=5)
    assert spin and "perte_de_controle" in spin[0]["tags"]
    assert 4 <= spin[0]["details"]["temps_perdu_s"] <= 8
    assert spin[0]["details"]["hors_piste"]
    assert not near(of_type(demo, "sortie_piste"), 330, tol=5)


def _spin_scenario(other_gap: float, other_spins: bool):
    """Je perds le contrôle à 300 s ; une voiture roule à other_gap s de moi (négatif = derrière)."""
    sc = simulate.clean_scenario()
    me, other = sc.cars[sc.player], sc.cars[sc.player + 1]
    g0 = me.gaps[0][1]
    me.gaps = [(sc.start_s, g0), (300, g0), (302, g0 + 1.5), (306, g0 + 5.0), (1000, g0 + 5.0)]
    me.off_track = [(301, 305)]
    og = g0 - other_gap
    other.gaps = [(sc.start_s, og), (1000, og)] if not other_spins else \
        [(sc.start_s, og), (300, og), (302, og + 1.6), (306, og + 5.5), (1000, og + 5.5)]
    return run(sc)


def test_voiture_qui_arrive_pendant_mon_tete_a_queue_pas_un_contact():
    """Remarque de Quentin (Oulton Park, Simon Fowler) : je perds le contrôle seul, la voiture
    qui me suivait à 1,5 s me rattrape et me passe pendant que je suis arrêté. Ce n'est pas
    un contact, et le moment commence à la perte de contrôle. Le tête-à-queue est un incident
    (écart N°5), sans adversaire."""
    r = _spin_scenario(-1.5, other_spins=False)
    (spin,) = near(of_type(r, "incident"), 300, tol=3)
    assert spin["opponent"] is None and "contact_probable" not in spin["tags"]
    assert "perte_de_controle" in spin["tags"]
    assert spin["peak_s"] <= 302, "le moment commence quand je perds le contrôle"
    (passe,) = near(of_type(r, "depassement_perdu"), 302, tol=5)
    assert "pendant_mon_incident" in passe["tags"]


def test_contact_avec_la_voiture_collee_qui_part_aussi():
    r = _spin_scenario(0.05, other_spins=True)
    (inc,) = near(of_type(r, "incident"), 300, tol=3)
    assert "contact_probable" in inc["tags"] and inc["opponent"]["car_idx"] == 3


def test_voiture_dix_metres_devant_qui_part_aussi_pas_un_contact():
    """À 0,25 s (une dizaine de mètres), les deux voitures ne peuvent pas se toucher."""
    r = _spin_scenario(0.25, other_spins=True)
    (inc,) = near(of_type(r, "incident"), 300, tol=3)
    assert "contact_probable" not in inc["tags"] and inc["opponent"] is None


def test_incident_proche_sans_reaction_pas_filme(demo):
    """Règle 1 : l'incident d'une voiture devant moi, passée à mon rythme, n'est pas un incident pour
    moi. Il est dans events.json (`nearby_incident`), pas dans la vidéo."""
    assert not of_type(demo, "incident_evite")
    header, rows = simulate.generate(simulate.demo_scenario())
    doc = events.document(tr.from_rows(header, rows))
    (e,) = [e for e in doc["events"] if e["kind"] == "nearby_incident"]
    assert e["opponent"]["car_idx"] == 2 and abs(e["peak_s"] - 585) < 5 and e["my_reaction"] == "none"
    assert e["id"] not in {m["event_id"] for m in demo["moments"]}


def _avoidance(reaction):
    """events.json d'une scène où une voiture part en tête-à-queue 0,4 s devant moi, et ma réaction."""
    def ev(id_, kind, start, **kw):
        return {"id": id_, "kind": kind, "start_s": start, "end_s": start + 8, "peak_s": start + 4, "score": 60,
                "lap": 3, "opponent": {"car_idx": 2, "name": "Rémi", "car_number": "2"}, "tags": [],
                "details": {}, "key_windows": [], "children": [], **kw}
    return {"events": [ev("e01", "start", 30.0, opponent=None, position_before=3, position_after=3,
                          details={"places_first_lap": 0}),
                       ev("e02", reaction[0], 400.0, my_reaction=reaction[1],
                          details={"gap_s": 0.4, "opponent_time_lost_s": 6.0, "my_min_speed_ratio": 0.7})],
            "pit_stops": []}


def test_incident_evite_quand_je_reagis():
    """Je lève ou je freine pour éviter l'incident d'un autre : un incident évité, filmé ; les
    chiffres du jugement (evidence) restent dans events.json."""
    header, rows = simulate.generate(simulate.demo_scenario())
    t = tr.from_rows(header, rows)
    r = highlights.detect(t, events=_avoidance(("avoidance", "reaction")))
    (m,) = of_type(r, "incident_evite")
    assert m["event_id"] == "e02" and m["opponent"]["car_idx"] == 2 and m["details"] == {
        "ecart_s": 0.4, "temps_perdu_adversaire_s": 6.0}
    assert m["description"].endswith("je l'évite.")
    # je le touche : un incident, filmé en Chase reculée et en temps réel
    (m,) = of_type(highlights.detect(t, events=_avoidance(("incident", "contact"))), "incident")
    assert "contact_probable" in m["tags"] and not m["slow_motion"] and m["camera"]["role"] == "chase_back"
    # je passe à mon rythme : rien à filmer
    r = highlights.detect(t, events=_avoidance(("nearby_incident", "none")))
    assert [m["type"] for m in r["moments"]] == ["depart"]


def test_batailles(demo):
    battles = of_type(demo, "bataille")
    assert near(battles, 945, tol=60, opponent=1), "dernier tour derrière Alice"
    last = near(battles, 945, tol=60, opponent=1)[0]
    assert "dernier_tour" in last["tags"]
    # règle 4 : pas de rôle global ; sans analyse des virages, la bataille n'a pas de rôle
    assert "role" not in last["details"] and last["description"].startswith("Bataille avec")
    hugo = [m for m in battles if m["opponent"]["car_idx"] == 7 and m["peak_s"] > 500]
    assert hugo


def test_role_d_une_bataille_donne_par_ses_moments():
    doc = {"events": [{"id": "e01", "kind": "battle", "children": ["e03", "e04"]},
                      {"id": "e03", "kind": "attack"}, {"id": "e04", "kind": "side_by_side"},
                      {"id": "e05", "kind": "defense"}]}
    by_id = {e["id"]: e for e in doc["events"]}
    assert highlights.battle_role(doc["events"][0], by_id) == "attack"
    assert highlights.battle_role({"kind": "battle", "children": ["e03", "e05"]}, by_id) is None   # mêlées
    assert highlights.battle_role({"kind": "battle", "children": ["e04"]}, by_id) is None          # côte à côte
    e = highlights.event_of({**doc["events"][0], "start_s": 1, "end_s": 50, "peak_s": 20, "score": 70,
                             "tags": [], "details": {"duration_s": 49, "min_gap_s": 0.2}}, by_id)
    m = highlights.moment_of(e)
    assert m.details["role"] == "attaque" and "attaque" in m.tags


def test_bataille_seulement_avec_mes_voisins():
    """Dans un train de voitures espacées de 0,4 s, je ne suis en bataille qu'avec la voiture
    juste devant et celle juste derrière, pas avec celles qui sont deux places plus loin."""
    S = 30.0
    cars = [simulate.Car(f"Pilote {i}", str(10 + i), [(S, 0.4 * i), (1000, 0.4 * i)]) for i in range(5)]
    cars.append(simulate.Car("Loin", "99", [(S, 8.0), (1000, 8.0)]))
    r = run(simulate.Scenario(cars=cars, player=2, start_s=S, laps=5))
    opponents = {m["opponent"]["car_idx"] for m in of_type(r, "bataille")}
    assert opponents == {1, 3}


def test_arrivee_serree(demo):
    (m,) = of_type(demo, "arrivee")
    assert m["opponent"]["car_idx"] == 1
    assert abs(m["details"]["ecart_s"] - 0.2) < 0.05
    assert m["details"]["devant"] is False
    assert not m["slow_motion"], "une arrivée serrée reste en temps réel"


def test_clips_couvrent_les_moments(demo):
    ids = {m["id"]: m for m in demo["moments"]}
    seen = set()
    for c in demo["clips"]:
        assert c["start_s"] < c["end_s"]
        plan = c["camera_plan"]
        assert plan[0]["from_s"] == c["start_s"] and plan[-1]["to_s"] == c["end_s"]
        assert all(a["to_s"] == b["from_s"] for a, b in zip(plan, plan[1:]))
        assert all(p["group"] for p in plan)
        assert not any(cameras.is_forbidden(p["group"]) for p in plan), "caméra TV ou lointaine"
        seen.update(c["moments"])
    assert seen == set(ids)
    # clips dans l'ordre et sans chevauchement
    assert all(a["end_s"] < b["start_s"] for a, b in zip(demo["clips"], demo["clips"][1:]))
    # une course de 16 min donne une rétrospective courte
    assert sum(c["duration_s"] for c in demo["clips"]) < 6 * 60


def test_course_sans_histoire():
    r = run(simulate.clean_scenario())
    types = {m["type"] for m in r["moments"]}
    assert types == {"depart"}


def test_sans_session_state():
    """Sans SessionState (donnée absente), départ et arrivée sont déduits des distances."""
    def strip(header, rows):
        for row in rows:
            row.pop("SessionState")
        return header, rows
    r = run(simulate.demo_scenario(), transform=strip)
    assert abs(r["race"]["start_s"] - 30) < 2
    assert r["race"]["laps"] == 10
    assert of_type(r, "arrivee")
    assert near(of_type(r, "depassement_gagne"), 131, opponent=3)


def test_voiture_absente_et_decalage_tour():
    """Une voiture qui disparaît (déconnexion) puis revient ne crée pas de faux dépassement."""
    sc = simulate.clean_scenario()
    sc.cars[3].absent = [(200, 230)]
    sc.lap_lag_samples = 3
    r = run(sc)
    assert {m["type"] for m in r["moments"]} == {"depart"}


def test_marqueurs_replay():
    sc = simulate.clean_scenario()
    r = run(sc, markers=[(250.0, 2), (300.0, 1)])  # incident sur ma voiture, puis sur la voiture 6 s devant
    assert near(of_type(r, "incident"), 250, tol=1)
    assert not of_type(r, "incident_evite")


def test_un_marqueur_seul_n_est_pas_un_incident_evite():
    """Une voiture proche devant moi, marquée par iRacing mais qui n'a rien perdu : je n'ai rien évité."""
    sc = simulate.clean_scenario()
    sc.cars[1].gaps = [(30.0, 10.0), (1000, 10.0)]     # à 2 s devant moi toute la course
    found = events.detect_events(tr.from_rows(*simulate.generate(sc), [(300.0, 1)]))
    assert [e.type for e in found.events] == ["start"]


def test_compteur_incidents_en_direct():
    def add_count(header, rows):
        for row in rows:
            row["PlayerCarMyIncidentCount"] = 0 if row["SessionTime"] < 400 else 2
        return header, rows
    r = run(simulate.clean_scenario(), transform=add_count)
    (m,) = of_type(r, "incident")
    assert abs(m["peak_s"] - 400) < 1 and m["details"]["points"] == 2


def test_filtre_score(demo):
    f = highlights.filter_score(demo, 75)
    assert all(m["score"] >= 75 or m["type"] == "depart" for m in f["moments"])
    kept = {m["id"] for m in f["moments"]}
    assert all(set(c["moments"]) & kept for c in f["clips"])


def test_fichier_et_ligne_de_commande(tmp_path, capsys):
    path = tmp_path / "course.jsonl.gz"
    header, rows = simulate.generate(simulate.demo_scenario())
    simulate.write(str(path), header, rows, markers=[{"SessionTime": 330.0, "CarIdx": None}])
    out = tmp_path / "moments.json"
    main([str(path), "-o", str(out)])
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["format"] == "iretro.moments" and data["version"] == "1.4" and data["moments"] and data["clips"]
    spin = near(of_type(data, "incident"), 330, tol=5)
    assert spin and "marqueur_replay" in spin[0]["tags"]
    assert "Arrivée serrée" in capsys.readouterr().out


def test_deux_cameras_stables():
    """Décision du 20/12/2026 : Chase et Chase reculée (Far Chase). Pas de caméra lointaine, sauf la
    Chopper d'un choc en chaîne (25/12)."""
    groupes = {g for role, gs in cameras.CAMERA_GROUPS.items() for g in gs if role != "above"}
    assert [s for s, r in highlights.CAMERA_BY_SITUATION.items() if r == "above"] == ["chain_contact"]
    assert groupes == {"Chase", "Far Chase"}
    roles = set(highlights.CAMERA_BY_SITUATION.values())
    assert roles <= set(cameras.CAMERA_GROUPS) | {highlights.AUTO_ROLE}
    assert highlights.CAMERA_BY_SITUATION["incident"] == "chase"


def test_incident_sans_contact_en_chase(demo):
    for m in demo["moments"]:
        if m["type"] in ("sortie_piste", "erreur", "incident_evite") or "perte_de_controle" in m["tags"]:
            assert m["camera"]["role"] == "chase", m["type"]


def _scene(*events, behind=5.0):
    """Le plan de caméras de la course pour des événements écrits à la main, une voiture `behind` s derrière moi."""
    base = {"lap": 3, "opponent": None, "details": {}, "key_windows": [], "children": [], "tags": []}
    r = highlights.detect(race_between([(S, 20.0), (1000, 20.0)], [(S, 20.0 + behind), (1000, 20.0 + behind)]), events={
        "events": [{"id": f"e{i:02d}", **base, **e} for i, e in enumerate(events)], "pit_stops": []})
    return [(p["from_s"], p["to_s"], p["role"]) for p in r["race_camera_plan"]]


def _event(kind, start, peak, end, score, **kw):
    return {"kind": kind, "start_s": start, "peak_s": peak, "end_s": end, "score": score, **kw}


def test_choc_subi_en_chase_reculee():
    """Course du 24/12 : percuté par l'arrière, puis perte de contrôle mieux notée 11 s après. On voit la
    voiture qui me pousse avant et pendant le choc, puis ma voiture de près quand je pars seul."""
    contact = _event("incident", 550.4, 556.4, 568.0, 85, tags=["probable_contact"])
    spin = _event("incident", 561.6, 567.6, 581.6, 92, tags=["lost_control"])
    plan = _scene(contact, spin)
    assert role_at(plan, 545) == "chase"
    assert {role_at(plan, t) for t in (550.5, 551.7, 556.4, 559, 561)} == {"chase_back"}
    assert role_at(plan, 567.6) == "chase"
    # la faute qui suit de près ne coupe pas le choc
    plan = _scene(contact, {**spin, "start_s": 553.0, "peak_s": 559.0})
    assert role_at(plan, 559) == "chase_back" and role_at(plan, 562) == "chase"
    # dépassé dans le même choc : pas de passage en Chase juste avant
    passed = _event("overtaken", 547.9, 555.9, 559.9, 50, tags=["during_my_incident"])
    assert {role_at(_scene(contact, passed), t) for t in (548, 550, 556)} == {"chase_back"}
    assert role_at(_scene({**spin, "start_s": 550.0}, passed), 548) == "chase"   # seul : la Chase


def _chain(third: float, opponent: int = 2):
    """Percuté par la voiture 2, 0,1 s derrière moi ; la voiture 3 à `third` s derrière moi à partir de 551 s."""
    cars = [Car("Léo Leader", "1", [(S, 0.0), (1000, 0.0)]), Car("Moi", "42", [(S, 20.0), (1000, 20.0)]),
            Car("Rémi Gros", "3", [(S, 20.1), (1000, 20.1)]),
            Car("Inès Faure", "66", [(S, 23.0), (545, 23.0), (551, 20.0 + third), (1000, 20.0 + third)])]
    t = tr.from_rows(*simulate.generate(simulate.Scenario(cars=cars, player=1, start_s=S)))
    contact = {**_event("incident", 550.4, 556.4, 568.0, 85, tags=["probable_contact"]), "id": "e01", "lap": 3,
               "opponent": {"car_idx": opponent}, "details": {}, "key_windows": [], "children": []}
    return highlights.detect(t, events={"events": [contact], "pit_stops": []})


def test_choc_en_chaine_vu_d_helicoptere():
    """Course du 24/12 : la voiture qui me percute est elle-même poussée. La Chopper, et seulement là."""
    d = _chain(0.18)
    m, plan = d["moments"][0], d["race_camera_plan"]
    assert m["camera"]["group"] == "Chopper" and m["start_s"] < 549     # on voit les voitures arriver
    chopper = [p for p in plan if p["group"] == "Chopper"]
    assert [(p["from_s"], p["to_s"]) for p in chopper] == [(m["start_s"], m["end_s"])]
    # troisième voiture trop loin, ou choc avec une voiture devant : la Chase reculée
    for d in (_chain(0.6), _chain(0.18, opponent=0), _chain(-0.2)):
        assert {p["role"] for p in d["race_camera_plan"]} <= {"chase", "chase_back"}
        assert d["moments"][0]["camera"]["role"] == "chase_back" and d["moments"][0]["start_s"] == 550.4


def test_incident_note_par_iracing_seul_suit_l_ecart():
    """iRacing note un incident sans que je ralentisse : la caméra selon l'écart, qui montre une voiture collée."""
    seen = _event("incident", 209.0, 215.0, 221.0, 65, details={"replay_marker": True})
    assert role_at(_scene(seen), 215) == "chase"
    assert role_at(_scene(seen, behind=0.3), 215) == "chase_back"


# ------------------------------------------------ caméra selon l'écart (20/12/2026)
# Course de 10 tours (départ 30 s, tour de 90 s). Un Car donne le retard sur la
# référence au fil du temps : 0,4 s de plus que moi = 0,4 s derrière moi.
S = 30.0


def race_between(me: list, other: list) -> tr.Trace:
    cars = [Car("Léo Leader", "1", [(S, 0.0), (1000, 0.0)]),
            Car("Moi", "42", me), Car("Rémi Gros", "3", other),
            Car("Inès Faure", "66", [(S, 60.0), (1000, 60.0)])]
    header, rows = simulate.generate(simulate.Scenario(cars=cars, player=1, start_s=S))
    return tr.from_rows(header, rows)


def gap_plan(me: list, other: list, start: float, end: float) -> list[tuple[float, float, str]]:
    t = race_between(me, other)
    s = highlights.Settings()
    cams = highlights.GapCameras(t, events.find_race(t), s)
    plan = highlights.smooth_plan(cams.segments(start, end), s.cam_min_shot_s)
    return [(p["from_s"], p["to_s"], p["role"]) for p in plan]


def role_at(plan, x):
    return next(r for a, b, r in plan if a <= x <= b)


def test_voiture_trop_loin_derriere_reste_en_chase():
    # 1:16 et 1:47 d'Oulton Park 5 : une voiture à 0,9 s derrière ne se voit pas
    plan = gap_plan([(S, 20.0), (1000, 20.0)], [(S, 20.9), (1000, 20.9)], 200, 260)
    assert {r for *_, r in plan} == {"chase"}


def test_voiture_collee_derriere_en_chase_reculee():
    plan = gap_plan([(S, 20.0), (1000, 20.0)], [(S, 21.5), (200, 21.5), (215, 20.3), (1000, 20.3)], 230, 260)
    assert {r for *_, r in plan} == {"chase_back"}


def test_voiture_qui_revient_chase_reculee_un_peu_avant():
    # 2:52 et 3:34 : Chase tant qu'elle est trop loin pour être vue, Chase reculée 1 s avant qu'elle arrive
    plan = gap_plan([(S, 20.0), (1000, 20.0)],
                    [(S, 23.0), (200, 23.0), (220, 20.3), (1000, 20.3)], 195, 240)
    assert role_at(plan, 210) == "chase"
    assert role_at(plan, 218) == "chase_back"    # 0,5 s à 218,5 s, avec 1 s d'avance
    assert [r for *_, r in plan] == ["chase", "chase_back"]


def test_attaque_devant_en_chase():
    # 3:55 : bataille devant, personne derrière
    plan = gap_plan([(S, 20.3), (1000, 20.3)], [(S, 20.0), (1000, 20.0)], 200, 260)
    assert {r for *_, r in plan} == {"chase"}


def test_depassement_fait_en_chase_reculee():
    # 2:02 : on voit la voiture qu'on dépasse, à côté puis derrière
    plan = gap_plan([(S, 20.5), (200, 20.5), (230, 19.5), (1000, 19.5)], [(S, 20.0), (1000, 20.0)], 190, 250)
    assert role_at(plan, 192) == "chase"
    assert role_at(plan, 215) == "chase_back"    # côte à côte, voiture qui passe derrière


def test_pas_de_plan_trop_court():
    plan = highlights.smooth_plan([
        {"from_s": 0, "to_s": 10, "role": "chase"}, {"from_s": 10, "to_s": 11, "role": "chase_back"},
        {"from_s": 11, "to_s": 12.5, "role": "chase"}, {"from_s": 12.5, "to_s": 30, "role": "chase"}], 3.0)
    assert plan == [{"from_s": 0, "to_s": 10, "role": "chase"}, {"from_s": 10, "to_s": 13, "role": "chase_back"},
                    {"from_s": 13, "to_s": 30, "role": "chase"}]
    assert all(p["to_s"] - p["from_s"] >= 3.0 for p in highlights.smooth_plan([
        {"from_s": 0, "to_s": 1, "role": "chase"}, {"from_s": 1, "to_s": 2, "role": "chase_back"},
        {"from_s": 2, "to_s": 20, "role": "chase"}], 3.0))


def test_overlay_des_clips(demo):
    for c in demo["clips"]:
        ov = c["overlay"]
        assert ov and c["start_s"] - 0.5 <= ov[0]["t"] and ov[-1]["t"] <= c["end_s"] + 0.5
        assert all(b["t"] - a["t"] <= 1.5 for a, b in zip(ov, ov[1:]))
    # dépassement sur Bruno : il est devant puis derrière, position 5 -> 4
    clip = next(c for c in demo["clips"] if c["start_s"] <= 131 <= c["end_s"])
    before = [o for o in clip["overlay"] if o["t"] < 128][-1]
    after = [o for o in clip["overlay"] if o["t"] > 135][0]
    assert before["position"] == 5 and before["ahead"] == "Bruno Petit" and before["gap_ahead_s"] > 0
    assert after["position"] == 4 and after["behind"] == "Bruno Petit" and after["gap_behind_s"] > 0
    # dernier tour : Alice juste devant, écart sous la seconde
    last = demo["clips"][-1]["overlay"]
    assert last[-1]["lap"] >= 10
    assert any(o["ahead"] == "Alice Martin" and o["gap_ahead_s"] < 1 for o in last)


def test_choc_avec_degats_puis_casse():
    """Petit choc hors piste qui coûte peu sur le moment, voiture ralentie ensuite,
    puis la roue lâche : le choc doit sortir comme un incident, pas une simple sortie."""
    sc = simulate.clean_scenario()
    me = sc.cars[sc.player]
    g0 = me.gaps[0][1]
    me.gaps = [(sc.start_s, g0), (200, g0), (202, g0 + 0.6), (228, g0 + 3.2), (238, g0 + 25.0), (1000, g0 + 25.0)]
    me.off_track = [(200.2, 201.8), (229, 238)]
    res = run(sc)
    choc = near(of_type(res, "incident"), 200, tol=4)
    assert choc and "choc_avec_degats" in choc[0]["tags"], [m["description"] for m in res["moments"]]
    assert choc[0]["slow_motion"]
    casse = [m for m in of_type(res, "incident") if "suite_choc" in m["tags"]]
    assert not casse[0]["slow_motion"], "la suite du choc reste en temps réel"
    assert casse and casse[0]["peak_s"] > 225


def test_ralenti_seulement_contre_un_obstacle():
    """Décisions de Quentin des 20 et 21/12 : un choc contre un mur ou un obstacle, rien d'autre."""
    from iretro.events import Event
    from iretro.highlights.moment import slow_motion
    choc = lambda tags=(), **details: slow_motion(  # noqa: E731
        Event("incident", 94.0, 110.0, 100.0, 80, tags=["choc_avec_degats", *tags], evidence=details))
    assert choc() == choc(iracing_events=["contact", "off_track"]) == [(98.0, 102.0)]
    assert choc(["contact_probable"]) == []                    # contre une voiture
    assert choc(iracing_events=["car_contact"]) == []          # iRacing : une voiture, pas un mur
    assert slow_motion(Event("incident", 94.0, 110.0, 100.0, 80, details={"points": 4})) == []


def test_pas_de_degats_sur_course_propre():
    res = run(simulate.clean_scenario())
    assert not any("choc_avec_degats" in m["tags"] for m in res["moments"])
