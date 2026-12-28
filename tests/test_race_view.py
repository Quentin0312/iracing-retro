"""Vue « Une course » de l'appli (iretro.race_view) et serveur local (iretro.server).

Sur la vraie course d'Oulton Park (tests/donnees/oulton_park) passée par la chaîne de données,
sans iRacing : la vue respecte son schéma (docs/schemas/race-view.schema.json, d'où viennent les
types de l'appli), et le serveur sert la liste, la vue et les vidéos, par morceaux.
"""
import gzip
import json
import shutil
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from iretro import actions, course_data, events, highlights, perf, race_view, reference, server, trace as tr
from iretro.formats import ANALYSE, COURSE, MOMENTS, SCHEMAS_DIR, TELEMETRY, write_json

DONNEES = Path(__file__).resolve().parent / "donnees" / "oulton_park"
RACE = "rf_1600_oulton_park8"


@pytest.fixture(scope="module")
def root(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("retro")
    d = root / "courses" / RACE
    d.mkdir(parents=True)
    shutil.copy(DONNEES / "trace.jsonl.gz", d / "trace.jsonl.gz")
    MOMENTS.write(d, highlights.filter_score(highlights.detect(tr.load(d / "trace.jsonl.gz")), 25))
    course_data.extraire(d, say=lambda *_: None)
    perf.analyser_dossier(d, root)
    events.build(d, say=lambda *_: None)   # étape des événements du lot, après l'analyse
    reference.analyse_folder(d)
    # Des vidéos factices : deux clips (dont un absent du disque) et la course entière.
    (d / "clips").mkdir()
    (d / "clips" / "c01.mp4").write_bytes(bytes(range(256)) * 40)
    (d / "course_entiere.mp4").write_bytes(b"\0" * 1000)
    course = COURSE.load(d)
    course["clips"][0].update(fichier=f"courses/{RACE}/clips/c01.mp4", video_debut_s=36.7)
    course["clips"][1].update(fichier=f"courses/{RACE}/clips/c02.mp4", video_debut_s=100.0)
    course["videos"]["course_entiere"] = {"fichier": f"courses/{RACE}/course_entiere.mp4", "video_debut_s": 30.0,
                                          "video_fin_s": 790.0, "camera": "Chase", "segments": []}
    COURSE.write(d, course)
    course_data.update_index(root / "courses")
    return root


@pytest.fixture(scope="module")
def view(root) -> dict:
    return json.loads(json.dumps(race_view.build(root / "courses" / RACE, root)))


def test_la_vue_respecte_son_schema(view):
    schema = json.loads((SCHEMAS_DIR / "race-view.schema.json").read_text(encoding="utf-8"))
    errors = list(Draft202012Validator(schema).iter_errors(view))
    assert not errors, "\n".join(f"{list(e.absolute_path)} : {e.message}" for e in errors[:10])


def test_en_tete_et_tours(view):
    assert (view["track"], view["grid"], view["finish"], view["starters"]) == ("Oulton Park Circuit", 3, 12, 12)
    laps = view["laps"]
    assert [lap["position"] for lap in laps] == [3, 3, 3, 2, 7, 7]
    # places gagnées ou perdues sur chaque tour, le premier par rapport à la grille
    assert [lap["places"] for lap in laps] == [0, 0, 0, 1, -5, 0]
    assert [lap["n"] for lap in laps if lap["best"]] == [3]
    # un meilleur secteur par secteur, toujours sur un tour propre (ils forment le tour théorique)
    for k in range(3):
        best = [lap for lap in laps if lap["best_sectors"][k]]
        assert len(best) == 1 and best[0]["clean"]


def test_moments_lus_dans_events_json(view):
    """Tous les événements de la course (pas seulement ceux du résumé), au vocabulaire d'events.json."""
    moments = {m["id"]: m for m in view["moments"]}
    assert len(moments) == 14 and not {"attack", "defense", "side_by_side"} & {m["kind"] for m in moments.values()}
    assert {m["kind"] for m in moments.values()} >= {"start", "battle", "overtake", "overtaken", "incident", "avoidance"}
    # tour 4 : la voiture passée pendant l'incident que j'évite se montre dans l'incident évité,
    # qui me fait gagner sa place
    assert moments["e07"]["part_of"] == "e08" and moments["e07"]["counted"] is False
    assert (moments["e08"]["position_before"], moments["e08"]["position_after"]) == (3, 2)
    # tour 5 : les pilotes qui me passent pendant mon incident en sont la conséquence
    assert [i for i, m in moments.items() if m["part_of"] == "e10"] == ["e09", "e11", "e12", "e13"]
    assert (moments["e10"]["position_before"], moments["e10"]["position_after"]) == (2, 7)
    assert moments["e10"]["time_lost_s"] > 5
    # le clip du résumé : l'événement e07 est le moment m07 de course.json
    assert moments["e01"]["clip"] == "c01"


def test_sans_events_json_pas_de_moments(tmp_path, root):
    d = tmp_path / "courses" / RACE
    shutil.copytree(root / "courses" / RACE, d)
    (d / "events.json").unlink()
    assert race_view.build(d, tmp_path)["moments"] == []


def test_timeline_ma_position_et_mes_ecarts(view):
    tl = view["timeline"]
    n = len(tl["position"])
    assert all(len(tl[k]) == n for k in ("lap", "ahead", "gap_ahead_s", "behind", "gap_behind_s"))
    assert all(len(v) == n for v in tl["cars"].values())
    at = lambda t: int(round((t - tl["start_s"]) / tl["step_s"]))  # noqa: E731
    # tour 4, juste après mon dépassement (P3 à P2), puis après mon incident du tour 5 (P7)
    assert tl["position"][at(395)] == 2 and tl["lap"][at(395)] == 4
    assert tl["position"][at(600)] == 7
    assert tl["gap_ahead_s"][at(395)] > 0 and tl["gap_behind_s"][at(395)] > 0
    assert all(p is None or 0 <= p < 1 for v in tl["cars"].values() for p in v)


def test_jusqu_au_feu_vert_ma_place_est_celle_de_la_grille():
    """Départ lancé sur deux files : mon voisin de file, 2e sur la grille, roule juste devant moi qui pars 1er."""
    t = [float(k) for k in range(8)]
    ahead_of = lambda m: [round(k * 0.01 + m, 4) for k in range(8)]  # noqa: E731
    positions = {"t": t, "voitures": {"1": {"distance": ahead_of(0.0)}, "2": {"distance": ahead_of(0.001)}, "3": {"distance": ahead_of(-0.01)}}}
    tl = race_view.timeline(positions, 1, 0.0, 7.0, None, 90.0, {}, green_s=4.0, grid={1: 1, 2: 2, 3: 3})
    assert tl["position"] == [1] * 5 + [2] * 3
    assert tl["ahead"] == [None] * 5 + [2] * 3 and tl["behind"] == [2] * 5 + [3] * 3
    assert tl["gap_behind_s"][:5] == [None] * 5 and tl["gap_ahead_s"][-1] > 0


def test_une_place_tenue_moins_de_trois_secondes_ne_se_montre_pas():
    """Ma place, mes voisins et leurs écarts attendent ensemble : tout l'écran dit la même place."""
    tl = {"step_s": 1.0, "position": [3, 3, 2, 3, 4, 4, 4, None, 5], "ahead": [1, 1, 7, 1, 8, 8, 8, None, 9],
          "gap_ahead_s": [.1, .2, .9, .3, .4, .4, .4, None, .5], "behind": [2, 2, 1, 2, 1, 1, 1, None, 1],
          "gap_behind_s": [.6, .7, .9, .6, .5, .5, .5, None, .5], "lap": [1] * 9,
          "ahead_position": [2, 2, 1, 2, 3, 3, 3, None, 4], "behind_position": [4, 4, 3, 4, 5, 5, 5, None, 6]}
    out = race_view.steady(tl)
    assert out["position"] == [3, 3, 3, 3, 4, 4, 4, None, 5]
    assert (out["ahead"][2], out["gap_ahead_s"][2], out["behind"][2], out["gap_behind_s"][2]) == (1, .2, 2, .7)
    assert (out["ahead_position"][2], out["behind_position"][2]) == (2, 4)
    assert out["ahead"][3:] == tl["ahead"][3:] and tl["position"][2] == 2


def test_contexte_de_chaque_tour(view):
    laps = {lap["n"]: lap for lap in view["laps"]}
    # spec, « Ce que les données permettent » : aux tours 2 et 3 la voiture devant est à moins de 1 s
    # tout le temps, celle de derrière 42 % du tour 2 ; le seul temps perdu au contact est au V1 du tour 2
    assert laps[2]["pressing"] and laps[3]["pressing"] and not laps[6]["pressing"]
    assert laps[2]["pressed_share"] == pytest.approx(0.42, abs=0.05) and not laps[2]["pressed"]
    assert [(n, [c["corner"] for c in lap["contested"]]) for n, lap in laps.items() if lap["contested"]] == [(2, ["V1"])]
    assert laps[2]["contested"][0]["close_car"] == "ahead"
    # tour 4 : l'incident évité explique le temps perdu au V2, ce n'est pas une défense
    assert laps[4]["contested"] == []
    # en un mot : l'attaque du V1 avant la pression ; ni la place gagnée en évitant un incident (tour 4)
    # ni celles perdues pendant le mien (tour 5) ne sont une attaque ou une défense
    assert [laps[n]["stance"] for n in sorted(laps)] == ["pressing", "attack", "pressing", None, None, None]


@pytest.mark.parametrize("fought, places, pressing, pressed, expected", [
    ([], 0, False, False, None),
    ([], 0, True, True, "pressing"),                       # celle que je mets avant celle que je subis
    ([], -1, False, True, "pressed"),
    (["defense"], 0, True, False, "defense"),              # une place s'est jouée : avant la pression
    (["attack", "defense"], -1, True, False, "defense"),   # les deux : la place perdue décide
    (["attack", "defense"], 0, False, False, "attack"),    # aucune place : le plus parlant d'abord
    (["attack"], -2, False, False, "attack"),              # places perdues autrement (mon erreur)
    (["defense"], None, False, False, "defense"),          # place inconnue
])
def test_un_tour_en_un_mot(fought, places, pressing, pressed, expected):
    assert race_view.stance({"places": places, "pressing": pressing, "pressed": pressed}, fought) == expected


def test_un_depassement_passe_avant_une_attaque_ou_une_defense_probable():
    def contexte(*found):
        laps = [{"n": 2, "places": 0}]
        race_view.events_context(laps, {"events": [{"lap": 2, **e} for e in found]}, {"V1", "V2"})
        return laps[0]["stance"]

    passed, lost = {"kind": "overtake", "counted": True, "peak_s": 95}, {"kind": "overtaken", "counted": True, "peak_s": 100}
    attack, defense = {"kind": "attack", "corner": "V1", "cost_s": 0.2}, {"kind": "defense", "corner": "V2", "cost_s": 0.3}
    assert contexte(attack, defense) == "defense"                 # la plus coûteuse
    assert contexte(attack, defense, passed) == "attack"          # un fait avant une probabilité
    # le dernier, à son instant fort : un dépassement subi est rangé plus tôt, son approche en fait partie
    assert contexte(lost, passed) == "defense" and contexte(lost, {**passed, "peak_s": 105}) == "attack"
    assert contexte({**passed, "counted": False}) is None         # voiture en perdition : rien d'attaqué
    assert contexte({"kind": "overtake"}) == "attack"             # events.json plus ancien, sans `counted`
    # une place reprise à la sortie des stands n'a pas d'autre événement
    assert contexte({"kind": "pit_exit", "details": {"exchange": "lost"}}) == "defense"
    assert contexte({"kind": "pit_exit", "details": {"exchange": None}}) is None


def test_virages_face_aux_pilotes_de_mon_niveau(view, root):
    corners = {c["id"]: c for c in view["corners"]}
    even_pace = {v["virage"]: v["ecart_a_rythme_egal_s"] for v in ANALYSE.read(root / "courses" / RACE)["comparaison"]["virages"]}
    # un seul calcul pour Une course et La semaine : l'écart à rythme égal de l'analyse
    assert len(corners) == 7 and {i: c["gap_s"] for i, c in corners.items()} == even_pace
    assert corners["V4"]["gap_s"] < 0   # le point fort de cette course (tests/test_oulton_park.py)
    assert all("my_median_s" in c for c in corners.values())


def test_vainqueur_et_meilleurs_tours(view):
    w = view["winner"]
    assert w["name"] == "Luka Novak" and len(w["laps"]) >= 6 and w["mean_lap_s"] < view["field"]["my_mean_lap_s"]
    # la bataille pour la tête : P2 au premier tour, la tête reprise au tour 4 et gardée
    assert [(lap["position"], lap["places"]) for lap in w["laps"]] == [(2, -1), (1, 1), (2, -1), (1, 1), (1, 0), (1, 0), (1, 0)]
    assert [lap["stance"] for lap in w["laps"]] == ["defense", "pressed", "defense", "attack", None, None, None]
    assert view["field"]["my_best_rank"] == 6 and view["field"]["cars"] == 12
    assert view["field"]["my_theoretical_lap_s"] == pytest.approx(31.343 + 39.972 + 33.356)   # mes meilleurs secteurs
    assert view["field"]["won"] is False


@pytest.mark.parametrize("stopped", ["vainqueur", "rival"])
def test_une_place_perdue_au_stand_n_a_pas_ete_defendue(tmp_path, root, stopped):
    d = tmp_path / "courses" / RACE
    shutil.copytree(root / "courses" / RACE, d)
    course = COURSE.load(d)
    first = race_view.class_ranking(course)[0]
    leader = next(v for v in course["voitures"] if any(lap["n"] == 3 and lap["position"] == 1 for lap in v["tours"]))
    (first if stopped == "vainqueur" else leader)["tours"][2]["stand"] = True
    COURSE.write(d, course)
    laps = race_view.build(d, tmp_path)["winner"]["laps"]
    assert [lap["n"] for lap in laps if lap["pit"]] == ([3] if stopped == "vainqueur" else [])
    assert laps[2]["places"] == -1 and laps[2]["stance"] == "pressing"   # une voiture devant à moins de 1 s, 75 % du tour


def test_tour_theorique_tu_si_tous_mes_meilleurs_secteurs_sont_du_meme_tour():
    car = {"resume": {"tour_theorique_s": 104.5}}
    assert race_view.theoretical_lap(car, [{"best_sectors": [True, False]}, {"best_sectors": [False, True]}]) == 104.5
    assert race_view.theoretical_lap(car, [{"best_sectors": []}, {"best_sectors": [True, True]}]) is None
    assert race_view.theoretical_lap({}, []) is None


def test_classement_inconnu_ne_dit_pas_que_j_ai_gagne(tmp_path, root):
    """Sans place à l'arrivée, pas de vainqueur, mais ``won`` le dit : null, pas « j'ai gagné »."""
    d = tmp_path / "courses" / RACE
    shutil.copytree(root / "courses" / RACE, d)
    course = COURSE.load(d)
    for v in course["voitures"]:
        for k in (*race_view.OFFICIAL_KEYS, "arrivee"):
            v.pop(k, None)
    COURSE.write(d, course)
    v = race_view.build(d, tmp_path)
    assert v["winner"] is None and v["field"]["won"] is None



def test_sans_analyse(tmp_path, root):
    d = tmp_path / "courses" / RACE
    shutil.copytree(root / "courses" / RACE, d)
    (d / "analyse.json").unlink()
    v = race_view.build(d, tmp_path)
    assert v["corners"] == [] and all(lap["contested"] == [] for lap in v["laps"])


def test_contexte_lu_dans_events_json(tmp_path, root):
    """La page ne détecte rien : sans events.json, ni pression ni attaque ou défense (inconnues)."""
    d = tmp_path / "courses" / RACE
    shutil.copytree(root / "courses" / RACE, d)
    (d / "events.json").unlink()
    v = race_view.build(d, tmp_path)
    assert all(lap["contested"] == [] and not lap["pressing"] and not lap["pressed"]
               and lap["pressing_share"] is None for lap in v["laps"])


def test_videos_presentes_seulement(view):
    assert [c["id"] for c in view["videos"]["summary"]] == ["c01"]  # c02 n'est pas sur le disque
    assert view["videos"]["summary"][0]["video_start_s"] == 36.7
    assert view["videos"]["full"] == [{"path": f"courses/{RACE}/course_entiere.mp4", "video_start_s": 30.0, "video_end_s": 790.0}]


def test_sans_carte_ni_positions(tmp_path, root):
    d = tmp_path / "courses" / RACE
    shutil.copytree(root / "courses" / RACE, d)
    (d / "positions.json.gz").unlink()
    v = race_view.build(d, tmp_path)
    assert v["map"] is None and v["timeline"]["position"] == [] and v["laps"]


# ---------------------------------------------------------------- serveur

@pytest.fixture(scope="module")
def base(root, tmp_path_factory):
    dist = tmp_path_factory.mktemp("dist")
    (dist / "index.html").write_text("<!doctype html><title>appli</title>", encoding="utf-8")
    srv = server.make_server(root, 0, dist)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def get(url, headers=None):
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=10) as r:
        return r.status, dict(r.headers), r.read()


