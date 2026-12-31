"""Mon meilleur tour vu de près (iretro.driven_lap) : pédales et rapports, trajectoire, bords de la piste, et la vue qui les sert.

Le circuit de ces tests est un cercle : la place exacte de la voiture et celle des bords s'y calculent à la main.
"""
import gzip
import json
import shutil
import subprocess

import numpy as np
import pytest
from jsonschema import Draft202012Validator

from iretro import driven_lap as dl
from iretro import perf, race_view, telemetrie
from iretro.driven_lap.__main__ import main as cli
from iretro.driven_lap.agreement import agreement, of_race, told
from iretro.driven_lap.edges import HALF_CAR_M
from iretro.driven_lap.photo import main as photo_cli
from iretro.formats import (COURSE, DRIVEN_LAP, DRIVING, SEEN_LAPS, TELEMETRY, TRACK_EDGES, TRACK_PHOTO, circuit_folder, read_session)
from iretro.formats.telemetrie import TECHNIQUES
from iretro.lot import paths, process, progress, steps
from iretro.media import media_file
from iretro.telemetrie import synthetique
from iretro.track_frame import EARTH_M, FLATTENING, origin, plane

HERE = (53.18, -2.61)                       # le point qu'iRacing donnerait comme celui du circuit
RADIUS_M = 500.0
LENGTH_M = 2 * np.pi * RADIUS_M
ASPHALT, GRASS = 1, 15
ON_TRACK, OFF_TRACK = 3, 0
SESSION = {"WeekendInfo": {"TrackLatitude": f"{HERE[0]:.6f} m", "TrackLongitude": f"{HERE[1]:.6f} m"}}


def on_circle(pct, outside_m=0.0):
    """Est et nord d'un point du circuit : on part de l'est et on tourne à gauche ; `outside_m` : vers la droite du pilote."""
    angle, r = 2 * np.pi * np.asarray(pct, float), RADIUS_M + np.asarray(outside_m, float)
    return r * np.cos(angle), r * np.sin(angle)


def lat_lon(x, y):
    """L'inverse de `track_frame.plane`."""
    at = np.radians(HERE[0])
    w = np.sqrt(1 - FLATTENING * np.sin(at) ** 2)
    return HERE[0] + np.degrees(np.asarray(y) * w ** 3 / (EARTH_M * (1 - FLATTENING))), HERE[1] + np.degrees(np.asarray(x) * w / (EARTH_M * np.cos(at)))


def lap_channels(n, outside_m, road_m=5.0, speed=50.0, hz=20.0):
    """Les voies d'un tour à vitesse constante. `outside_m(pct)` : où je roule en largeur ; la route s'arrête à `road_m` du milieu."""
    count = round(LENGTH_M / speed * hz)
    pct = np.arange(count) / count
    side = np.broadcast_to(outside_m(pct), pct.shape)
    lat, lon = lat_lon(*on_circle(pct, side))
    road = np.abs(side) <= road_m
    return {"t": ((n - 1) * LENGTH_M / speed + np.arange(count) / hz).tolist(), "lap": [n] * count, "lap_pct": pct.tolist(),
            "speed_kmh": [speed * 3.6] * count, "lat": lat.tolist(), "lon": lon.tolist(), "on_pit_road": [0] * count,
            "track_surface": [ON_TRACK] * count, "surface_material": np.where(road, ASPHALT, GRASS).tolist()}


def joined(laps):
    return {name: sum((lap[name] for lap in laps), []) for name in laps[0]}


# ---------------------------------------------------------------- le repère

def test_repere_du_circuit():
    assert origin(SESSION) == HERE
    assert origin({"WeekendInfo": {"TrackLatitude": "-34.7 m"}}) is None and origin({}) is None
    x, y = plane(np.array([HERE[0], HERE[0] + 0.01]), np.array([HERE[1] + 0.01, HERE[1]]), HERE).T
    assert (x[0], y[0]) == pytest.approx((668.9, 0), abs=1), "x vers l'est"
    assert (x[1], y[1]) == pytest.approx((0, 1112.8), abs=1), "y vers le nord"


# ---------------------------------------------------------------- pédales et boîte

