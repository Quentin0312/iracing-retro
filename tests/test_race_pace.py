"""Ma place au rythme face à ma place à l'arrivée (iretro/pace.py)."""
from iretro import pace


def _car(idx, lap_s, *, laps=5, car_class=1, **fields):
    tours = [{"n": n, "temps_s": lap_s + (20 if n == 1 else 0), "stand": False} for n in range(1, laps + 1)]
    return {"car_idx": idx, "classe_id": car_class, "tours": tours, **fields}


def _race(cars, finish=1):
    return {"pilote": {"car_idx": 0}, "resultat": {"arrivee": finish}, "voitures": cars}


def test_ma_place_au_rythme():
    assert pace.places(_race([_car(0, 61), _car(1, 60), _car(2, 62)], finish=3)) == {"finish": 3, "pace": 2}
    assert pace.places(_race([_car(0, 60), _car(1, 60), _car(2, 59)]))["pace"] == 2, "à égalité, la même place"


def test_ni_le_depart_ni_le_stand_ni_un_tour_rate_ne_comptent():
    me = _car(0, 60, laps=6)
    me["tours"][2].update(stand=True, temps_s=95)
    me["tours"][3]["temps_s"] = 80
    me["tours"][4]["temps_s"] = None
    assert pace.places(_race([me, _car(1, 61)]))["pace"] == 1, "les tours 2, 4 et 6 : un raté sur trois ne compte pas"
    assert pace.places(_race([me, _car(1, 61)]))["pace"] == 1


def test_un_pilote_vite_arrete_n_est_pas_classe():
    assert pace.places(_race([_car(0, 61), _car(1, 58, laps=3), _car(2, 62)]))["pace"] == 1
    assert pace.places(_race([_car(0, 61, laps=2), _car(1, 62)], finish=9)) == {"finish": 9, "pace": None}


def test_un_pilote_parti_avant_la_pluie_n_est_pas_plus_rapide():
    """La pluie arrive au tour 6 et coûte 12 s : le pilote 1, plus lent que moi mais parti avant elle, n'a que des tours au sec."""
    cars = [_car(0, 100, laps=10), _car(1, 101, laps=5), _car(2, 99, laps=10), _car(3, 99, laps=5), _car(4, 90, laps=3)]
    for car in cars:
        for lap in car["tours"][5:]:
            lap["temps_s"] += 12
    race = _race(cars) | {"conditions": {"wet_track_pct": 50.0}}
    assert pace.places(race)["pace"] == 3, "derrière les pilotes 2 et 3 ; le 4 n'a que deux tours comptés"


def test_a_plusieurs_classes_la_place_est_celle_de_ma_classe():
    cars = [_car(0, 61, arrivee_classe_officielle=2), _car(1, 50, car_class=2), _car(2, 60)]
    assert pace.places(_race(cars, finish=3)) == {"finish": 2, "pace": 2}
    # résultats d'iRacing provisoires dans le replay : l'ordre d'arrivée calculé, dans ma classe
    cars = [_car(0, 61, arrivee=3), _car(1, 50, car_class=2, arrivee=1), _car(2, 60, arrivee=2), _car(3, 62, arrivee=4)]
    assert pace.places(_race(cars, finish=3))["finish"] == 2


def test_ma_voiture_absente():
    assert pace.places(_race([_car(1, 60)])) == {"finish": None, "pace": None}