def status_of(url):
    try:
        return get(url)[0]
    except urllib.error.HTTPError as e:
        return e.code


def test_serveur_liste_et_vue(base):
    status, _, body = get(f"{base}/api/races")
    assert status == 200 and [c["id"] for c in json.loads(body)["courses"]] == [RACE]
    status, headers, body = get(f"{base}/api/races/{RACE}", {"Accept-Encoding": "gzip"})
    assert headers["Content-Encoding"] == "gzip"
    assert json.loads(gzip.decompress(body))["format"] == "iretro.race-view"
    _, headers, body = get(f"{base}/api/races/{RACE}")
    assert "Content-Encoding" not in headers and json.loads(body)["id"] == RACE


def test_serveur_ouvre_une_course_quel_que_soit_son_nom(root, base):
    """La course porte le nom de son fichier de replay, que l'on peut renommer comme on veut."""
    name = "spa & côte d'azur (2) 100%"
    shutil.copytree(root / "courses" / RACE, root / "courses" / name)
    try:
        assert status_of(f"{base}/api/races/{urllib.parse.quote(name)}") == 200
    finally:
        shutil.rmtree(root / "courses" / name)


def test_serveur_refuse_ce_qui_n_existe_pas(base):
    assert status_of(f"{base}/api/races/inconnue") == 404
    assert status_of(f"{base}/api/races/..%2F..") == 404
    assert status_of(f"{base}/api/races/..") == 404 and status_of(f"{base}/api/races/") == 404
    assert status_of(f"{base}/api/races/{RACE}%2Fclips") == 404
    assert status_of(f"{base}/media/courses/{RACE}/course.json") == 404  # pas une vidéo
    assert status_of(f"{base}/media/..%2F..%2Fetc%2Fpasswd.mp4") == 404  # hors de iRacingRetro/
    assert status_of(f"{base}/api/autre") == 404


