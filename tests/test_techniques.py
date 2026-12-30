"""Tests du moteur de détection (iretro/telemetrie/techniques.py), sur des tours dessinés à la main :
un virage à gauche par tour, dans lequel chaque test change une seule chose."""
import json
import math
import shutil

import pytest

from iretro import telemetrie
from iretro.formats import DRIVING, TELEMETRY
from iretro.formats.telemetrie import TECHNIQUES
from iretro.telemetrie import extraction, pilotage, synthetique, techniques
from iretro.telemetrie.car import WHEELBASE_M
from iretro.telemetrie.signals import Signals

HZ, TOUR_S, LONGUEUR = 60, 20.0, 1000.0
TOURS = 6
VIRAGES = [{"id": "V1", "debut_pct": 0.0, "fin_pct": 1.0}]
# la voiture dessinée : poids sur l'avant, démultiplication du volant, dérive complète et adhérence de ses pneus
AVANT, VOLANT, COMPLETE_DEG, ADHERENCE_G = 0.53, 14.0, 8.0, 2.0


def _ligne(points, x):
    """Valeur en x d'une ligne brisée [(x, y), ...]."""
    if x <= points[0][0]:
        return points[0][1]
    for (xa, ya), (xb, yb) in zip(points, points[1:]):
        if x <= xb:
            return ya + (yb - ya) * (x - xa) / (xb - xa) if xb > xa else yb
    return points[-1][1]


# un passage propre : freinage de 5 à 7,5 s, relâché en tournant dès 6,5 s ; reprise de 7,55 à 9 s
PROPRE = {
    "brake": [(5.0, 0), (5.3, .9), (6.5, .85), (7.5, 0)],
    "throttle": [(4.8, 1), (5.0, 0), (7.55, 0), (9.0, 1)],
    "lat_accel_g": [(6.3, 0), (7.8, 1.8), (9.5, 1.8), (11, 0)],
    "speed_kmh": [(5, 180), (7.5, 90), (9, 90), (14, 180)],
    "long_accel_g": [(5.0, 0), (5.3, -1.4), (6.5, -1.3), (7.5, 0)],
}


