import json
import math
import re

import pytest

from iretro import corner_names
from iretro.perf.decoupage import creux, first_split, from_shipped, valider

OULTON = 180
RED_BULL_RING = 403
TRACKS = json.loads(corner_names.NAMES_FILE.read_text(encoding="utf-8"))

# un rectangle de quatre virages à droite ; le deuxième se prend à fond
SHIPPED = [{"id": "V1", "name": "Épingle", "turn": "R", "start_pct": 0.08, "end_pct": 0.12},
           {"turn": "R", "start_pct": 0.38, "end_pct": 0.42},
           {"id": "V3", "turn": "R", "start_pct": 0.58, "end_pct": 0.62},
           {"id": "V4", "name": "Dernier", "turn": "R", "start_pct": 0.88, "end_pct": 0.92}]


def outline(*bends: float, turn: float = 90.0) -> dict:
    """Le tracé d'un circuit, comme dans circuit.json : un virage centré à chacun de ces avancements."""
    points, x, y, heading = [], 0.0, 0.0, 0.0
    for i in range(500):
        points.append([i / 500, x, y])
        heading += math.radians(turn / 20) * any(-10 <= i - round(b * 500) < 10 for b in bends)
        x, y = x + math.sin(heading), y + math.cos(heading)
    return {"points": points}


def speeds(*apexes: float) -> list[float]:
    """Un profil de vitesse avec un creux à chacun de ces avancements."""
    return [1 - 0.5 * max(0.0, 1 - min(abs((i + 0.5) / 400 - a) for a in apexes) / 0.05) for i in range(400)]


@pytest.fixture
def rectangle(monkeypatch):
    monkeypatch.setattr(corner_names, "corners", lambda circuit_id: SHIPPED)


# ---------------------------------------------------------------- les virages livrés

@pytest.mark.parametrize("track_id", TRACKS)
def test_every_track_is_complete(track_id):
    track = TRACKS[track_id]
    assert track["circuit"] and set(track) == {"circuit", "configuration", "sources", "corners"}
    assert len(set(track["sources"])) >= 2, "chaque nom se vérifie sur deux sources"
    ends = 0.0
    for corner in track["corners"]:
        assert set(corner) <= {"id", "name", "turn", "start_pct", "end_pct", "from_pct", "apex_pct"}
        assert corner.get("turn", "R") in ("R", "L") and ends <= corner["start_pct"] < corner["end_pct"] <= 1
        assert 0 < len(corner.get("name", "V1")) <= 16, "plus long, il fait passer un titre à la ligne en 1280 px"
        ends = corner["end_pct"]
    ids = [c["id"] for c in track["corners"] if "id" in c]
    numbers = [int(i[1:]) for i in ids if re.fullmatch(r"V\d+", i)]
    assert numbers == sorted(set(numbers)) and all(re.fullmatch(r"V\d+|[A-Z]{2}", i) for i in ids)
    for shift in (-0.025, 0.0, 0.025):
        cut = valider(from_shipped(track["corners"], shift, speeds(0.5), 4000.0))      # les tronçons couvrent le tour
        assert all(c["debut_pct"] < c["apex_pct"] < c["fin_pct"] for c in cut)


@pytest.mark.parametrize("track_id, starts, apexes", [
    (OULTON, [0.0, 0.1457, 0.2949, 0.4557, 0.5769, 0.7611, 0.8893], [0.0618, 0.176, 0.3881, 0.486, 0.6096, 0.796, 0.9242]),
    (RED_BULL_RING, [0.0, 0.2699, 0.4731, 0.5993, 0.6764, 0.8446, 0.9007],
     [0.1086, 0.3259, 0.5129, 0.6343, 0.7068, 0.8797, 0.9264])])
def test_tracks_already_raced_keep_their_split(track_id, starts, apexes):
    # découpages mesurés sur de vraies courses, que toutes les courses de Quentin sur ces circuits partagent
    cut, _ = first_split(speeds(0.2, 0.7), 4000.0, track_id)
    assert [c["debut_pct"] for c in cut] == starts and [c["apex_pct"] for c in cut] == apexes