def test_serveur_video_par_morceaux(base):
    url = f"{base}/media/courses/{RACE}/clips/c01.mp4"
    status, headers, body = get(url, {"Range": "bytes=100-199"})
    assert status == 206 and headers["Content-Range"] == "bytes 100-199/10240" and body == bytes(range(100, 200))
    status, headers, body = get(url)
    assert status == 200 and headers["Accept-Ranges"] == "bytes" and len(body) == 10240
    _, _, tail = get(url, {"Range": "bytes=-16"})
    assert tail == bytes(range(240, 256))


def test_serveur_interface(base):
    status, headers, body = get(f"{base}/")
    assert status == 200 and b"appli" in body and headers["Content-Type"].startswith("text/html")


def test_serveur_vue_refaite_apres_extraction(root, base):
    d = root / "courses" / RACE
    course = COURSE.load(d)
    before = json.loads(get(f"{base}/api/races/{RACE}")[2])["starters"]
    course["plateau"]["partants"] = before + 1
    write_json(d / "course.json", course)
    try:
        assert json.loads(get(f"{base}/api/races/{RACE}")[2])["starters"] == before + 1
    finally:
        course["plateau"]["partants"] = before
        write_json(d / "course.json", course)


def test_consequences_suivies_jusqu_a_la_cause():
    """Une place perdue pendant l'incident qui suit mon choc appartient au choc : places et temps perdus
    comptés dans la cause montrée (formats.events.shown_events, commun aux pages)."""
    from iretro.formats.events import shown_events
    ev = lambda i, kind, t, before, after, cause=None, lost=None: {  # noqa: E731
        "id": i, "kind": kind, "start_s": t - 2, "peak_s": t, "end_s": t + 5, "position_before": before,
        "position_after": after, "caused_by": cause, "details": {"time_lost_s": lost} if lost else {}}
    doc = {"events": [ev("e1", "incident", 100, 6, 6, lost=0.8), ev("e2", "incident", 120, 6, None, "e1", 12.4),
                      ev("e3", "overtaken", 122, 6, 7, "e2"), ev("e4", "overtaken", 123, 7, 8, "e2"),
                      ev("e5", "side_by_side", 50, 6, 6)]}
    shown = {e["id"]: e for e in shown_events(doc)}
    assert "e5" not in shown and doc["events"][0]["position_after"] == 6   # le document lu n'est pas modifié
    assert [shown[i]["part_of"] for i in ("e1", "e2", "e3", "e4")] == [None, "e1", "e1", "e1"]
    assert (shown["e1"]["position_before"], shown["e1"]["position_after"], shown["e1"]["time_lost_s"]) == (6, 8, 13.2)


