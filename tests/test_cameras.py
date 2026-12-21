"""Règle des caméras (iretro.cameras) : rôles, groupes iRacing, jamais de TV."""
from iretro import cameras


def test_camera_absente_remplacee():
    groups = [{"num": 1, "name": "TV2"}, {"num": 2, "name": "Cockpit"}, {"num": 3, "name": "Chase"}]
    assert cameras.camera_group("chase_back", groups) == "Chase"
    assert cameras.camera_group("inconnu", groups) == "Chase"
    assert cameras.camera_group("chase", []) == "Chase"


def test_chase_reculee_est_la_far_chase():
    groups = [{"num": 1, "name": "Chase"}, {"num": 2, "name": "Far Chase"}, {"num": 3, "name": "Rear Chase"}]
    assert cameras.camera_group("chase_back", groups) == "Far Chase"
    assert cameras.camera_group("chase", groups) == "Chase"


def test_jamais_de_camera_tv_ni_lointaine():
    assert "tv" not in cameras.CAMERA_GROUPS
    groups = [{"num": i, "name": n} for i, n in enumerate(
        ["TV1", "TV2", "TV Static", "Blimp", "Chopper", "Scenic", "Pit Lane", "Cockpit"], 1)]
    for role in ["tv", "blimp", "chase", "chase_back"]:
        assert cameras.camera_group(role, groups) == "Cockpit"
    for n in ["TV1", "TV Mixed", "Blimp", "Chopper", "Scenic"]:
        assert cameras.is_forbidden(n)
    for n in ["Chase", "Far Chase", "Rear Chase", "Gyro", "Cockpit", "LF Susp"]:
        assert not cameras.is_forbidden(n)
