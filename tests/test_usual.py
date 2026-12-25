"""Mes gestes habituels par virage (iretro/telemetrie/usual.py)."""
import pytest

from iretro.telemetrie.usual import usual

LENGTH_M = 4000.0          # 40 m par seconde : un tour en 100 s, voie toutes les 0,1 s
LAPS = 4
CORNER = {"id": "V1", "apex_pct": 0.20}          # le point le plus lent, à 20 s du début du tour


def channels(shift=0.0):
    t = [i / 10 for i in range(LAPS * 1000)]
    return {"t": t, "lap_pct": [((x + shift) % 100) / 100 for x in t]}


def braking(lap, *, trail=True, late=0.0, drop=None, full=True):
    """Je freine 4 s avant le point lent, je tourne à 2 s, je lâche à 1 s, je reprends 0,5 s avant, à fond 2 s après."""
    at = lap * 100 + 20 + late
    out = [{"kind": "straight_braking", "start_s": at - 4, "end_s": at - 2 if trail else at - 1, "measures": {}}]
    if trail:
        out.append({"kind": "trail_braking", "start_s": at - 2, "end_s": at - 1, "measures": {}})
    measures = {"full": full, **({"first_drop_s": at + drop} if drop is not None else {})}
    return [*out, {"kind": "hesitant_throttle" if drop is not None else "clean_throttle", "start_s": at - 0.5, "end_s": at + 2, "measures": measures}]


def passage(lap, clean=True):
    return {"corner": "V1", "clean": clean, "start_s": lap * 100 + 10, "end_s": lap * 100 + 30, "time_s": 20.0}


def marks(moments, passes=None, corner=CORNER, ch=None):
    return usual([m for lap in moments for m in lap], passes or [passage(i) for i in range(len(moments))], [corner], ch or channels(), LENGTH_M)["V1"]


def test_reperes_en_metres_avant_le_point_le_plus_lent():
    assert marks([braking(i) for i in range(3)]) == {
        "passes": 3, "brake_m": 160.0, "turn_in_m": 80.0, "release_m": 40.0, "throttle_m": 20.0, "first_drop_m": None, "full_throttle_m": -80.0}


def test_mediane_des_passages_propres_seulement():
    seen = marks([braking(0), braking(1, late=0.5), braking(2, late=1.0), braking(3, late=9.0)],
                 [passage(0), passage(1), passage(2), passage(3, clean=False)])
    assert seen["passes"] == 3 and seen["release_m"] == pytest.approx(20.0)


def test_un_geste_rare_n_est_pas_une_habitude():
    seen = marks([braking(0, trail=False), braking(1, trail=False), braking(2, trail=False), braking(3)])
    assert seen["turn_in_m"] is None and seen["release_m"] == 40.0


def test_accelerateur_relache_pendant_la_reprise():
    assert marks([braking(i, drop=0.5) for i in range(2)])["first_drop_m"] == -20.0
    # daté après la pleine charge habituelle : ce relâchement n'a pas de place sur la reprise
    assert marks([braking(0, drop=3.0), braking(1, drop=3.0)])["first_drop_m"] is None


def test_rien_sans_habitude_ni_vrai_freinage():
    assert marks([braking(0)]) is None                                              # un seul passage
    assert marks([[m for m in braking(i) if m["kind"] == "clean_throttle"] for i in range(3)]) is None
    assert marks([braking(i) for i in range(3)], corner={"id": "V1", "apex_pct": None}) is None


def test_deux_freinages_le_plus_long_avant_le_point_lent():
    """Un coup de frein bref en entrant, ou après le point le plus lent, n'est pas le freinage du virage."""
    def lap(i):
        at = i * 100 + 20
        tap = [{"kind": "straight_braking", "start_s": at + s, "end_s": at + s + 0.3, "measures": {}} for s in (-8, 1)]
        return sorted(braking(i) + tap, key=lambda m: m["start_s"])
    assert marks([lap(i) for i in range(3)])["release_m"] == 40.0


def test_virage_a_cheval_sur_la_ligne():
    """Point le plus lent 40 m après la ligne : freinage et reprise se mesurent de part et d'autre."""
    corner = {"id": "V1", "apex_pct": 0.01}
    seen = marks([braking(i) for i in range(3)], corner=corner, ch=channels(shift=81.0))
    assert (seen["turn_in_m"], seen["release_m"], seen["full_throttle_m"]) == (80.0, 40.0, -80.0)


def test_freinage_commence_avant_la_ligne():
    """Premier virage du tour : son passage commence sur la ligne, mon freinage avant elle, après le virage d'avant."""
    corners = [{"id": "V1", "apex_pct": 0.02}, {"id": "V2", "apex_pct": 0.90}]
    passes = [{"corner": "V1", "clean": True, "start_s": lap * 100 + 100, "end_s": lap * 100 + 110, "time_s": 10.0} for lap in range(3)]
    moments = [m for lap in range(3) for m in braking(lap, late=82)]          # le point le plus lent à 2 s de la ligne
    previous = [{"kind": "trail_braking", "start_s": lap * 100 + 80, "end_s": lap * 100 + 91, "measures": {}} for lap in range(3)]
    seen = usual(sorted(moments + previous, key=lambda m: m["start_s"]), passes, corners, channels(), LENGTH_M)["V1"]
    assert (seen["brake_m"], seen["release_m"], seen["throttle_m"]) == (160.0, 40.0, 20.0)