def at_60hz(*steps_):
    """(durée, valeur de début, valeur de fin) mis bout à bout, 60 fois par seconde."""
    out = np.concatenate([np.linspace(a, b, round(60 * s), endpoint=False) for s, a, b in steps_])
    return (np.arange(len(out)) / 60).tolist(), out.tolist()


def starts(found, t):
    return [(kind, round(t[a], 1)) for kind, a, _ in found]


def test_un_virage_en_quatre_phases():
    """Je lâche l'accélérateur, je freine droit, je relâche le frein en tournant, je roule sur l'élan, je remets les gaz."""
    t, throttle = at_60hz((2, 1, 1), (.2, 1, 0), (3.8, 0, 0), (1, 0, 1), (2, 1, 1))
    techniques = [{"kind": "straight_braking", "start_s": 2.4, "end_s": 3.6}, {"kind": "trail_braking", "start_s": 3.6, "end_s": 5.0},
                  {"kind": "clean_throttle", "start_s": 6.0, "end_s": 7.0}]
    found = dl.phases(t, throttle, techniques)
    assert starts(found, t) == [("throttle", 0.0), ("off_throttle", 2.0), ("braking", 2.4), ("trail_braking", 3.6), ("off_throttle", 5.0), ("throttle", 6.0)]
    assert all(b == a + 1 for (_, _, a), (_, b, _) in zip(found, found[1:])) and (found[0][1], found[-1][2]) == (0, len(t) - 1), "sans trou"


def test_un_pied_qui_tremble_ou_un_coup_de_gaz_ne_font_pas_une_phase():
    t, trembling = at_60hz((1, 1, 1), (.3, 1, .9), (.3, .9, 1), (1, 1, 1))
    assert starts(dl.phases(t, trembling, []), t) == [("throttle", 0.0)]
    t, blip = at_60hz((1, 0, 0), (.04, 0, 1), (.04, 1, 0), (1, 0, 0))       # en rétrogradant
    assert starts(dl.phases(t, blip, []), t) == [("off_throttle", 0.0)]
    t, eased = at_60hz((1, 1, 1), (.5, 1, .6), (1, .6, .6), (.5, .6, 1), (1, 1, 1))     # à moitié lâché : c'est lâcher
    assert [kind for kind, *_ in dl.phases(t, eased, [])] == ["throttle", "off_throttle", "throttle"]


def test_accelerateur_inconnu():
    t, throttle = at_60hz((1, 1, 1), (1, 1, 1))
    assert dl.phases(t, None, []) == [(None, 0, len(t) - 1)]
    assert [kind for kind, *_ in dl.phases(t, [None] * 60 + throttle[60:], [])] == [None, "throttle"]


def test_le_point_mort_compte_avec_le_rapport_d_avant():
    t = [i / 60 for i in range(120)]
    assert dl.gears(t, [4] * 50 + [0] * 10 + [3] * 60) == [(4, 0, 59), (3, 60, 119)]
    assert dl.gears(t, [0] * 5 + [2] * 115) == [(2, 0, 119)] and dl.gears(t, [0] * 120) == []


# ---------------------------------------------------------------- le tour sur le circuit