def test_les_moments_forts_sont_courts_dans_l_ordre_et_montrent_chaque_action(view):
    ranges = view["videos"]["highlights"]
    race = view["race"]
    assert all(a["end_s"] < b["start_s"] for a, b in zip(ranges, ranges[1:]))
    assert all(r["start_s"] < r["end_s"] for r in ranges)
    # Bien moins que la course : les longues batailles n'y sont qu'à leur plus fort.
    assert sum(r["end_s"] - r["start_s"] for r in ranges) < 0.4 * (race["end_s"] - race["start_s"])
    # Tout ce que la page montre seul y est, à son instant fort, sauf une bataille où il ne se passe rien.
    for moment in view["moments"]:
        if moment["part_of"] is None and moment["kind"] != "battle":
            assert any(r["start_s"] <= moment["peak_s"] <= r["end_s"] for r in ranges), moment["id"]


def test_l_action_arrive_vite_dans_la_video(view):
    """Chaque moment se lance quelques secondes avant son instant fort, pas 8 ; les moments forts aussi."""
    starts = {m["id"]: m for m in view["moments"] if m["kind"] != "battle"}
    for m in starts.values():
        assert 0 < m["peak_s"] - m["play_from_s"] <= 8, m["id"]
    # mes fautes et les dépassements que je subis : la même avance qu'un dépassement
    assert all(m["peak_s"] - m["play_from_s"] <= actions.PASS_LEAD_S + 0.01
               for m in starts.values() if m["kind"] in ("incident", "overtaken") and m["my_reaction"] != "contact")
    # les moments forts commencent au même endroit qu'un clic sur leur premier moment
    assert {r["start_s"] for r in view["videos"]["highlights"]} <= {m["play_from_s"] for m in view["moments"]}


