"""Tests des arrêts aux stands et de l'action en sortie, sur des courses simulées.

Course de 10 tours (départ 30 s, tour de 90 s). Les arrêts coûtent environ
25 s : le retard de la voiture sur la référence grimpe pendant qu'elle est
dans la voie des stands.
"""
from iretro import highlights, simulate, trace as tr
from iretro.simulate import Car, Scenario

S = 30.0


def run(cars, player):
    header, rows = simulate.generate(Scenario(cars=cars, player=player, start_s=S))
    return highlights.detect(tr.from_rows(header, rows))


def exits(result):
    return [m for m in result["moments"] if m["type"] == "sortie_stand"]


def filler():
    """Voitures loin de tout, pour avoir un peloton."""
    return [Car("Léo Leader", "1", [(S, 0.0), (1000, 0.0)]),
            Car("Inès Faure", "66", [(S, 40.0), (1000, 40.0)])]


def test_je_ressors_au_contact_et_je_repasse():
    # Je m'arrête vers 400 s ; Rémi, 24 s derrière moi avant l'arrêt, est 0,6 s
    # devant moi à ma sortie ; plus rapide, je le repasse ~15 s plus tard.
    cars = filler() + [
        Car("Moi", "42", [(S, 2.0), (395, 2.0), (425, 26.6), (440, 26.0), (470, 23.0), (1000, 23.0)],
            pit=[(395, 425)]),
        Car("Rémi Gros", "3", [(S, 26.0), (1000, 26.0)]),
    ]
    r = run(cars, player=2)
    (m,) = exits(r)
    assert m["opponent"]["car_idx"] == 3
    assert m["details"]["echange"] == "gagne"
    assert "mon_arret" in m["tags"] and "attaque" in m["tags"]
    assert 425 <= m["peak_s"] <= 460
    assert m["start_s"] < 425 < m["end_s"]
    assert m["details"]["places_arret"] is not None
    assert all(p["group"] not in ("Pit Lane",) for c in r["clips"] for p in c["camera_plan"])
    (st,) = [p for p in r["pit_stops"] if p["car_idx"] == 2]
    assert 394 <= st["entry_s"] <= 397 and 424 <= st["exit_s"] <= 427
    assert st["position_before"] == 2 and st["position_after"] == 3 and st["places"] == -1  # Rémi devant à la sortie
    assert not [x for x in r["moments"] if x["type"] == "incident"], "le passage au stand n'est pas un incident"
    assert "je ressors 0.6 s derrière Rémi Gros" in m["description"] and "je passe devant" in m["description"]
    assert not [x for x in r["moments"] if x["type"] == "depassement_gagne"], "dépassement déjà raconté par la sortie"


def test_je_ressors_devant_et_je_defends():
    # Je ressors 0,4 s devant Rémi, qui reste dans mes roues 20 s sans passer.
    cars = filler() + [
        Car("Moi", "42", [(S, 2.0), (395, 2.0), (425, 25.6), (1000, 25.6)], pit=[(395, 425)]),
        Car("Rémi Gros", "3", [(S, 26.0), (440, 26.0), (450, 26.2), (460, 27.5), (1000, 30.0)]),
    ]
    (m,) = exits(run(cars, player=2))
    assert m["details"]["echange"] is None
    assert "defense" in m["tags"]
    assert m["camera"]["group"] == "Far Chase"
    assert "bataille sans échange" in m["description"]


def test_arret_sans_personne_autour_pas_de_moment():
    cars = filler() + [
        Car("Moi", "42", [(S, 2.0), (395, 2.0), (425, 27.0), (1000, 27.0)], pit=[(395, 425)]),
        Car("Rémi Gros", "3", [(S, 15.0), (1000, 15.0)]),
    ]
    r = run(cars, player=2)
    assert exits(r) == []
    (st,) = [p for p in r["pit_stops"] if p["car_idx"] == 2]
    assert st["exit_action"] is None
    assert st["places"] == -1  # Rémi passe devant pendant l'arrêt


def test_adversaire_ressort_juste_derriere_moi():
    # Rémi s'arrête et ressort 0,5 s derrière moi, puis me passe.
    cars = filler() + [
        Car("Moi", "42", [(S, 30.0), (1000, 30.0)]),
        Car("Rémi Gros", "3", [(S, 5.0), (495, 5.0), (525, 30.5), (535, 30.3), (560, 28.0), (1000, 28.0)],
            pit=[(495, 525)]),
    ]
    r = run(cars, player=2)
    (m,) = exits(r)
    assert "sortie_adversaire" in m["tags"]
    assert m["opponent"]["car_idx"] == 3
    assert m["details"]["echange"] == "perdu"
    assert "ressort des stands 0.5 s derrière moi" in m["description"]
    # le dépassement à la sortie n'est pas compté comme un dépassement ordinaire en piste juste au croisement
    assert m["position_before"] == 2 and m["position_after"] == 3


def test_demo_aucune_sortie_de_stand():
    # Hugo rentre au stand devant moi mais ressort loin : rien à montrer.
    r = highlights.detect(tr.from_rows(*simulate.generate(simulate.demo_scenario())))
    assert exits(r) == []
    hugo = [p for p in r["pit_stops"] if p["car_idx"] == 7]
    assert len(hugo) == 1 and hugo[0]["exit_action"] is None and hugo[0]["places"] < 0