def test_le_tour_est_a_sa_place_sur_le_circuit():
    ch = joined([lap_channels(n, lambda p: 2.0) for n in (1, 2, 3)])
    n = len(ch["t"])
    ch.update(throttle=[1.0] * n, brake=[0.0] * n, steering_deg=[-3.0] * n, gear=[3 if p < .5 else 4 for p in ch["lap_pct"]])
    start = LENGTH_M / 50
    techniques = [{"kind": "lift", "corner": 1, "lap": 2, "start_s": start + 10, "end_s": start + 12, "measures": {}},
                  {"kind": "lift", "corner": 1, "lap": 3, "start_s": 2 * start + 10, "end_s": 2 * start + 12, "measures": {}}]
    lap = dl.driven_lap(ch, LENGTH_M, {"n": 2, "debut_s": start, "fin_s": 2 * start}, techniques, HERE)
    along = np.arange(len(lap["x_m"])) * dl.STEP_M / LENGTH_M
    x, y = on_circle(along, 2.0)
    assert np.hypot(np.array(lap["x_m"]) - x, np.array(lap["y_m"]) - y).max() < 0.05
    assert lap["time_s"] == pytest.approx(start, abs=1e-3) and lap["t_s"][100] == pytest.approx(4.0, abs=0.02)
    assert [(g["gear"], g["from_m"], g["to_m"]) for g in lap["gears"]] == [
        (3, 0.0, pytest.approx(LENGTH_M / 2, abs=3)), (4, pytest.approx(LENGTH_M / 2, abs=3), pytest.approx(LENGTH_M, abs=.1))]
    assert [(m["from_m"], m["to_m"]) for m in lap["techniques"]] == [(pytest.approx(500, abs=1), pytest.approx(600, abs=1))], "celle du tour 2 seule"
    assert lap["phases"][0]["from_m"] == 0 and lap["phases"][-1]["to_m"] == pytest.approx(LENGTH_M, abs=.1)
    # les mêmes places données en mètres (ce que rend la lecture d'un replay) : le même tour
    east, north = plane(np.array(ch["lat"]), np.array(ch["lon"]), HERE).T
    metres = {**{k: v for k, v in ch.items() if k not in ("lat", "lon", "brake")}, "x_m": east.tolist(), "y_m": north.tolist()}
    other = dl.driven_lap(metres, LENGTH_M, {"n": 2, "debut_s": start, "fin_s": 2 * start}, [])
    assert other["x_m"] == lap["x_m"] and other["brake"] is None, "ce qui n'est pas connu est dit inconnu"
    # le temps officiel d'iRacing, comme partout dans l'appli : `t_s` finit dessus
    official = dl.driven_lap(ch, LENGTH_M, {"n": 2, "debut_s": start, "fin_s": 2 * start, "temps_officiel_s": start * 1.01}, [], HERE)
    assert official["time_s"] == pytest.approx(start * 1.01, abs=1e-3) and official["t_s"][-1] == pytest.approx(lap["t_s"][-1] * 1.01, abs=2e-3)


# ---------------------------------------------------------------- les bords

def from_centre(points):
    """La distance au milieu de la piste de chaque point d'un bord : positive vers la droite du pilote (l'extérieur du cercle)."""
    return np.hypot(*np.array(points).T) - RADIUS_M