def test_un_contact_se_montre_avant_le_choc():
    """Course du 24/12 : percuté 4 s avant de perdre ma vitesse, l'instant fort. Un clic lançait la vidéo après."""
    hit = {"id": "e1", "kind": "incident", "start_s": 550.4, "peak_s": 556.4, "end_s": 568.0, "tags": ["probable_contact"]}
    alone = {**hit, "id": "e2", "start_s": 650.4, "peak_s": 656.4, "end_s": 668.0, "tags": ["lost_control"]}
    course = {"moments": [{"event_id": "e1", "start_s": 547.8, "end_s": 568.0}, {"event_id": "e2", "start_s": 640.0, "end_s": 668.0}]}
    events_doc = {"events": [hit, alone]}
    assert race_view.clips(events_doc)["e1"][0] == 550.4
    assert race_view.clips(events_doc, course)["e1"] == (547.8, 568.0)      # choc en chaîne : filmé plus tôt
    assert race_view.clips(events_doc, course)["e2"][0] == 652.4            # faute seule : l'action arrive vite
    assert [r["start_s"] for r in race_view.highlights(events_doc, course)] == [547.8, 652.4]
    assert race_view.moments(events_doc, course)[0]["play_from_s"] == 547.8
    # événements refaits depuis avec d'autres id : e1 filmait autre chose
    assert race_view.clips(events_doc, {"moments": [{"event_id": "e1", "start_s": 300.0, "end_s": 320.0}]})["e1"][0] == 550.4


