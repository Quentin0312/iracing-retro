"""Une voiture dont la connexion est instable disparaît du replay quelques instants, puis reparaît plus loin : elle n'a pas
cessé de rouler. Vu au Red Bull Ring (course 4) : absente la moitié du temps, elle me double, et rien ne le disait.

Dans ces courses simulées, la vitesse varie de 40 % le long du tour : avancée en ligne droite pendant son absence, une
voiture serait loin de sa vraie place."""
import pytest

from iretro import events, simulate, trace as tr
from iretro.events.laps import Proximity
from iretro.events.neighbours import apart_m, gap_s
from iretro.simulate import Car, Scenario

S = 30.0
ME, OTHER = 1, 2
PASSES = [(S, 21.0), (200, 21.0), (220, 19.0)]   # elle me rattrape et me double, à 210 s


def race(gaps, absent=(), pit=(), player=ME, **kw):
    """Moi à 20 s du premier, l'autre voiture d'après ses points clés, et ses absences du replay."""
    cars = [Car("Léo Leader", "1", [(S, 0.0)]), Car("Moi", "42", [(S, 20.0)]),
            Car("Rémi Gros", "3", list(gaps), absent=list(absent), pit=list(pit)), Car("Inès Faure", "66", [(S, 40.0)])]
    trace = tr.from_rows(*simulate.generate(Scenario(cars=cars, player=player, start_s=S, laps=5, **kw)))
    return trace, events.find_race(trace)


def found(trace, *kinds):
    return [e for e in events.document(trace)["events"] if e["kind"] in kinds]


@pytest.mark.parametrize("absent", [
    [(209, 211.5)],                                         # pendant qu'elle passe
    [(203, 206), (206.5, 209), (209.4, 212), (213, 216)],   # et presque tout le temps autour
])
def test_elle_me_double_pendant_une_absence(absent):
    (e,) = found(race(PASSES, absent)[0], "overtaken", "overtake")
    assert (e["kind"], e["opponent"]["car_idx"], e["counted"]) == ("overtaken", OTHER, True)
    assert e["peak_s"] == pytest.approx(210, abs=1) and (e["position_before"], e["position_after"]) == (2, 3)
    # vu de sa place à elle : la même chose, dans l'autre sens
    (e,) = found(race(PASSES, absent, player=OTHER)[0], "overtaken", "overtake")
    assert (e["kind"], e["opponent"]["car_idx"]) == ("overtake", ME) and e["peak_s"] == pytest.approx(210, abs=1)


@pytest.mark.parametrize("since", range(100, 190, 9))
def test_une_absence_n_invente_pas_de_depassement(since):
    """9 s d'absence à 0,2 s devant moi, partout sur le tour : elle reparaît devant moi, elle ne m'a pas laissé passer."""
    trace, r = race([(S, 19.8)], [(since, since + 9)])
    assert not found(trace, "overtake", "overtaken")
    ks = range(trace.index_at(since - 1), trace.index_at(since + 10))
    assert any(not trace.valid(OTHER, k) for k in ks) and all(gap_s(trace, r, OTHER, k) > 0 for k in ks)


def test_un_depassement_attend_qu_on_revoie_la_voiture():
    """Supposée devant pendant son absence, elle reparaît derrière : elle ne m'a pas doublé."""
    trace, _ = race([(S, 20.4)], [(150, 159)])
    seen = trace.path(OTHER)
    k0, k1 = trace.index_at(152), trace.index_at(157)
    trace._path[OTHER] = [d + 0.02 if k0 <= k <= k1 else d for k, d in enumerate(seen)]
    assert not found(trace, "overtake", "overtaken")


def spin(at_s, gap):
    """Une seconde presque arrêtée à `at_s` : la voiture y perd 3 s."""
    return [(S, gap), (at_s, gap), (at_s + 3, gap + 3.0)]


@pytest.mark.parametrize("absent", [[], [(199, 204)], [(196, 205)]])
def test_un_tete_a_queue_cache_par_une_absence_n_est_pas_un_vrai_depassement(absent):
    """1 s devant moi, elle perd 3 s pendant qu'on ne la voit pas : je n'ai pas doublé, elle est partie à la faute."""
    (e,) = found(race(spin(200, 19.0), absent)[0], "overtake", "overtaken")
    assert (e["kind"], e["counted"], e["tags"]) == ("overtake", False, ["opponent_in_trouble"])


@pytest.mark.parametrize("absent", [[], [(193, 202.5)], [(195, 204)], [(199, 206)]])
def test_place_perdue_dans_ma_faute_meme_si_l_autre_est_perdue_de_vue(absent):
    """Je pars en tête-à-queue avec une voiture 0,3 s derrière moi, perdue de vue : c'est là qu'elle passe, pas avant."""
    cars = [Car("Léo Leader", "1", [(S, 0.0)]), Car("Moi", "42", spin(200, 20.0)),
            Car("Rémi Gros", "3", [(S, 20.3)], absent=absent), Car("Inès Faure", "66", [(S, 40.0)])]
    trace = tr.from_rows(*simulate.generate(Scenario(cars=cars, player=ME, start_s=S, laps=5)))
    (e,) = found(trace, "overtaken", "overtake")
    assert (e["kind"], e["counted"], e["tags"]) == ("overtaken", False, ["during_my_incident"]) and e["caused_by"]