def test_bords_mesures_la_ou_je_les_touche():
    """Sur la première moitié du tour, je mords sur la ligne droite, à 5 m du milieu ; ailleurs, je n'y vais jamais."""
    half = lambda p: p < .5     # noqa: E731
    offsets = [lambda p: 0.0, lambda p: np.where(half(p), 4.8, 1.0), lambda p: np.where(half(p), 5.2, 1.5), lambda p: np.where(half(p), 5.4, 2.0),
               lambda p: np.where(half(p), 4.6, 0.5), lambda p: -1.0, lambda p: -2.0, lambda p: -1.5, lambda p: 0.0]
    found = dl.measure_edges([joined([lap_channels(n + 1, f) for n, f in enumerate(offsets)])], LENGTH_M, HERE)
    n = len(found["left"])
    assert n * found["step_m"] == pytest.approx(LENGTH_M) and all(len(found[k]) == n for k in ("right", "left_line", "right_line"))
    line = np.array(found["right_line"])
    assert line[10:n // 2 - 10].all() and not line[n // 2 + 10:n - 10].any() and not any(found["left_line"])
    right, left = from_centre(found["right"]), from_centre(found["left"])
    assert right[20:n // 2 - 20] == pytest.approx(5.2, abs=.1), "là où le revêtement change"
    assert np.all((right[n // 2 + 20:n - 20] > 1.9 + HALF_CAR_M - .4) & (right[n // 2 + 20:n - 20] < 2.1 + HALF_CAR_M)), "jusqu'où je roule d'habitude"
    assert np.all((left < -1.5 - HALF_CAR_M + .1) & (left > -2.1 - HALF_CAR_M))


@pytest.mark.parametrize("late", (-1, 1))
def test_un_tour_dont_le_numero_change_a_cote_de_la_ligne(late):
    """iRacing change parfois le numéro du tour une image avant ou après l'avancement : le tour compte quand même."""
    ch = joined([lap_channels(n, lambda p: 0.0) for n in (1, 2, 3)])
    ch["lap"] = np.roll(ch["lap"], late).tolist()
    middle = {name: values[len(values) // 6:-len(values) // 6] for name, values in ch.items()}     # un seul tour entier, le deuxième
    found = dl.measure_edges([middle], LENGTH_M, HERE)
    assert from_centre(found["right"]) == pytest.approx(HALF_CAR_M, abs=.1)


def test_pas_de_bords_sans_tour_entier():
    ch = lap_channels(1, lambda p: 0.0)
    assert dl.measure_edges([{k: v[:len(v) // 2] for k, v in ch.items()}], LENGTH_M, HERE) is None


# ---------------------------------------------------------------- une course, de la télémétrie à la vue

def course_with_positions(folder):
    """Donne à la course synthétique ce que son .ibt n'a pas : ma place sur la Terre, le revêtement, l'origine du circuit."""
    doc = TELEMETRY.load(folder)
    ch = doc["channels"]
    pct = np.array(ch["lap_pct"], float)
    lat, lon = lat_lon(*on_circle(pct))
    ch.update(lat=lat.tolist(), lon=lon.tolist(), surface_material=[ASPHALT] * len(pct))
    TELEMETRY.write(folder, doc)
    course = COURSE.load(folder)
    mine = next(car for car in course["voitures"] if car["car_idx"] == course["pilote"]["car_idx"])
    mine["resume"]["meilleur_tour_n"] = min((lap for lap in mine["tours"] if lap["propre"]), key=lambda lap: lap["temps_s"])["n"]
    COURSE.write(folder, course)
    with gzip.open(folder / "trace.jsonl.gz", "wt", encoding="utf-8") as f:
        f.write(json.dumps({"type": "header", "format": "iretro.trace", "version": "1.0", "session": SESSION}) + "\n")


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    root = tmp_path_factory.mktemp("tour")
    folder = synthetique.ecrire(root)["dossier"]
    perf.analyser_dossier(folder)
    telemetrie.analyser_dossier(folder, dossier_ibt=root / "telemetry")
    course_with_positions(folder)
    return folder


@pytest.fixture
def race(made, tmp_path):
    folder = tmp_path / "courses" / "c"
    shutil.copytree(made, folder)
    return folder


def valid(fmt, doc):
    errors = list(Draft202012Validator(json.loads(fmt.schema.read_text(encoding="utf-8"))).iter_errors(doc))
    assert not errors, [f"{list(e.absolute_path)} : {e.message[:150]}" for e in errors[:5]]


def test_mon_meilleur_tour_et_les_bords_ecrits(race):
    root = race.parent.parent
    assert not dl.is_up_to_date(race) and cli([str(race)]) == 0 and dl.is_up_to_date(race)
    doc, best = DRIVEN_LAP.load(race), COURSE.load(race)["voitures"][3]
    valid(DRIVEN_LAP, doc)
    (lap,) = doc["laps"]
    assert (lap["me"], lap["data"], lap["lap"]) == (True, "all", best["resume"]["meilleur_tour_n"])
    assert doc["track"]["origin"] == list(HERE) and doc["track"]["id"] == 9999
    assert {p["kind"] for p in lap["phases"]} >= {"throttle", "braking"} and {m["kind"] for m in lap["techniques"]} <= set(TECHNIQUES)
    edges = TRACK_EDGES.load(circuit_folder(root, 9999))
    valid(TRACK_EDGES, edges)
    assert (edges["source"], edges["races"]) == ("my_laps", ["c"])


def test_longueur_du_circuit_absente_de_la_telemetrie(race, capsys):
    telemetry, course = TELEMETRY.load(race), COURSE.load(race)
    telemetry["track"]["length_m"] = None
    TELEMETRY.write(race, telemetry)
    assert dl.analyse_folder(race)["track"]["length_m"] == course["circuit"]["longueur_m"]
    course["circuit"]["longueur_m"] = None
    COURSE.write(race, course)
    assert cli([str(race)]) == 2 and "longueur" in capsys.readouterr().err


def test_des_bords_rates_se_refont(race, monkeypatch):
    """Le tour s'écrit en dernier : sans les bords, l'étape n'est pas à jour et la nuit suivante la refait."""
    monkeypatch.setattr("iretro.driven_lap.race.update_edges", lambda *a: 1 / 0)
    assert cli([str(race)]) == 1 and not dl.is_up_to_date(race)


def test_les_bords_vus_par_la_camera_restent(race):
    where = circuit_folder(race.parent.parent, 9999)
    TRACK_EDGES.write(where, {"track": {"id": 9999, "length_m": 4000.0, "origin": list(HERE)}, "source": "camera", "races": [],
                              "step_m": 4.0, "left": [[0, 0]], "right": [[1, 1]], "left_line": [True], "right_line": [True]})
    dl.analyse_folder(race)
    assert TRACK_EDGES.load(where)["source"] == "camera"


def test_sans_telemetrie_ou_sans_tour_propre(race, capsys):
    course = COURSE.load(race)
    course["voitures"][3]["resume"]["meilleur_tour_n"] = None
    COURSE.write(race, course)
    assert cli([str(race)]) == 0 and DRIVEN_LAP.load(race)["laps"] == []
    assert race_view.on_the_map(race, race.parent.parent) is None
    TELEMETRY.path(race).unlink()
    DRIVEN_LAP.path(race).unlink()
    assert cli([str(race)]) == 2 and not DRIVEN_LAP.path(race).exists() and "télémétrie" in capsys.readouterr().err


def test_la_vue_ne_donne_un_film_que_s_il_est_sur_le_disque(race):
    root = race.parent.parent
    dl.analyse_folder(race)
    doc = DRIVEN_LAP.load(race)
    film = {"path": f"courses/{race.name}/tour_0.mp4", "start_s": 95.0, "end_s": 210.0}
    SEEN_LAPS.write(race, {**doc, "laps": [{**doc["laps"][0], "car_idx": 0, "me": False, "data": "any_car", "video": film}]})
    videos = lambda: [lap["video"] for lap in race_view.on_the_map(race, root)["laps"]]    # noqa: E731
    assert videos() == [None, None]
    (root / film["path"]).write_bytes(b"film")
    assert videos() == [None, film]


def test_mon_film_survit_a_un_nouveau_calcul_du_meme_tour(race):
    """Le film de mon tour est fait à part : recalculer le tour ne le perd pas, changer de meilleur tour, si."""
    dl.analyse_folder(race)
    doc = DRIVEN_LAP.load(race)
    film = {"path": f"courses/{race.name}/mon_tour.mp4", "start_s": 95.0, "end_s": 210.0}
    DRIVEN_LAP.write(race, {**doc, "laps": [{**doc["laps"][0], "video": film}]})
    dl.analyse_folder(race)
    again = DRIVEN_LAP.load(race)
    valid(DRIVEN_LAP, again)
    assert again["laps"][0]["video"] == film
    DRIVEN_LAP.write(race, {**doc, "laps": [{**doc["laps"][0], "lap": doc["laps"][0]["lap"] + 1, "video": film}]})
    dl.analyse_folder(race)
    assert DRIVEN_LAP.load(race)["laps"][0]["video"] is None


def test_la_vue_porte_les_tours_du_meme_repere(race):
    """Le tour lu dans le replay se pose sur la carte s'il est dans le même repère ; sinon, rien de lui n'est montré."""
    root = race.parent.parent
    dl.analyse_folder(race)
    alone = race_view.on_the_map(race, root)
    assert len(alone["laps"]) == 1 and alone["edges"]["left"] and alone["length_m"] == 4000.0
    assert all(m["name"] == TECHNIQUES[m["kind"]][1] for m in alone["laps"][0]["techniques"])
    before = race_view.state(race, root)
    doc = DRIVEN_LAP.load(race)
    seen = {**doc, "laps": [{**doc["laps"][0], "data": "any_car", "brake": None}, {**doc["laps"][0], "car_idx": 0, "me": False, "data": "any_car"}]}
    SEEN_LAPS.write(race, seen)
    valid(SEEN_LAPS, SEEN_LAPS.load(race))
    assert [(lap["car_idx"], lap["data"]) for lap in race_view.on_the_map(race, root)["laps"]] == [(3, "all"), (3, "any_car"), (0, "any_car")]
    assert race_view.state(race, root) != before, "la vue gardée en mémoire est refaite"
    SEEN_LAPS.write(race, {**seen, "track": {**doc["track"], "origin": [HERE[0] + 1, HERE[1]]}})
    assert len(race_view.on_the_map(race, root)["laps"]) == 1
    where = circuit_folder(root, 9999)
    before = race_view.state(race, root)
    TRACK_EDGES.write(where, {**TRACK_EDGES.load(where), "track": {**doc["track"], "origin": [HERE[0] + 1, HERE[1]]}})
    assert race_view.on_the_map(race, root)["edges"] is None and race_view.state(race, root) != before


def test_un_tour_d_avant_la_1_1_n_a_pas_de_film(race):
    """Le film d'un tour vient avec la 1.1 : un fichier plus ancien se lit, sans film, et celui d'aujourd'hui est au schéma."""
    dl.analyse_folder(race)
    doc = DRIVEN_LAP.load(race)
    old = {**doc, "version": "1.0", "laps": [{k: v for k, v in lap.items() if k != "video"} for lap in doc["laps"]]}
    assert [lap["video"] for lap in SEEN_LAPS.check(old)["laps"]] == [None]
    film = {"path": "courses/x/seen_laps/0.mp4", "start_s": 341.8, "end_s": 455.2}
    SEEN_LAPS.write(race, {**doc, "laps": [{**doc["laps"][0], "car_idx": 0, "me": False, "data": "any_car", "video": film}]})
    seen = SEEN_LAPS.load(race)
    valid(SEEN_LAPS, seen)
    assert seen["laps"][0]["video"] == film


def test_sans_telemetrie_mon_tour_vient_du_replay(race):
    """Une course dont la télémétrie n'a pas été gardée : le replay donne aussi mon tour, et l'autre se compare à lui."""
    root = race.parent.parent
    dl.analyse_folder(race)
    doc = DRIVEN_LAP.load(race)
    mine = {**doc["laps"][0], "data": "any_car"}
    other = {**mine, "car_idx": 0, "me": False}
    SEEN_LAPS.write(race, {**doc, "laps": [other, mine]})
    shown = lambda: [(lap["car_idx"], lap["data"]) for lap in race_view.on_the_map(race, root)["laps"]]    # noqa: E731
    DRIVEN_LAP.write(race, {**doc, "laps": []})
    assert shown() == [(3, "any_car"), (0, "any_car")], "la télémétrie ne couvre pas mon tour"
    DRIVEN_LAP.path(race).unlink()
    assert shown() == [(3, "any_car"), (0, "any_car")] and race_view.on_the_map(race, root)["edges"], "mon tour d'abord, une seule fois"
    SEEN_LAPS.write(race, {**doc, "laps": [other]})
    assert race_view.on_the_map(race, root) is None, "rien à quoi le comparer : pas de carte"


def pixels(image, width):
    """Une image relue : rouge, vert, bleu, opacité."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(image), "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, width, 4).astype(int)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg absent")
def test_photo_du_circuit(race, tmp_path):
    """Une photo prise d'en haut devient des images posées à leur place, transparentes là où rien n'a été filmé."""
    root, m_per_px, (width, height) = race.parent.parent, 0.2, (1300, 700)     # 260 m sur 140 m
    left, top = -30.0, 90.0

    def square(east, north, side_m, colour):
        row, column, side = round((top - north) / m_per_px), round((east - left) / m_per_px), round(side_m / m_per_px)
        shot[row:row + side, column:column + side] = colour

    shot = np.zeros((height, width, 3), np.uint8)
    square(left, 50, 260, (90, 120, 60))        # rien n'est filmé dans les 40 m du haut
    square(100, 0, 12, (220, 30, 30))
    square(20, 0, 1, (0, 0, 0))                 # une pile de pneus noirs n'est pas un trou
    for n in range(75):
        shot[200 + n, 900:900 + (75 - n) // 3] = 0                              # le trou du haut finit en pointe, 15 m plus bas
    subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-i", "-", str(tmp_path / "vue.png")],
                   input=shot.tobytes(), check=True)
    (tmp_path / "vue.json").write_text(json.dumps({"left_m": left, "top_m": top, "m_per_px": m_per_px}))
    dl.analyse_folder(race)
    assert race_view.on_the_map(race, root)["photo"] is None
    before = race_view.state(race, root)
    assert photo_cli([str(tmp_path / "vue.png"), str(tmp_path / "vue.json"), str(race)]) == 0
    doc = TRACK_PHOTO.load(circuit_folder(root, 9999))
    valid(TRACK_PHOTO, doc)
    assert [(p["m_per_px"], p["left_m"], p["top_m"], p["width_m"]) for p in doc["pictures"]] == [(0.8, left, top, 260.0), (0.2, left, top, 204.8), (0.2, left + 204.8, top, 55.2)]
    for picture in doc["pictures"][:2]:                                         # les deux qui partent du même coin, chacune à sa finesse
        scale = picture["m_per_px"]
        image = pixels(circuit_folder(root, 9999) / picture["image"], round(picture["width_m"] / scale))
        red, grass, tyres, above, tip, edge = (image[round((top - north) / scale), round((east - left) / scale)]
                                               for east, north in ((106, -6), (94, -6), (20.5, -0.5), (100, 60), (150.3, 38), (100, 48)))
        assert red[0] > 180 > 110 > grass[0], "le carré rouge est à sa place"
        assert [one[3] for one in (red, grass, tyres, above, tip)] == [255, 255, 255, 0, 0] and edge[3] < 255
    # refaite, elle a des chemins neufs et ne laisse rien de l'ancienne ; ratée, l'ancienne reste
    assert photo_cli([str(tmp_path / "vue.png"), str(tmp_path / "vue.json"), str(race)]) == 0
    old, doc = doc, TRACK_PHOTO.load(circuit_folder(root, 9999))
    assert not {p["image"] for p in old["pictures"]} & {p["image"] for p in doc["pictures"]}
    (tmp_path / "ratée.png").write_bytes((tmp_path / "vue.png").read_bytes()[:400])
    with pytest.raises((ValueError, subprocess.CalledProcessError)):
        photo_cli([str(tmp_path / "ratée.png"), str(tmp_path / "vue.json"), str(race)])
    kept = [p for p in circuit_folder(root, 9999).rglob("*.webp")]
    assert TRACK_PHOTO.load(circuit_folder(root, 9999)) == doc and len(kept) == len(doc["pictures"])
    # la vue la porte, l'appli a le droit de la lire, et seulement elle
    view = race_view.on_the_map(race, root)
    assert race_view.state(race, root) != before and [p["path"] for p in view["photo"]] == [f"circuits/9999/{p['image']}" for p in doc["pictures"]]
    shown = json.loads((TRACK_PHOTO.schema.parent / "race-view.schema.json").read_text(encoding="utf-8"))["properties"]["driving"]
    assert not list(Draft202012Validator(shown).iter_errors(view))
    whole = circuit_folder(root, 9999) / doc["pictures"][0]["image"]
    assert media_file(root, view["photo"][0]["path"]) == (whole, "image/webp")
    shutil.copy(whole, race / "whole.webp")
    assert [media_file(root, path) for path in ("courses/c/whole.webp", "circuits/../courses/c/whole.webp", "circuits/9999/photo.json")] == [None] * 3
    # une photo d'un autre repère ne se pose pas
    TRACK_PHOTO.write(circuit_folder(root, 9999), {**doc, "track": {**doc["track"], "origin": [HERE[0] + 1, HERE[1]]}})
    assert race_view.on_the_map(race, root)["photo"] is None


def test_en_tete_de_trace_illisible(tmp_path):
    assert read_session(tmp_path / "trace.jsonl.gz") == {}
    (tmp_path / "trace.jsonl.gz").write_bytes(b"pas une trace")
    assert read_session(tmp_path / "trace.jsonl.gz") == {}


# ---------------------------------------------------------------- l'analyse de nuit

def test_l_etape_du_lot(race, monkeypatch):
    """Une course analysée avant l'étape `tour` la reçoit au lot suivant, une seule fois ; sans télémétrie, rien n'est lancé."""
    monkeypatch.setattr(paths, "DATA_DIR", race.parent.parent)
    monkeypatch.setattr(paths, "dossier_course", lambda name: race)
    launched = []
    monkeypatch.setattr(process, "lancer", lambda cmd, *a, **k: launched.append(cmd[2]) or cli([cmd[3]]))
    for step in ("extraction", "analyse", "comparaison", "telemetrie", "evenements"):
        monkeypatch.setattr(steps, f"{step}_a_jour", lambda d: True)
    without = {"etapes": {"retro": "ok", "extraction": "ok", "telemetrie": progress.IGNOREE}}
    steps.rattraper_une("c", without)
    assert launched == [] and "tour" not in without["etapes"]
    done = {"etapes": {"retro": "ok", "extraction": "ok", "telemetrie": progress.OK}}
    steps.rattraper_une("c", done)
    steps.rattraper_une("c", done)
    assert launched == ["iretro.driven_lap"] and done["etapes"]["tour"] == progress.OK


def test_l_etape_sans_objet_n_est_pas_un_echec(race, monkeypatch):
    monkeypatch.setattr(paths, "dossier_course", lambda name: race)
    monkeypatch.setattr(process, "lancer", lambda *a, **k: 2)
    assert steps.dessiner_tour("c") == progress.IGNOREE
    DRIVING.path(race).unlink()
    assert steps.dessiner_tour("c") == progress.ECHEC, "la télémétrie devait y être"


# ---------------------------------------------------------------- deux lectures du même tour

def circle_lap(outside_m=0.0, phases=(("throttle", 0), ("braking", 400), ("throttle", 600)), gears=((4, 0), (3, 450)), step_m=2.0,
               brake=0.5, techniques=(("straight_braking", 400),)):
    along = np.arange(0, LENGTH_M, step_m)
    x, y = on_circle(along / LENGTH_M, outside_m)

    def spans(found, name):
        ends = [m for _, m in found[1:]] + [LENGTH_M]
        return [{name: what, "from_m": float(m), "to_m": float(end)} for (what, m), end in zip(found, ends)]
    return {"me": True, "lap": 3, "x_m": x.tolist(), "y_m": y.tolist(), "speed_kmh": [180.0] * len(x), "throttle": [1.0] * len(x), "brake": [brake] * len(x),
            "phases": spans(phases, "kind"), "gears": spans(gears, "gear"), "techniques": spans(techniques, "kind")}


def test_accord_de_deux_lectures():
    truth = circle_lap()
    same = agreement(truth, circle_lap(), 2.0, LENGTH_M)
    assert (same["line_m"]["max"], same["speed_kmh"]["max"], same["same_phase"]) == (0, 0, 1) and not same["phases"]["missed"] + same["phases"]["extra"]
    # 0,3 m à côté, un freinage lu 10 m trop tard et trop fort, un rapport manqué, une phase inventée, une technique prise pour une autre
    read = circle_lap(0.3, (("throttle", 0), ("braking", 410), ("throttle", 600), ("off_throttle", 2000), ("throttle", 2050)), ((4, 0),),
                      brake=0.55, techniques=(("trail_braking", 400),))
    found = agreement(truth, {**read, "speed_kmh": None}, 2.0, LENGTH_M)
    assert found["line_m"]["median"] == pytest.approx(0.3, abs=.01) and found["speed_kmh"] is None
    assert found["phases"]["found"] == [{"what": "braking", "at_m": 400.0, "off_m": 10.0}, {"what": "throttle", "at_m": 600.0, "off_m": 0.0}]
    assert found["phases"]["extra"] == [("off_throttle", 2000.0), ("throttle", 2050.0)] and found["gears"]["missed"] == [(3, 450.0)]
    assert found["same_phase"] == pytest.approx(1 - 60 / LENGTH_M, abs=.001)
    assert (found["brake_pct"]["max"], found["throttle_pct"]["max"]) == (5, 0)
    assert (found["techniques"]["missed"], found["techniques"]["extra"]) == ([("straight_braking", 400.0)], [("trail_braking", 400.0)])
    assert "  braking : 1 sur 1, 0 en trop" in told(found) and "  off_throttle : 0 sur 0, 1 en trop" in told(found)


def test_accord_dans_une_course(race):
    dl.analyse_folder(race)
    assert of_race(race) is None, "mon tour n'a été lu que d'une façon"
    doc = DRIVEN_LAP.load(race)
    SEEN_LAPS.write(race, {**doc, "laps": [{**doc["laps"][0], "car_idx": 0, "me": False}, {**doc["laps"][0], "data": "any_car"}]})
    found = of_race(race)
    assert found["same_phase"] == 1 and "Même phase sur 100.0 % du tour" in told(found)
