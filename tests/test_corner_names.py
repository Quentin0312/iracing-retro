import json

from iretro import corner_names

OULTON = 180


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
            assert corner["name"] and ends <= corner["start_pct"] < corner["end_pct"] <= 1
            ends = corner["end_pct"]


def test_corner_name_keeps_a_handwritten_name_and_falls_back_to_the_id():
    cut = {"id": "V3", "nom": "V3", "apex_pct": 0.3904}
    assert corner_names.corner_name(OULTON, cut) == "Shell Oils"
    assert corner_names.corner_name(OULTON, cut | {"nom": "Épingle"}) == "Épingle"
    assert corner_names.corner_name(1, cut) == "V3"