def test_sans_evenement_pas_de_moment_fort():
    assert race_view.highlights(None) == []


def test_seule_une_sortie_en_evitant_allonge_l_extrait_de_sa_cause():
    def ev(n, kind, start, caused_by=None):
        return {"id": n, "kind": kind, "start_s": start, "end_s": start + 8, "peak_s": start + 4, "caused_by": caused_by,
                "counted": False, "my_reaction": "reaction", "tags": [], "details": {}}
    def end(kind, start):
        return race_view.clips({"events": [ev("e1", kind, 100), ev("e2", "off_track", start, "e1")]})["e1"][1]
    assert end("overtake", 103) == 111
    assert end("incident", 200) == 108      # une faute bien après mon choc : rien à voir entre les deux


def test_la_vue_me_compare_a_un_pilote_plus_rapide(view):
    ref = view["reference"]
    assert ref["gap_s"] > 0 and ref["my_lap"] in {lap["n"] for lap in view["laps"] if lap["best"]}
    assert [c["id"] for c in ref["corners"]] == [c["id"] for c in view["corners"]]
    known = [c for c in ref["corners"] if c["loss_s"] is not None]
    assert known and all(abs(c["entry_loss_s"] + c["exit_loss_s"] - c["loss_s"]) < 0.0015 for c in known)
    assert any(c["me"]["brake_m"] and c["ref"]["brake_m"] for c in known)