@pytest.mark.parametrize("at_s,lost,back", [(160, 7, 2), (168, 8, 1), (210, 2, 7), (210, 1, 8)])
def test_les_places_se_lisent_quand_on_voit_les_deux_voitures(at_s, lost, back):
    """Perdue de vue juste avant de me doubler, ou revue bien après : 2e avant, 3e après."""
    passes = [(S, 21.0), (at_s - 10, 21.0), (at_s + 10, 19.0)]
    (e,) = found(race(passes, [(at_s - lost, at_s + back)])[0], "overtaken", "overtake")
    assert (e["position_before"], e["position_after"]) == (2, 3)


def test_une_absence_ne_coupe_pas_une_bataille():
    """16 s à moins de 1 s, dont 4 s sans la voir : deux moitiés trop courtes pour être chacune une bataille."""
    close = [(S, 24.0), (150, 24.0), (152, 20.6), (166, 20.6), (168, 24.0)]
    battles = [found(race(close, absent)[0], "battle") for absent in ([], [(157, 161)])]
    assert [len(b) for b in battles] == [1, 1]
    whole, cut = (b[0]["details"]["duration_s"] for b in battles)
    assert cut == pytest.approx(whole, abs=0.6)


@pytest.mark.parametrize("player", [ME, OTHER])   # vu de ma place, puis de celle de la voiture qui clignote
def test_cote_a_cote_pendant_une_absence(player):
    beside = [(S, 24.0), (150, 24.0), (155, 20.02), (163, 20.02), (168, 24.0)]
    whole, cut = (found(race(beside, absent, player=player)[0], "side_by_side") for absent in ([], [(157, 160)]))
    assert len(whole) == len(cut) == 1
    assert cut[0]["end_s"] - cut[0]["start_s"] == pytest.approx(whole[0]["end_s"] - whole[0]["start_s"], abs=0.6)


def test_l_air_libre_ne_revient_pas_pendant_une_absence():
    trace, r = race([(S, 20.5)], [(150, 156)])
    assert all(Proximity(trace).near(k, 1.0, r.ref_lap_s) for k in range(trace.index_at(145), trace.index_at(160)))


def test_perdue_de_vue_au_stand_ou_pour_de_bon_elle_n_est_plus_en_piste():
    trace, r = race([(S, 20.5)], [(155, 158), (300, 1e9)], pit=[(150, 170)])
    for t in (156, 305):
        k = trace.index_at(t)
        assert trace.path(OTHER)[k] is None and gap_s(trace, r, OTHER, k) is None and not trace.on_track(OTHER, k, filled=True)


def test_un_contact_se_juge_sur_une_place_vraiment_vue():
    trace, r = race([(S, 20.02)], [(150, 153)])
    k = trace.index_at(151)
    assert gap_s(trace, r, OTHER, k) == pytest.approx(-0.02, abs=0.01) and apart_m(trace, r, OTHER, k) is None
    assert apart_m(trace, r, OTHER, trace.index_at(148)) == pytest.approx(-1, abs=1)


def test_un_seul_arret_au_stand_pour_une_voiture_garee_qui_clignote():
    """Garées pour de bon à leur stand, deux voitures y comptaient trois et quatre arrêts (Red Bull Ring, courses 1 et 4)."""
    trace, _ = race([(S, 25.0), (150, 25.0), (1000, 875.0)], [(160, 165), (200, 260), (300, 303)], pit=[(150, 1e9)])
    (stop,) = events.document(trace)["pit_stops"]
    assert stop["car_idx"] == OTHER and stop["retired"] and stop["entry_s"] == pytest.approx(150, abs=0.5)


def test_deux_arrets_restent_deux_meme_sans_l_avoir_revue_en_piste():
    """Perdue de vue tout un tour, elle est de nouveau au stand : elle a roulé entre-temps."""
    trace, _ = race([(S, 25.0), (150, 25.0), (175, 45.0)], [(170, 290)], pit=[(150, 175), (280, 300)], lap_lag_samples=0)
    stops = events.document(trace)["pit_stops"]
    assert [round(x["entry_s"], -1) for x in stops] == [150, 290]


def test_perdue_de_vue_a_la_sortie_des_stands_elle_n_a_pas_abandonne():
    trace, _ = race([(S, 25.0), (150, 25.0), (175, 45.0)], [(170, 178)], pit=[(150, 175)])
    (stop,) = events.document(trace)["pit_stops"]
    assert not stop["retired"] and stop["exit_s"] == pytest.approx(178, abs=0.5) and stop["position_after"] == 4


def test_un_seul_releve_entre_deux_absences():
    """Revue un instant entre deux absences : sa vitesse se lit sur ce qui précède, et les deux se comblent."""
    t = [0.5 * k for k in range(14)]
    dist = [0.01 * k for k in range(14)]
    seen = [None if k in (4, 5, 6, 8, 9, 10) else d for k, d in enumerate(dist)]
    assert tr.without_blinks(t, seen) == pytest.approx(dist)