def test_the_split_does_not_depend_on_the_car(rectangle):
    slow, _ = first_split(speeds(0.1, 0.4, 0.61, 0.9), 4000.0, 1)
    fast, source = first_split(speeds(0.09, 0.9), 4000.0, 1)           # passe V3 à fond : apex au milieu
    assert source == "virages livrés avec l'appli"
    assert [(c["id"], c["nom"]) for c in slow] == [(c["id"], c["nom"]) for c in fast] == [
        ("V1", "Épingle"), ("V3", None), ("V4", "Dernier")]
    assert [c["apex_pct"] for c in slow] == pytest.approx([0.1, 0.61, 0.9], abs=0.002)
    assert [c["apex_pct"] for c in fast] == pytest.approx([0.09, 0.6, 0.9], abs=0.002)


def test_the_split_follows_a_start_line_that_is_not_quite_there(rectangle):
    cut, source = first_split(speeds(0.115), 4000.0, 1, outline(0.115, 0.415, 0.615, 0.915))
    assert source == "virages livrés avec l'appli"
    assert [c["apex_pct"] for c in cut] == pytest.approx([0.115, 0.615, 0.915], abs=0.003)


def test_linked_corners_are_cut_where_the_car_is_fastest():
    linked = [{"id": "V1", "start_pct": 0.30, "end_pct": 0.40}, {"id": "V2", "start_pct": 0.41, "end_pct": 0.44}]
    first, second = from_shipped(linked, 0.0, speeds(0.34, 0.445), 4000.0)
    assert first["fin_pct"] == second["debut_pct"] == pytest.approx(0.39, abs=0.002)     # V2 se freine avant la fin de V1
    assert second["apex_pct"] == pytest.approx(0.445, abs=0.002)                         # le plus lent, juste après V2


@pytest.mark.parametrize("other", [outline(0.2, 0.3, 0.7, 0.8), outline(0.1, 0.4, 0.6, 0.9, turn=-90.0)],
                         ids=["autre tracé", "virages à gauche"])
def test_another_track_is_never_given_these_names(rectangle, other):
    cut, source = first_split(speeds(0.1, 0.9), 4000.0, 1, other)
    assert source == "profil de vitesse (le tracé n'est pas celui des virages livrés)"
    assert [corner_names.corner_name(1, c) for c in cut] == ["V1", "V2"]


def test_an_unknown_track_is_split_on_its_speed():
    cut, source = first_split(speeds(0.1, 0.9), 4000.0, 1)
    assert source == "profil de vitesse" and [c["nom"] for c in cut] == ["V1", "V2"]


# ---------------------------------------------------------------- les noms

def test_oulton_park_app_corners_are_named_from_their_apex():
    # apex des 7 tronçons V1…V7 relevés sur la vraie course d'Oulton Park
    apexes = [0.0641, 0.1807, 0.3904, 0.486, 0.6119, 0.7984, 0.9242]
    assert [corner_names.name_at(OULTON, a) for a in apexes] == [
        "Old Hall", "Cascades", "Shell Oils", "Britten's", "Hislop's", "Druids", "Lodge"]


def test_straight_and_unknown_track_have_no_name():
    assert corner_names.name_at(OULTON, 0.25) is None
    assert corner_names.name_at(1, 0.0641) is None
    assert corner_names.name_at(OULTON, None) is None


def test_corner_name_keeps_a_handwritten_name_and_falls_back_to_the_id():
    cut = {"id": "V3", "nom": "V3", "apex_pct": 0.3904}
    assert corner_names.corner_name(OULTON, cut) == "Shell Oils"
    assert corner_names.corner_name(OULTON, cut | {"nom": "Épingle"}) == "Épingle"
    assert corner_names.corner_name(OULTON, cut | {"nom": None}) == "V3"      # sans nom sûr : ne pas en chercher
    assert corner_names.corner_name(1, cut) == "V3"


def test_two_corners_with_a_short_acceleration_between_them_are_not_merged():
    # vraie course du 22/12, profil autour des virages 9 et 10 du Red Bull Ring (km/h)
    speeds = [176, 168, 159, 149, 143, 139, 137, 138, 139, 142, 145, 146, 145, 139, 130, 122, 117, 118, 125, 146, 190]
    assert [speeds[i] for i in creux([float(x) for x in speeds])] == [137, 117]