def test_pas_de_comparaison_sans_pilote_plus_rapide_ni_avec_un_vieux_fichier():
    corner = {"id": "V1", "name": "V1", "start_pct": 0.1, "apex_pct": 0.2, "end_pct": 0.3, "loss_s": 0.1}
    doc = {"reference": {"kind": "driver", "name": "Keller", "gap_s": 1.0}, "corners": [corner]}
    assert race_view.reference(doc)["corners"][0]["me"] == {"brake_m": None, "min_speed_kmh": None, "exit_speed_kmh": None, "braking_known": False, "phases": None}
    assert race_view.reference(None) is None
    assert race_view.reference({**doc, "reference": {"kind": "my_best_lap"}}) is None
    assert race_view.reference({**doc, "corners": [{**corner, "apex_pct": None}]}) is None   # version 1.0 relue


def test_mes_gestes_viennent_de_ma_telemetrie_et_de_moi_seul():
    corner = {"id": "V1", "name": "V1", "start_pct": 0.1, "apex_pct": 0.2, "end_pct": 0.3, "loss_s": 0.1,
              "speed": {"from_m": -100.0, "step_m": 5.0, "my_kmh": [150.0], "ref_kmh": [151.0]}}
    usual = {"passes": 5, "brake_m": 105.0, "turn_in_m": 60.0, "release_m": 30.0, "throttle_m": 25.0, "first_drop_m": None, "full_throttle_m": -20.0}

    def pilotage(apex):
        return {"segmentation": {"corners": [{"id": "V1", "apex_pct": apex}]}, "corners": [{"corner": "V1", "usual": usual}]}
    gap = {"reference": {"kind": "driver"}, "corners": [corner]}
    shown = race_view.reference(gap, pilotage=pilotage(0.2))["corners"][0]
    assert shown["me"]["phases"] == {k: v for k, v in usual.items() if k != "passes"}
    assert "phases" not in shown["ref"] and shown["speed"] == corner["speed"]
    # le circuit a été redécoupé depuis : ces mètres se comptaient depuis un autre point
    assert race_view.reference(gap, pilotage=pilotage(0.25))["corners"][0]["me"]["phases"] is None