def _voies(**change):
    """Tours identiques, sauf le tour 4 où les points de `change` remplacent ceux du passage propre.
    Les deux essieux glissent comme il faut pour la force du moment : volant et rotation en découlent ; `steer` (degrés
    de volant), `slip` (degrés de glisse en plus pour toute la voiture) et `lf` (part de la vitesse) s'y ajoutent."""
    ch = {k: [] for k in ("t", "lap_pct", "speed_kmh", "throttle", "brake", "steering_deg", "track_surface",
                          "lat_accel_g", "long_accel_g", "yaw_rate_deg_s", "velocity_x_ms", "velocity_y_ms",
                          "lf_speed_kmh", "rf_speed_kmh", "lr_speed_kmh", "rr_speed_kmh")}
    for i in range(int(TOURS * TOUR_S * HZ)):
        t = i / HZ
        n, x = int(t // TOUR_S) + 1, t % TOUR_S
        pts = {**PROPRE, **(change if n == 4 else {})}
        v = {k: _ligne(p, x) for k, p in pts.items()}
        ms = v["speed_kmh"] / 3.6
        yaw = v["lat_accel_g"] * 9.81 / ms
        # glisse vers l'extérieur : le pneu en demande de plus en plus à l'approche de son maximum
        used = COMPLETE_DEG * (1 - (1 - min(1.0, abs(v["lat_accel_g"]) / ADHERENCE_G)) ** (1 / 3))
        slip = math.copysign(used, v["lat_accel_g"]) + v.get("slip", 0.0)
        ch["t"].append(t)
        ch["lap_pct"].append(x / TOUR_S)
        ch["track_surface"].append(3)
        for k in ("speed_kmh", "throttle", "brake", "lat_accel_g", "long_accel_g"):
            ch[k].append(v[k])
        ch["yaw_rate_deg_s"].append(math.degrees(yaw))
        ch["velocity_x_ms"].append(ms)
        ch["velocity_y_ms"].append(-ms * math.tan(math.radians(slip)) + AVANT * WHEELBASE_M * yaw)
        ch["steering_deg"].append(math.degrees(yaw / ms) * WHEELBASE_M * VOLANT + v.get("steer", 0.0))
        for w in ("lf", "rf", "lr", "rr"):
            ch[f"{w}_speed_kmh"].append(v["speed_kmh"] * (v.get(w, 1.0)))
    return ch


MIROIR = {"lf": "rf", "rf": "lf", "lr": "rr", "rr": "lr"}


def _miroir(ch):
    """Les mêmes tours sur un circuit vu dans un miroir : le virage à gauche devient un virage à droite."""
    signes = ("steering_deg", "lat_accel_g", "yaw_rate_deg_s", "velocity_y_ms")
    out = {k: [None if x is None else -x for x in v] if k in signes else v for k, v in ch.items()}
    return {**out, **{f"{w}_speed_kmh": ch[f"{autre}_speed_kmh"] for w, autre in MIROIR.items() if f"{autre}_speed_kmh" in ch}}


def _detecter(ch):
    """Mes techniques, les mêmes à droite qu'à gauche : vérifié à chaque appel."""
    tours = [{"n": n + 1, "debut_s": n * TOUR_S, "fin_s": (n + 1) * TOUR_S} for n in range(TOURS)]
    trouvees, a_droite = (techniques.detect(Signals(x, AVANT), LONGUEUR, tours, VIRAGES) for x in (ch, _miroir(ch)))
    for m in a_droite:
        if "wheels" in m["measures"]:
            m["measures"]["wheels"] = [w for w in MIROIR if MIROIR[w] in m["measures"]["wheels"]]
    assert a_droite == trouvees
    return trouvees


def _tour(moments, n=4, track=None):
    return [m for m in moments if m["lap"] == n and (track is None or m["track"] == track)]


def _types(moments, n=4, track=None):
    return [m["kind"] for m in _tour(moments, n, track)]


def test_passage_propre():
    moments = _detecter(_voies())
    for n in range(1, TOURS + 1):
        assert _types(moments, n) == ["straight_braking", "trail_braking", "clean_throttle"], n
    ligne, trail, reprise = _tour(moments)
    assert ligne["start_s"] == pytest.approx(65.0, abs=0.05) and ligne["end_s"] == trail["start_s"]
    assert 66.4 < trail["start_s"] < 67.0 and trail["end_s"] == pytest.approx(67.45, abs=0.05)
    m = trail["measures"]
    assert m["peak_pct"] == pytest.approx(90, abs=4) and m["reapplied"] == 0 and m["at_limit"]
    assert 20 < m["brake_at_turn_in_pct"] < 86 and m["release_vs_max_load_s"] < 0
    assert reprise["measures"] == {"drops": 0, "first_drop_s": None, "full": True}
    assert trail["corner"] == "V1" and trail["start_m"] == pytest.approx(1000 * (trail["start_s"] - 60) / 20, abs=0.1)


@pytest.mark.parametrize("brake, attendu", [
    ([(4.0, 0), (4.3, .9), (6.0, .85), (6.4, 0)], ["straight_braking"]),                     # fini avant de tourner
    ([(5.0, 0), (5.3, .9), (7.6, .9), (7.65, 0)], ["straight_braking", "corner_braking"]),   # à fond puis lâché d'un coup
    ([(7.6, 0), (7.8, .6), (8.6, 0)], ["trail_braking"]),                                    # tout en virage
    ([(8.3, 0), (8.4, .5), (8.6, .5), (8.65, 0)], ["corner_braking"]),                       # bref, en plein virage
    ([(7.8, 0), (8.8, .6), (8.9, 0)], ["corner_braking"]),                                   # la pression monte en tournant
    ([(4.0, 0), (4.1, .25), (4.5, 0)], ["light_braking"]),
    ([(4.0, 0), (4.1, .07), (4.5, 0)], []),                                                  # pied posé sur la pédale
])
def test_types_de_freinage(brake, attendu):
    assert _types(_detecter(_voies(brake=brake)), track="brake") == attendu


def test_frein_remis_pendant_le_relachement():
    ch = _voies(brake=[(5.0, 0), (5.3, .9), (6.5, .6), (6.9, .3), (7.1, .5), (7.6, 0)])
    assert _tour(_detecter(ch), track="brake")[-1]["measures"]["reapplied"] == 1


def test_trail_braking_dans_un_premier_virage_suivi_d_un_virage_oppose():
    """Oulton Park V4 : le frein se relâche dans un gauche, l'épingle à droite vient juste après."""
    ch = _voies(lat_accel_g=[(6.0, 0), (6.8, 1.0), (7.7, 1.0), (8.2, -1.8), (9.5, -1.8), (11, 0)])
    assert "trail_braking" in _types(_detecter(ch), track="brake")


def test_frein_relache_quand_la_voiture_se_redresse():
    ch = _voies(lat_accel_g=[(5.8, 0), (6.4, 1.8), (7.1, 1.8), (7.5, 0), (8.0, -1.8), (9.5, -1.8), (11, 0)])
    assert _types(_detecter(ch), track="brake") == ["straight_braking", "trail_braking"]


def test_frein_qui_finit_de_monter_en_tournant_puis_se_relache():
    """Le relâchement se juge depuis la pression la plus forte, pas depuis l'instant où elle finit de monter."""
    ch = _voies(brake=[(7.4, 0), (7.6, .25), (7.9, .28), (8.15, .26), (8.8, 0)])
    assert _types(_detecter(ch), track="brake") == ["trail_braking"]


def test_vibreur_dans_le_virage():
    """Red Bull Ring, dernier virage : la secousse d'un vibreur, plus forte que ce que le pneu tient, ne fait
    pas commencer le virage plus tard."""
    virage = [(6.3, 0), (7.0, 1.5), (7.9, 1.5), (9.5, 1.5), (11, 0)]
    vibreur = [*virage[:3], (7.95, 4.5), (8.0, 1.5), *virage[3:]]
    frein = [(5.0, 0), (5.3, .9), (6.3, .8), (6.85, 0)]
    sans, avec = (_tour(_detecter(_voies(brake=frein, lat_accel_g=x)), track="brake") for x in (virage, vibreur))
    assert [m["kind"] for m in sans] == [m["kind"] for m in avec] == ["straight_braking", "trail_braking"]
    assert avec[1]["start_s"] == pytest.approx(sans[1]["start_s"], abs=0.05)


def test_mesures_a_l_entree_du_virage():
    """Pression à l'entrée, pas au pic ; frein lâché après le moment le plus chargé : positif."""
    m = _tour(_detecter(_voies(brake=[(6.5, 0), (7.4, .9), (7.5, .88), (8.2, 0)])), track="brake")
    assert m[-1]["kind"] == "trail_braking" and m[-1]["measures"]["brake_at_turn_in_pct"] < 60
    ch = _voies(brake=[(5, 0), (5.3, .9), (6.5, .85), (8.2, 0)], lat_accel_g=[(6, 0), (7, 1.8), (8.5, 1.0), (10, 0)])
    assert _tour(_detecter(ch), track="brake")[-1]["measures"]["release_vs_max_load_s"] == pytest.approx(1.1, abs=0.15)


@pytest.mark.parametrize("throttle, attendu", [
    ([(4.8, 1), (5, 0), (7.55, 0), (8.3, 1), (8.4, 1), (8.6, .3), (8.9, .3), (9.5, 1)],
     ["hesitant_throttle"]),                                                                   # pleine charge touchée
    ([(0, 1), (20, 1)], []),                                                                   # jamais lâché
    ([(4.8, 1), (5, 0), (7.55, 0), (8.3, .6), (8.6, .3), (9.5, 1)], ["hesitant_throttle"]),
    ([(4.8, 1), (5, 0), (7.55, 0), (8.3, .6), (8.6, .52), (9.5, 1)], ["clean_throttle"]),       # 8 points : rien
    ([(4.8, 1), (5, 0), (5.8, 0), (5.9, .45), (6.0, 0), (7.55, 0), (9, 1)], ["clean_throttle"]),  # coup de gaz au frein
    ([(4.8, 1), (5, 0), (8.2, 0), (9, 1)], ["coasting", "clean_throttle"]),
    ([(4.8, 1), (5, 0), (7.6, 0), (8, .6), (8.3, 0), (9, 0), (9.5, 1)], ["hesitant_throttle", "coasting", "clean_throttle"]),
    ([(4.8, 1), (5, 0), (7.55, 0), (9, 1), (12, 1), (12.2, .5), (12.8, .5), (13, 1)], ["clean_throttle", "lift"]),
])
def test_accelerateur(throttle, attendu):
    assert _types(_detecter(_voies(throttle=throttle)), track="throttle") == attendu


def test_premiere_redescente_datee():
    ch = _voies(throttle=[(4.8, 1), (5, 0), (7.55, 0), (8.3, .6), (8.6, .3), (9.5, 1)])
    assert _tour(_detecter(ch), track="throttle")[0]["measures"]["first_drop_s"] == pytest.approx(68.45, abs=0.05)


def test_frein_effleure_pendant_la_reprise():
    ch = _voies(brake=PROPRE["brake"] + [(8.05, 0), (8.06, .07), (8.2, .07), (8.21, 0)])
    assert _types(_detecter(ch), track="throttle") == ["clean_throttle"]


@pytest.mark.parametrize("change, attendu", [
    ({"steer": [(8, 0), (8.2, 40), (9, 40), (9.2, 0)]}, ["understeer"]),
    ({"steer": [(8, 0), (8.2, 5), (9, 5), (9.2, 0)]}, []),
    ({"slip": [(8, 0), (8.2, 5), (8.6, 5), (8.8, 0)]}, ["oversteer"]),
    ({"slip": [(8, 0), (8.2, 1.2), (9, 1.2), (9.2, 0)], "steer": [(8, 0), (8.2, -90), (9, -90), (9.2, 0)]},
     ["oversteer"]),                                                                         # contre-braquage
    ({"steer": [(8, 0), (8.2, -90), (9, -90), (9.2, 0)]}, []),                               # l'arrière ne bouge pas
    ({"slip": [(8, 0), (8.6, 30), (9.4, 80)]}, ["spin"]),
    ({"slip": [(7.9, 0), (8.2, 5), (9.4, 5), (9.7, 0)]}, ["four_wheel_drift"]),              # tout glisse, volant dans le virage
    ({"slip": [(7.9, 0), (8.2, 5), (9.4, 5), (9.7, 0)], "steer": [(7.9, 0), (8.2, 30), (9.4, 30), (9.7, 0)]},
     ["four_wheel_drift"]),                                                                  # pas de sous-virage en plus
    ({"slip": [(7.9, 0), (8.2, 5), (9.4, 5), (9.7, 0)], "steer": [(7.9, 0), (8.2, -90), (9.4, -90), (9.7, 0)]},
     ["oversteer"]),                                                                         # contre-braqué
    ({"lf": [(6, 1), (6.05, .6), (6.3, .6), (6.35, 1)]}, ["partial_wheel_lock"]),
    ({"lf": [(6, 1), (6.05, .3), (6.3, .3), (6.35, 1)]}, ["wheel_lock"]),
    ({"lf": [(6, 1), (6.05, .9), (6.3, .9), (6.35, 1)]}, []),                                # glisse normale au frein
    ({"lf": [(12, 1), (12.05, .6), (12.3, .6), (12.35, 1)]}, []),                            # sans frein
])
def test_equilibre(change, attendu):
    moments = _detecter(_voies(**change))
    assert _types(moments, track="balance") == attendu
    assert not _types(moments, 3, "balance"), "les autres tours n'ont rien"
    for m in _tour(moments, track="balance"):
        if m["kind"] == "partial_wheel_lock":
            assert m["measures"] == {"wheels": ["lf"], "max_slip_pct": -40.0}


@pytest.mark.parametrize("change, attendu", [
    # l'arrière aide (0,6° de plus) et le volant reste presque droit pendant que le frein se relâche
    ({"slip": [(6.7, 0), (7.0, .6), (7.6, .6), (7.8, 0)], "steer": [(6.8, 0), (7.0, -14), (7.3, -24), (7.6, -34), (7.8, 0)]},
     ["brake_release_rotation"]),
    # peu de volant, mais l'arrière tient mieux que d'habitude : ce n'est pas lui qui fait tourner
    ({"slip": [(6.7, 0), (7.0, -3), (7.6, -3), (7.8, 0)], "steer": [(6.8, 0), (7.0, -14), (7.3, -24), (7.6, -34), (7.8, 0)]}, []),
    # même geste, puis rattrapé au contre-braquage
    ({"slip": [(6.7, 0), (7.0, 3), (7.6, 3), (7.8, 0)],
      "steer": [(6.8, 0), (7.0, -14), (7.3, -24), (7.6, -34), (7.65, -110), (8.0, -110), (8.05, 0)]}, ["oversteer"]),
    # peu de volant, mais l'arrière part pour de bon
    ({"slip": [(6.7, 0), (7.0, 3), (7.6, 4), (7.8, 0)], "steer": [(6.8, 0), (7.0, -14), (7.3, -24), (7.6, -34), (7.8, 0)]}, ["oversteer"]),
    # le même mouvement bien après le frein
    ({"slip": [(8.3, 0), (8.4, .2), (9.0, .2), (9.1, 0)], "steer": [(8.3, 0), (8.4, -40), (9.0, -40), (9.1, 0)]}, []),
])
def test_rotation_au_lacher_de_frein(change, attendu):
    moments = _detecter(_voies(**change))
    assert _types(moments, track="balance") == attendu
    assert "trail_braking" in _types(moments, track="brake")
    assert not _types(moments, 3, "balance"), "les autres tours n'ont rien"


def test_glisse_rattrapee_au_volant_juste_apres():
    slip = [(7.9, 0), (8.2, 5), (9.4, 5), (9.5, 0)]
    ch = _voies(slip=slip, steer=[(9.45, 0), (9.5, -90), (9.8, -90), (9.85, 0)])
    assert "four_wheel_drift" not in _types(_detecter(ch), track="balance")
    assert "oversteer" in _types(_detecter(ch), track="balance")


def test_frein_relache_un_instant_une_seule_rotation_a_la_fois():
    ch = _voies(brake=[(5.0, 0), (5.3, .9), (6.4, .85), (7.0, 0), (7.15, 0), (7.2, .5), (7.7, 0)],
                slip=[(6.4, 0), (6.6, 1), (7.8, 1), (8.0, 0)],
                steer=[(6.5, 0), (6.7, -8), (7.0, -15), (7.3, -25), (7.6, -36), (7.8, -41), (8.0, 0)])
    found = [m for m in _tour(_detecter(ch)) if m["kind"] == "brake_release_rotation"]
    assert found
    assert all(a["end_s"] <= b["start_s"] for a, b in zip(found, found[1:]))


def test_volant_inconnu_pas_de_rotation():
    ch = _voies(slip=[(6.7, 0), (7.0, 2), (7.6, 2), (7.8, 0)])
    for i, t in enumerate(ch["t"]):
        if 66.8 <= t < 67.7:
            ch["steering_deg"][i] = None
    assert "brake_release_rotation" not in _types(_detecter(ch))


def test_voiture_arretee_apres_un_survirage_sans_tete_a_queue():
    ch = _voies(slip=[(8, 0), (8.2, 5), (8.6, 5), (8.8, 0)])
    for i, t in enumerate(ch["t"]):
        if 69.0 <= t < 80:
            ch["velocity_x_ms"][i], ch["velocity_y_ms"][i], ch["speed_kmh"][i] = -0.002, 0.003, 0.0
    assert "spin" not in _types(_detecter(ch), track="balance")


def test_rotation_inexploitable():
    ch = _voies()
    ch["yaw_rate_deg_s"] = [0.0] * len(ch["t"])
    assert "understeer" not in _types(_detecter(ch))


def test_hors_piste_et_au_pas_rien_n_est_nomme():
    ch = _voies()
    ch["track_surface"] = [0 if 60 <= t < 80 else 3 for t in ch["t"]]
    assert not _tour(_detecter(ch))
    ch = _voies(speed_kmh=[(0, 20), (20, 20)])
    assert not _tour(_detecter(ch))


def test_voies_absentes():
    """Télémétrie 1.0 sans .ibt : pédales seulement, l'équilibre n'est pas inventé. Sans force latérale
    non plus, un freinage est nommé sans parler du virage."""
    ch = _voies(slip=[(8, 0), (8.2, 5), (9, 5), (9.2, 0)])
    for k in list(ch):
        if k.startswith(("yaw", "velocity", "lf_", "rf_", "lr_", "rr_")):
            del ch[k]
    assert _types(_detecter(ch)) == ["straight_braking", "trail_braking", "clean_throttle"]
    del ch["lat_accel_g"], ch["long_accel_g"]
    m = _tour(_detecter(ch))
    assert [x["kind"] for x in m] == ["straight_braking", "clean_throttle"]
    assert m[0]["measures"]["at_limit"] is None


@pytest.mark.parametrize("absente, attendu", [("throttle", ["straight_braking", "trail_braking"]), ("brake", [])])
def test_pedale_absente(absente, attendu):
    """Une pédale qu'iRacing ne donne pas n'est pas une pédale jamais touchée : ni roue libre, ni lever de pied."""
    ch = _voies()
    del ch[absente]
    assert _types(_detecter(ch)) == attendu
    passage = pilotage.passages(ch, LONGUEUR, [{"n": 4, "debut_s": 60.0, "fin_s": 80.0}], VIRAGES)[0]
    assert passage["min_speed_kmh"] == 90 and passage.get("coast_s") is None and passage.get("lift_m") is None


# ---------------------------------------------------------------- dans pilotage.json

@pytest.fixture(scope="module")
def course(tmp_path_factory):
    racine = tmp_path_factory.mktemp("techniques")
    r = synthetique.ecrire(racine)
    return r, telemetrie.analyser_dossier(r["dossier"], dossier_ibt=r["ibt"].parent)


def test_ecrites_dans_pilotage_et_conformes_au_schema(course):
    from jsonschema import Draft202012Validator
    r, doc = course
    assert doc["techniques"] and {m["track"] for m in doc["techniques"]} >= {"brake", "throttle"}
    assert DRIVING.load(r["dossier"])["techniques"] == doc["techniques"]
    schema = json.loads(DRIVING.schema.read_text(encoding="utf-8"))
    assert schema["properties"]["techniques"]["items"]["properties"]["kind"]["enum"] == list(TECHNIQUES)
    strict = json.loads(json.dumps(schema["properties"]["techniques"]))
    strict["items"]["additionalProperties"] = strict["items"]["properties"]["measures"]["additionalProperties"] = False
    dessinees = _detecter(_voies(slip=[(8, 0), (8.2, 5), (9, 5), (9.2, 0)], lf=[(6, 1), (6.05, .6), (6.3, .6), (6.35, 1)]))
    for moments in (doc["techniques"], dessinees):
        assert not [e.message for e in Draft202012Validator(strict).iter_errors(moments)]


def test_ancien_fichier_relu_et_recalcule(course, tmp_path):
    """Un pilotage.json 1.0 se lit (techniques : null) et n'est plus à jour. Une télémétrie 1.0 est
    relue dans son .ibt s'il est là, gardée telle quelle sinon."""
    r, _ = course
    d = tmp_path / "courses" / "ancienne"
    shutil.copytree(r["dossier"], d)
    assert telemetrie.a_jour(d)
    vieux = DRIVING.load(d)
    del vieux["techniques"]
    DRIVING.path(d).write_text(json.dumps({**vieux, "version": "1.0"}), encoding="utf-8")
    assert DRIVING.load(d)["techniques"] is None and not telemetrie.a_jour(d)

    from iretro.formats import write_json
    telem = {**extraction.charger(d), "version": "1.0", "race": "gardee"}
    write_json(TELEMETRY.path(d), telem, compact=True)
    telemetrie.analyser_dossier(d, dossier_ibt=tmp_path / "vide", racine=tmp_path)
    assert extraction.charger(d)["race"] == "gardee" and DRIVING.load(d)["techniques"]
    telemetrie.analyser_dossier(d, dossier_ibt=r["ibt"].parent, racine=tmp_path)
    assert extraction.charger(d)["version"] == TELEMETRY.version and extraction.charger(d)["race"] != "gardee"


def test_la_telemetrie_gardee_n_est_jamais_amputee(course, tmp_path):
    """Course répartie sur deux .ibt dont un a été effacé, ou .ibt devenu illisible : on garde l'extraction 1.0."""
    from iretro.formats import write_json
    r, _ = course
    d = tmp_path / "courses" / "deux_fichiers"
    shutil.copytree(r["dossier"], d)
    telem = {**extraction.charger(d), "version": "1.0", "race": "gardee"}
    deux = {**telem, "sources": telem["sources"] + [{**telem["sources"][0], "file": "efface.ibt"}]}
    write_json(TELEMETRY.path(d), deux, compact=True)
    telemetrie.analyser_dossier(d, dossier_ibt=r["ibt"].parent, racine=tmp_path)
    assert extraction.charger(d)["race"] == "gardee"

    write_json(TELEMETRY.path(d), telem, compact=True)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(extraction, "extraire", lambda *a, **k: (_ for _ in ()).throw(OSError("verrouillé")))
        telemetrie.analyser_dossier(d, dossier_ibt=r["ibt"].parent, racine=tmp_path)
    assert extraction.charger(d)["race"] == "gardee"
