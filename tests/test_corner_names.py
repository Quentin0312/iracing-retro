import json

from iretro import corner_names
from iretro.perf.decoupage import creux, numeroter

OULTON = 180
RED_BULL_RING = 403


def test_oulton_park_app_corners_are_named_from_their_apex():
    # apex des 7 tronçons V1…V7 relevés sur la vraie course d'Oulton Park
    apexes = [0.0641, 0.1807, 0.3904, 0.486, 0.6119, 0.7984, 0.9242]
    assert [corner_names.name_at(OULTON, a) for a in apexes] == [
        "Old Hall", "Cascades", "Shell Oils", "Britten's", "Hislop's", "Druids", "Lodge"]


def test_straight_and_unknown_track_have_no_name():
    assert corner_names.name_at(OULTON, 0.25) is None
    assert corner_names.name_at(1, 0.0641) is None
    assert corner_names.name_at(OULTON, None) is None


def test_every_track_has_sources_and_ordered_corners():
    for track in json.loads(corner_names.NAMES_FILE.read_text(encoding="utf-8")).values():
        assert track["sources"]
        ends = 0.0
        for corner in track["corners"]:
            assert (corner.get("name") or corner.get("number")) and ends <= corner["start_pct"] < corner["end_pct"] <= 1
            ends = corner["end_pct"]


def test_corner_name_keeps_a_handwritten_name_and_falls_back_to_the_id():
    cut = {"id": "V3", "nom": "V3", "apex_pct": 0.3904}
    assert corner_names.corner_name(OULTON, cut) == "Shell Oils"
    assert corner_names.corner_name(OULTON, cut | {"nom": "Épingle"}) == "Épingle"
    assert corner_names.corner_name(1, cut) == "V3"


def test_red_bull_ring_corners_have_their_official_number_and_name():
    # apex relevés sur la vraie course du 22/12 ; 2, 5 et 8 se prennent à fond et n'ont pas de tronçon
    cut = [{"id": f"V{k + 1}", "nom": f"V{k + 1}", "apex_pct": a}
           for k, a in enumerate([0.1086, 0.3259, 0.5129, 0.6343, 0.7068, 0.879, 0.9264])]
    named = numeroter(cut, RED_BULL_RING)
    assert [c["id"] for c in named] == ["V1", "V3", "V4", "V6", "V7", "V9", "V10"]
    assert [corner_names.corner_name(RED_BULL_RING, c) for c in named] == [
        "Niki Lauda", "Interwetten", "Rauch", "V6", "Graz", "Jochen Rindt", "V10"]


def test_two_dips_in_the_same_official_corner_are_one_corner():
    cut = [{"id": "V1", "apex_pct": 0.69, "debut_pct": 0.0, "fin_pct": 0.7, "vitesse_apex_kmh": 126.0, "vitesse_max_avant_kmh": 149.0},
           {"id": "V2", "apex_pct": 0.72, "debut_pct": 0.7, "fin_pct": 1.0, "vitesse_apex_kmh": 120.0, "vitesse_max_avant_kmh": 131.0}]
    assert numeroter(cut, RED_BULL_RING) == [
        {"id": "V7", "nom": "V7", "apex_pct": 0.72, "debut_pct": 0.0, "fin_pct": 1.0, "vitesse_apex_kmh": 120.0, "vitesse_max_avant_kmh": 149.0}]


def test_numbers_stay_in_order_when_an_official_one_is_missing():
    cut = [{"id": "V1", "nom": "V1", "apex_pct": 0.1086}, {"id": "V2", "nom": "V2", "apex_pct": 0.2}]
    assert numeroter(cut, RED_BULL_RING) == cut                    # ligne droite : pas de virage saisi
    assert numeroter(cut, OULTON) == cut                           # numéros non saisis


def test_two_corners_with_a_short_acceleration_between_them_are_not_merged():
    # vraie course du 22/12, profil autour des virages 9 et 10 du Red Bull Ring (km/h)
    speeds = [176, 168, 159, 149, 143, 139, 137, 138, 139, 142, 145, 146, 145, 139, 130, 122, 117, 118, 125, 146, 190]
    assert [speeds[i] for i in creux([float(x) for x in speeds])] == [137, 117]