def test_la_comparaison_garde_mes_noms_de_virages_et_dit_si_le_freinage_est_mesure():
    corner = {"id": "V3", "name": "Épingle", "start_pct": 0.1, "apex_pct": 0.2, "end_pct": 0.3, "loss_s": 0.1,
              "my_brake_m": None, "my_brakings": 0, "ref_brake_m": None, "ref_brakings": None}
    shown = race_view.reference({"reference": {"kind": "driver"}, "corners": [corner]})["corners"][0]
    assert shown["name"] == "Épingle"
    assert (shown["me"]["braking_known"], shown["ref"]["braking_known"]) == (True, False)


def test_la_comparaison_nomme_ses_virages_comme_la_page():
    gap = {"reference": {"kind": "driver"}, "corners": [{"id": "V3", "name": "V3", "start_pct": 0.47, "apex_pct": 0.5129, "end_pct": 0.6, "loss_s": 0.1}]}

    def name(page: dict) -> str:
        return race_view.reference(gap, {"id": 403}, shown=[{"id": "V3", **page}])["corners"][0]["name"]
    assert name({"name": "V3", "apex_pct": 0.5129}) == "V3"                  # la page n'a pas de nom sûr : la comparaison non plus
    assert name({"name": "Interwetten", "apex_pct": 0.3259}) == "Rauch"      # comparaison faite avant un nouveau découpage


def test_mes_incidents_apres_un_abandon(tmp_path):
    """Red Bull Ring, 24/12 : sorti avant la fin, mon arrivée est inconnue et l'en-tête perdait mes incidents."""
    TELEMETRY.write(tmp_path, {"channels": {"t": [10.0, 300.0, 500.0], "incident_count": [0, 4, 6]}})
    assert race_view.my_incidents({}, tmp_path, 501.0) == 6         # à une seconde près, le même instant
    assert race_view.my_incidents({}, tmp_path, 900.0) is None      # enregistrement arrêté avant la fin
    assert race_view.my_incidents({}, tmp_path, None) is None
    assert race_view.my_incidents({"incidents": 2}, tmp_path, 500.0) == 2


def test_la_fin_de_ma_course():
    def end(distance, surface, flag=None, mine=None):
        positions = {"t": [10.0, 400.0, 900.0], "voitures": {"7": {"distance": distance, "surface": surface}}}
        return race_view.my_race_end_s({"damier_s": flag}, {"damier_s": mine}, positions, 7)
    assert end([0.1, 4.2, 9.0], [3, 3, 3], flag=800.0, mine=820.0) == 820.0     # arrivé
    assert end([0.1, 4.2, 4.2], [3, 3, 3], flag=800.0) == 800.0                 # arrêté en piste jusqu'au damier
    assert end([0.1, 4.2, None], [3, 3, -1], flag=800.0) == 400.0               # parti
    assert end([0.1, 4.2, 4.2], [3, 3, 1], flag=800.0) == 400.0                 # garé à mon stand
    assert end([0.1, 4.2, 4.2], [3, 3, 1]) == 400.0
    assert end([0.1, 4.2, 9.0], [3, 3, 3]) == 900.0                             # parti en roulant : le replay s'arrête là
    assert race_view.my_race_end_s({}, {}, {}, 7) is None
