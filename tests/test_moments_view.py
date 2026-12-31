"""Page « Mes moments » : la vue (iretro.moments_view), l'étoile et leurs adresses (iretro.server)."""
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from iretro import actions, moments_view, server
from iretro.formats import ANALYSE, COURSE, EVENTS, FAVORITES, SCHEMAS_DIR, FormatError

LAP = 90.0


def event(i, kind, start, end, peak=None, rival=None, **more):
    base = {"id": f"e{i:02d}", "kind": kind, "start_s": start, "end_s": end, "peak_s": peak if peak is not None else start,
            "lap": 1 + int(start // LAP), "score": 50, "opponent": None if rival is None else {"car_idx": rival, "name": f"Pilote {rival}"},
            "position_before": None, "position_after": None, "tags": [], "details": {}, "my_reaction": None,
            "caused_by": None, "children": [], "counted": None}
    return {**base, **more}


def types(events):
    return [(m["type"], m["id"]) for m in actions.actions({"events": events})]


def write_race(root: Path, name: str, events: list, date: str, video: bool = True, corners=(("V4", "V4"),)) -> Path:
    d = root / "courses" / name
    d.mkdir(parents=True)
    rel = f"courses/{name}/course_entiere.mp4"
    if video:
        (d / "course_entiere.mp4").write_bytes(b"\0")
    COURSE.write(d, {"id": name, "date": date, "circuit": {"nom_affiche": "Oulton Park Circuit"}, "voiture": {"nom": "Ray Formula 1600"},
                     "pilote": {"car_idx": 9, "irating": 1500}, "chrono": {"tour_reference_s": LAP},
                     "voitures": [{"car_idx": 9, "irating": 1500}, {"car_idx": 1, "irating": 1520}, {"car_idx": 2, "irating": 1910}],
                     "videos": {"course_entiere": {"fichier": rel, "video_debut_s": 0.0, "video_fin_s": 2000.0}}, "clips": []})
    EVENTS.write(d, {"events": events})
    ANALYSE.write(d, {"decoupage": {"virages": [{"id": i, "nom": n} for i, n in corners]},
                      "passages": [{"virage": corners[0][0], "debut_s": 375.0, "fin_s": 390.0}]})
    return d


PASS = event(7, "overtake", 374.0, 386.0, 382.0, 1, position_before=6, position_after=5, counted=True)


@pytest.fixture()
def root(tmp_path) -> Path:
    write_race(tmp_path, "ancienne", [PASS], "2026-12-16T21:00:00")
    write_race(tmp_path, "recente", [event(1, "overtake", 10, 22, 18, 2, counted=True), dict(PASS, id="e02")], "2026-12-19T21:00:00")
    return tmp_path


def test_les_belles_actions_seulement():
    assert types([
        event(1, "start", 0, 60, details={"places_first_lap": 3}),
        event(2, "overtake", 100, 112, 108, 1, counted=True),
        event(3, "overtake", 130, 142, 138, 2, counted=False, my_reaction="none"),       # voiture en difficulté : rien à admirer
        event(4, "overtake", 160, 172, 168, 3, counted=False, my_reaction="reaction"),   # esquive
        event(5, "overtake", 180, 192, 188, 4, counted=False, my_reaction="contact"),
        event(6, "avoidance", 200, 212, 204, 5),
        event(7, "overtake", 201, 213, 206, 5, counted=False, caused_by="e06"),          # dite dans l'incident évité
        event(8, "overtaken", 300, 312, 308, 1, counted=True),
        event(9, "incident", 400, 420, 406), event(10, "off_track", 430, 440), event(11, "mistake", 450, 460),
        event(12, "close_finish", 800, 815, 810, 2),
    ]) == [("start", "e01"), ("overtake", "e02"), ("avoidance", "e04"), ("avoidance", "e06"), ("finish", "e12")]


def test_un_depart_sans_place_gagnee_n_est_pas_une_belle_action():
    assert types([event(1, "start", 0, 60, details={"places_first_lap": 0})]) == []
    assert types([event(1, "start", 0, 60, details={"places_first_lap": -2})]) == []


def test_le_depart_part_des_feux_et_montre_ses_depassements():
    start = event(1, "start", 95, 190, 100, details={"places_first_lap": 2})
    grid, later = event(2, "overtake", 94, 106, 102, 1, counted=True), event(3, "overtake", 122, 134, 130, 2, counted=True)
    shown = actions.actions({"events": [start, grid, later]})
    assert [(m["id"], m["from_s"], m["to_s"]) for m in shown] == [("e01", 100, 125), ("e03", 122, 134)]
    assert types([event(1, "start", 95, 190, 100, details={"places_first_lap": 0}), grid]) == [("overtake", "e02")]


def test_un_depassement_aussitot_repris_est_une_bataille():
    battle = event(1, "battle", 200, 300, 250, 1, details={"position_changes": 2})
    mine = event(2, "overtake", 250, 262, 258, 1, counted=True)
    assert types([battle, mine, event(3, "overtaken", 254, 266, 262, 1, counted=True)]) == [("battle", "e01")]
    assert types([battle, mine, event(3, "overtaken", 258, 270, 266, 1, counted=True)]) == [("overtake", "e02")]
    assert types([battle, mine, event(3, "overtaken", 254, 266, 262, 2, counted=True)]) == [("overtake", "e02")]


def test_un_incident_evite_culmine_quand_je_passe():
    avoided, passed = event(1, "avoidance", 200, 212, 204, 5), event(2, "overtake", 202, 214, 210, 5, counted=False, caused_by="e01")
    [m] = actions.actions({"events": [avoided, passed]})
    assert (m["id"], m["from_s"], m["peak_s"], m["to_s"]) == ("e01", 200, 209.5, 214)
    assert actions.actions({"events": [avoided]})[0]["peak_s"] == 204
    assert actions.actions({"events": [dict(avoided, details={"gap_s": 2.4})]})[0]["peak_s"] == 206.4


def test_un_incident_ou_je_suis_pris_n_est_pas_evite():
    avoided, dodge = event(1, "avoidance", 200, 212, 204, 5), event(2, "overtake", 200, 212, 208, 5, counted=False, my_reaction="reaction")
    for fault in ("incident", "off_track", "mistake"):
        assert types([avoided, event(3, fault, 209, 220)]) == types([dodge, event(3, fault, 209, 220)]) == []
    assert types([avoided, event(3, "incident", 230, 240)]) == [("avoidance", "e01")]
    assert types([avoided, event(3, "incident", 190, 201)]) == [("avoidance", "e01")]              # finie avant
    gained, grass = dict(avoided, position_before=8, position_after=6), event(3, "off_track", 205, 208)
    assert types([gained, grass]) == [("avoidance", "e01")]                                        # l'herbe pour passer
    assert types([dict(gained, position_after=9), grass]) == types([gained, dict(grass, kind="incident")]) == []


def test_un_accident_a_plusieurs_voitures_est_dit_une_fois():
    a, b = event(1, "avoidance", 200, 212, 204, 5, score=60), event(2, "avoidance", 201, 213, 204.3, 6, score=70)
    assert types([a, b]) == [("avoidance", "e02")]
    assert len(types([a, event(3, "avoidance", 240, 252, 244, 6)])) == 2


def test_un_extrait_s_arrete_avant_ma_faute_qui_suit():
    def end(fault):
        [m] = actions.actions({"events": [PASS, event(9, "off_track", fault, fault + 20)]})
        return m["to_s"]
    assert (end(400), end(387), end(383)) == (386, 385, 384)   # l'action reste montrée 2 s après son instant fort
    [m] = actions.actions({"events": [PASS, event(9, "off_track", 381, 400, 386)]})
    assert m["to_s"] == 384                                    # une faute commencée juste avant et qui culmine après


def test_l_extrait_montre_l_action_vite():
    def window(*events):
        [m] = actions.actions({"events": list(events)})
        return actions.clip_window(m)

    def side(start, end):
        return event(20, "side_by_side", start, end, end, 1)
    assert window(PASS) == (378, 386)                                      # 4 s avant de passer
    assert window(PASS, side(379.6, 382.5)) == (376.6, 386)                # 3 s avant le côte à côte qui y mène
    assert window(PASS, side(370, 383)) == (374, 386)                      # sans jamais dépasser 8 s
    assert window(PASS, side(368, 372)) == (378, 386)                      # un côte à côte d'avant, sans lien
    longer = event(21, "side_by_side", 368, 374, 370, 1)
    assert window(PASS, side(378, 383), longer) == (375, 386)              # le plus long n'est pas celui qui y mène
    assert window(PASS, event(9, "off_track", 383, 400)) == (378, 386)     # l'action reste montrée jusqu'au bout
    assert window(PASS, event(9, "off_track", 385, 400)) == (378, 386)
    battle = event(1, "battle", 100, 200, 150, 1, children=["e20"])
    assert window(battle, event(20, "side_by_side", 150, 156, 153, 1)) == (147, 159)
    assert window(event(1, "battle", 100, 200, 150, 1, details={"position_changes": 1})) == (144, 154)

    def battle_clip(*events):
        found = actions.actions({"events": [battle, event(20, "side_by_side", 150, 156, 153, 1), *events]})
        return actions.clip_window(next(m for m in found if m["type"] == "battle"))
    gain = event(3, "overtake", 156, 166, 162, 1, counted=True)
    lights = event(4, "start", 140, 190, 145, details={"places_first_lap": 1})
    assert battle_clip(gain, lights) == (147, 166)                         # la place gagnée peu après se voit aussi
    assert battle_clip(gain, lights, event(9, "off_track", 164, 170)) == (147, 159)
    avoided, passed = event(1, "avoidance", 200, 212, 204, 5), event(2, "overtake", 202, 214, 210, 5, counted=False, caused_by="e01")
    assert window(avoided, passed) == (201, 213.5)                         # 3 s avant l'ennui de l'autre
    assert window(event(2, "overtake", 160, 172, 168, 3, counted=False, my_reaction="reaction")) == (163, 172)
    start = event(1, "start", 95, 190, 100, details={"places_first_lap": 2})
    assert window(start) == (98, 125)
    gained = [event(i, "overtake", t - 8, t + 4, t, i, counted=True) for i, t in ((2, 103), (3, 108))]
    assert window(start, *gained) == (98, 112)                             # 4 s après la dernière place gagnée
    late = event(2, "overtake", 117, 129, 124.5, 2, counted=True)
    assert window(start, late) == (98, 127)
    assert window(event(1, "close_finish", 800, 815, 810, 2)) == (805, 814)


def test_batailles_avec_action_seulement():
    side = event(20, "side_by_side", 150, 156, 153, 1)
    follow = event(1, "battle", 100, 200, 150, 1)
    assert types([follow]) == []                                                          # de la pression, pas une action
    [m] = actions.actions({"events": [dict(follow, children=["e20"]), side]})
    assert (m["type"], m["from_s"], m["to_s"]) == ("battle", 145, 161)                    # l'extrait : le côte à côte
    assert types([dict(follow, details={"position_changes": 1})]) == [("battle", "e01")]
    # ma faute dans l'extrait : la bataille reste dans les pages d'analyse
    assert types([dict(follow, children=["e20"]), side, event(2, "incident", 155, 170, 158)]) == []


def test_dernier_tour_seulement_si_l_extrait_y_est():
    def shown(kind=None, start=0):
        e = event(1, "battle", 300, 811, 400, 1, tags=["last_lap"], children=["e20"] if kind else [])
        inside = [event(20, kind, start, start + 6, start + 3, 1)] if kind else []
        doc = {"events": [e, *inside], "race": {"finish_s": 810, "laps": 9, "ref_lap_s": LAP}, "laps": [{"n": 9, "start_s": 720, "end_s": 810}]}
        return [(m["peak_s"], m["lap"], m["tags"]) for m in actions.actions(doc)]
    assert shown("attack", 750) == [(753, 9, ["last_lap"])]          # sans côte à côte : mon attaque du dernier tour
    assert shown() == shown("defense", 750) == shown("attack", 500) == []   # il reste derrière moi : rien à voir à l'image
    assert shown("side_by_side", 350)[0][2] == []                    # le côte à côte montré est bien avant
    assert shown("side_by_side", 780) == [(783, 9, ["last_lap"])]


def test_ma_faute_qui_decoule_d_une_autre_ecarte_aussi_la_bataille():
    events = [event(1, "battle", 100, 200, 150, 1, children=["e20"]), event(20, "side_by_side", 150, 156, 153, 1),
              event(2, "mistake", 130, 141, 140), event(3, "incident", 158, 165, 162, caused_by="e02")]
    assert types(events) == []


def test_une_bataille_garde_son_meilleur_passage_loin_de_mon_depassement():
    events = [event(1, "battle", 100, 500, 110, 1, children=["e20"]), event(20, "side_by_side", 480, 486, 483, 1),
              event(2, "overtake", 102, 114, 110, 1, counted=True)]
    assert types(events) == [("overtake", "e02"), ("battle", "e01")]


def test_bataille_gagnee_dite_avec_le_depassement():
    events = [event(1, "battle", 100, 190, 150, 1, details={"position_changes": 1}),
              event(2, "battle", 195, 380, 300, 1, details={"position_changes": 1}), PASS]
    [m] = actions.actions({"events": events})
    assert m["id"] == "e07" and m["battle"]["start_s"] == 100   # deux batailles proches, une seule
    assert moments_view.highlight(m, None, LAP) == {"kind": "battle_laps", "value": 3}


@pytest.mark.parametrize("more, gap, expected", [
    ({}, None, None),
    ({}, 290, None),
    ({}, 410, {"kind": "irating", "value": 410}),
    ({"position_after": 4}, 410, {"kind": "places", "value": 2}),
    ({"position_after": 4, "tags": ["last_lap"]}, 410, {"kind": "last_lap", "value": None}),
])
def test_un_seul_petit_plus_le_plus_fort(more, gap, expected):
    [m] = actions.actions({"events": [{**PASS, **more}]})
    assert moments_view.highlight(m, gap, LAP) == expected


def test_cote_a_cote_avant_le_depassement():
    near, brief = event(20, "side_by_side", 372, 378.4, 375, 1), event(21, "side_by_side", 380, 381, 380, 1)
    old = event(22, "side_by_side", 200, 220, 210, 1)
    [m] = actions.actions({"events": [PASS, near, brief, old]})
    assert moments_view.highlight(m, None, LAP) == {"kind": "side_by_side", "value": 6.4}


@pytest.mark.parametrize("ahead, kind", [(True, "finish_ahead"), (False, "finish_behind")])
def test_arrivee_serree(ahead, kind):
    [m] = actions.actions({"events": [event(1, "close_finish", 800, 815, 810, 2, details={"gap_s": 0.08, "ahead": ahead})]})
    assert moments_view.highlight(m, None, LAP) == {"kind": kind, "value": 0.08}


def test_la_vue_toutes_courses_la_plus_recente_d_abord(root):
    view = json.loads(json.dumps(moments_view.build(root)))
    schema = json.loads((SCHEMAS_DIR / "moments-view.schema.json").read_text(encoding="utf-8"))
    errors = list(Draft202012Validator(schema).iter_errors(view))
    assert not errors, "\n".join(f"{list(e.absolute_path)} : {e.message}" for e in errors[:10])
    assert [m["id"] for m in view["moments"]] == ["recente/e01", "recente/e02", "ancienne/e07"]
    faster, first = view["moments"][:2]
    assert first["corner"] == {"id": "V4", "name": "V4"} and faster["corner"] is None
    assert first["video"] == {"path": "courses/recente/course_entiere.mp4", "start_s": 378.0, "end_s": 386.0, "peak_s": 382.0}
    assert faster["highlight"] == {"kind": "irating", "value": 410}


def test_le_vrai_nom_du_virage_quand_il_est_connu(tmp_path):
    write_race(tmp_path, "c", [PASS], "2026-12-19T21:00:00", corners=(("V1", "Druids"),))
    assert moments_view.build(tmp_path)["moments"][0]["corner"] == {"id": "V1", "name": "Druids"}


def test_une_video_qui_commence_juste_avant_les_feux_montre_le_depart(tmp_path):
    d = write_race(tmp_path, "c", [event(1, "start", 95, 190, 100, details={"places_first_lap": 2})], "2026-12-19T21:00:00")
    course = COURSE.load(d)
    course["videos"]["course_entiere"].update(video_debut_s=99.0, video_fin_s=125.0)
    COURSE.write(d, course)
    [m] = moments_view.build(tmp_path)["moments"]
    assert (m["video"]["start_s"], m["video"]["end_s"]) == (0, 26)
    assert m["start_s"] == 99                                              # le même instant que le début de la vidéo


def test_sans_video_sur_le_disque_pas_de_moment(tmp_path):
    d = write_race(tmp_path, "c", [PASS], "2026-12-19T21:00:00")
    assert len(moments_view.build(tmp_path)["moments"]) == 1
    (d / "course_entiere.mp4").unlink()
    assert moments_view.build(tmp_path)["moments"] == []


def test_l_etoile_survit_a_une_nouvelle_analyse(root):
    moments_view.set_favorite(root, {"id": "ancienne/e07", "favorite": True})
    moments_view.set_favorite(root, {"id": "ancienne/e07", "favorite": True})   # deux fois : une seule étoile
    doc = FAVORITES.load(root)
    Draft202012Validator(json.loads(FAVORITES.schema.read_text(encoding="utf-8"))).validate(doc)
    assert len(doc["favorites"]) == 1
    # la détection change : autre numéro, requalifié en esquive, instant décalé d'une seconde
    EVENTS.write(root / "courses" / "ancienne", {"events": [dict(PASS, id="e03", peak_s=383.0, counted=False, my_reaction="reaction")]})
    assert {m["id"]: m["favorite"] for m in moments_view.build(root)["moments"]} == {
        "ancienne/e03": True, "recente/e02": False, "recente/e01": False}
    moments_view.set_favorite(root, {"id": "ancienne/e03", "favorite": False})
    assert FAVORITES.load(root)["favorites"] == []


def test_l_etoile_suit_deux_voitures_passees_d_un_coup():
    """Un seul moment pour les deux depuis le 25/12 : l'étoile posée sur l'autre voiture ne se perd pas."""
    moment = {"race": "c", "id": "c/e02", "type": "overtake", "peak_s": 200.3, "opponent_car_idx": 2}
    star = {"race": "c", "type": "overtake", "peak_s": 200.0, "opponent_car_idx": 1}
    assert moments_view._starred([moment], [star]) == {"c/e02": star}
    assert moments_view._starred([{**moment, "peak_s": 203.0}], [star]) == {}
    assert moments_view._starred([{**moment, "type": "battle"}], [star]) == {}


def test_une_etoile_ne_sert_qu_a_un_moment(tmp_path):
    write_race(tmp_path, "c", [event(1, "battle", 700, 811, 808, 2, details={"position_changes": 1}),
                               event(2, "close_finish", 800, 815, 810, 2)], "2026-12-19T21:00:00")

    def starred():
        return [m["id"] for m in moments_view.build(tmp_path)["moments"] if m["favorite"]]

    moments_view.set_favorite(tmp_path, {"id": "c/e01", "favorite": True})
    assert starred() == ["c/e01"]
    moments_view.set_favorite(tmp_path, {"id": "c/e02", "favorite": True})
    assert sorted(starred()) == ["c/e01", "c/e02"]
    moments_view.set_favorite(tmp_path, {"id": "c/e02", "favorite": False})
    assert starred() == ["c/e01"]


def test_un_fichier_d_etoiles_illisible_n_est_jamais_ecrase(root):
    FAVORITES.path(root).write_text("{abîmé", encoding="utf-8")
    with pytest.raises(FormatError):
        moments_view.set_favorite(root, {"id": "ancienne/e07", "favorite": True})
    assert FAVORITES.path(root).read_text(encoding="utf-8") == "{abîmé"


def test_adresses_du_serveur(root):
    srv = server.make_server(root, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    def post(body):
        request = urllib.request.Request(f"{base}/api/moments/favorite", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request) as r:
            return json.load(r)

    try:
        assert post({"id": "ancienne/e07", "favorite": True}) == {"id": "ancienne/e07", "favorite": True}
        with urllib.request.urlopen(f"{base}/api/moments") as r:
            assert [m["id"] for m in json.load(r)["moments"] if m["favorite"]] == ["ancienne/e07"]
        with pytest.raises(urllib.error.HTTPError) as unknown:
            post({"id": "ancienne/e99", "favorite": True})
        assert unknown.value.code == 404
        with pytest.raises(urllib.error.HTTPError) as unclear:
            post({"id": "ancienne/e07"})
        assert unclear.value.code == 422
        FAVORITES.path(root).write_text("{", encoding="utf-8")
        with pytest.raises(urllib.error.HTTPError) as broken:
            urllib.request.urlopen(f"{base}/api/moments")
        assert broken.value.code == 503
    finally:
        srv.shutdown()
        srv.server_close()
