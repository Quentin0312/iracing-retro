"""Ce que vaut une de mes belles actions (`iretro.actions.rank`) : les places gagnées et gardées, puis le temps
côte à côte. Demande de Quentin du 23/12 : une bataille où il reste derrière n'est pas le moment de la semaine."""
from iretro import actions

LAP = 100.0


def event(n, kind, peak, car=None, before=4.0, after=4.0, **more):
    return {"id": f"e{n:02d}", "kind": kind, "start_s": peak - before, "end_s": peak + after, "peak_s": peak,
            "opponent": None if car is None else {"car_idx": car}, "tags": [], "details": {}, "caused_by": None, **more}


def passed(n, peak, car, **more):
    return event(n, "overtake", peak, car, 8.0, counted=True, **more)


def repassed(n, peak, car, **more):
    return event(n, "overtaken", peak, car, 8.0, counted=True, **more)


def side(n, start, end, car):
    return {**event(n, "side_by_side", end, car), "start_s": start, "end_s": end}


def fought(n, peak, car):
    """Un dépassement après 2 s côte à côte."""
    return passed(n, peak, car), side(50 + n, peak - 2, peak, car)


def ranked(*events, finish_s=900.0):
    doc = {"events": list(events), "race": {"ref_lap_s": LAP, "finish_s": finish_s}}
    return {m["id"]: m for m in actions.rank(doc)}


def test_une_place_gardee_un_tour_ou_jusqu_a_l_arrivee_compte():
    got = ranked(*fought(1, 200, 1), repassed(2, 301, 1),      # repris après plus d'un tour : gardée
                 *fought(3, 400, 2), repassed(4, 490, 2),      # repris avant un tour : non
                 *fought(5, 880, 3))                           # à 20 s de l'arrivée, jamais repris : gardée
    assert {i: m["places_won"] for i, m in got.items()} == {"e01": 1, "e03": 0, "e05": 1}


def test_une_place_rendue_dans_ma_faute_n_est_pas_gardee():
    got = ranked(*fought(1, 200, 1), event(2, "incident", 240), repassed(3, 243, 1, caused_by="e02"))
    assert got["e01"]["places_won"] == 0


def test_sans_arrivee_il_faut_voir_un_tour_entier():
    assert ranked(*fought(1, 200, 1), event(2, "incident", 250), finish_s=None)["e01"]["places_won"] == 0
    assert ranked(*fought(1, 200, 1), event(2, "incident", 350), finish_s=None)["e01"]["places_won"] == 1


def test_une_place_donnee_ne_compte_pas():
    """Il a calé sur la grille ou s'est élargi : je le passe sans jamais avoir été à côté de lui."""
    got = ranked(passed(1, 200, 1), side(2, 150, 160, 1))     # leur côte à côte, 40 s plus tôt, n'y est pour rien
    assert got["e01"]["places_won"] == 0


def test_une_remontee_compte_toutes_ses_places_et_se_montre_en_entier():
    got = ranked(*fought(1, 200, 1), *fought(2, 214, 2), *fought(3, 245, 3))
    assert [got[i]["places_won"] for i in ("e01", "e02", "e03")] == [2, 1, 1]
    assert got["e01"]["clip"] == (191.0, 220.0)      # jusqu'au 2e dépassement ; le 3e est trop loin


def test_une_place_gagnee_vaut_mieux_qu_une_longue_bataille_perdue():
    """Le cas du Red Bull Ring : longue bataille côte à côte, il me repasse ; puis je le passe pour de bon."""
    battle = event(1, "battle", 300, 1, 200, 60, children=["e02"], tags=["last_lap"], score=100, details={"position_changes": 7})
    got = ranked(battle, side(2, 290, 305, 1), repassed(3, 303, 1), passed(4, 420, 1), side(5, 412, 419, 1))
    assert got["e01"]["places_won"] == -1 and got["e04"]["places_won"] == 1
    assert max(got.values(), key=actions.worth)["id"] == "e04"


def test_a_places_egales_le_plus_long_cote_a_cote():
    """Seulement avec la voiture passée, et sans compter deux fois le même instant."""
    got = ranked(passed(1, 200, 1), side(2, 193, 199, 1), side(3, 195, 200, 1), side(4, 190, 201, 9),
                 passed(5, 400, 2), side(6, 398, 400, 2))
    assert got["e01"]["side_by_side_s"] == 7.0 and got["e05"]["side_by_side_s"] == 2.0
    assert max(got.values(), key=actions.worth)["id"] == "e01"


def test_sans_evenement():
    assert actions.rank(None) == [] and actions.rank({"events": []}) == []


def test_l_extrait_de_la_semaine_montre_la_preparation_et_la_fin():
    """Le virage d'avant, puis la voiture passée rangée derrière moi (Quentin, 23/12)."""
    def clip(*events):
        return ranked(*events)["e01"]["clip"]
    me = passed(1, 200, 1)
    assert clip(me) == (193.0, 204.0)                                      # passée d'un coup
    assert clip(me, side(2, 197, 203, 1)) == (190.0, 209.0)                # 7 s avant le côte à côte, 6 s après
    assert clip(me, side(2, 180, 220, 1)) == (188.0, 210.0)                # 12 s avant de passer et 10 s après au plus
    assert clip(me, side(2, 197, 199, 1), side(3, 202, 203, 1)) == (190.0, 209.0)   # la même passe d'armes
    assert clip(me, side(2, 170, 185, 1)) == (193.0, 204.0)                # un côte à côte d'avant, sans lien
    assert clip(me, side(2, 197, 203, 1), event(4, "off_track", 211)) == (190.0, 207.0)   # avant ma faute
    assert clip(me, side(2, 197, 203, 2)) == (193.0, 204.0)                # une autre voiture


def test_l_extrait_va_jusqu_a_la_sortie_du_virage_qui_suit():
    """Au freinage, il pourrait encore reprendre sa place (Quentin, 23/12)."""
    def end(*apexes):
        doc = {"events": [passed(1, 200, 1), side(2, 197, 203, 1)], "race": {"ref_lap_s": LAP, "finish_s": 900.0}}
        return actions.rank(doc, list(apexes))[0]["clip"][1]
    assert end() == end(201.0) == 209.0          # le virage du côte à côte n'est pas celui d'après
    assert end(205.0) == 209.0                   # déjà montré
    assert end(211.8, 230.0) == 213.3
    assert end(212.5) == 209.0                   # trop loin : on attendrait


def test_une_faute_n_est_ni_dans_la_remontee_ni_avant():
    got = ranked(*fought(1, 200, 1), event(2, "off_track", 208, before=2, after=1), *fought(3, 214, 2))
    assert got["e01"]["places_won"] == 1 and got["e01"]["clip"] == (191.0, 206.0)
    assert ranked(event(2, "off_track", 191, before=1, after=2), *fought(1, 200, 1))["e01"]["clip"][0] == 193.0


def test_une_place_reprise_a_celui_qui_vient_de_me_passer_n_est_pas_gagnee():
    assert ranked(repassed(2, 193, 1), *fought(1, 200, 1))["e01"]["places_won"] == 0


def test_un_depart_garde_ne_compte_jamais_comme_une_perte():
    start = event(1, "start", 100, before=5, after=90, details={"places_first_lap": 2})
    assert ranked(start, repassed(2, 110, 1))["e01"]["places_won"] == 0


def test_mon_arret_au_stand_met_fin_a_la_place():
    doc = {"events": fought(1, 200, 1), "race": {"ref_lap_s": LAP, "finish_s": 900.0}, "player": {"car_idx": 9}}
    def won(car, entry):
        return actions.rank(dict(doc, pit_stops=[{"car_idx": car, "entry_s": entry}]))[0]["places_won"]
    assert (won(9, 240), won(9, 350), won(4, 240)) == (0, 1, 1)


def test_un_abandon_ne_fait_pas_oublier_les_tours_sans_evenement():
    doc = {"events": fought(1, 200, 1), "race": {"ref_lap_s": LAP, "finish_s": None}, "laps": [{"n": 1, "start_s": 100, "end_s": 800}]}
    assert actions.rank(doc)[0]["places_won"] == 1


def test_une_place_prise_presque_sans_cote_a_cote_est_donnee():
    """Il part seul dans le gravier : une demi-seconde à côté de lui, à une tout autre vitesse (Red Bull Ring)."""
    assert ranked(passed(1, 200, 1), side(2, 199.5, 200, 1))["e01"]["places_won"] == 0
    assert ranked(passed(1, 200, 1), side(2, 195, 195.6, 1), side(3, 199.5, 200, 1))["e01"]["places_won"] == 1


def test_un_duel_qui_tourne_mal_juste_apres_finit_mal():
    def well(*events):
        return ranked(*events)["e01"]["ends_well"]
    duel = fought(1, 200, 1)                                             # l'extrait finit à 206
    assert well(*duel)
    assert not well(*duel, repassed(2, 217, 1)) and well(*duel, repassed(2, 230, 1))
    assert well(*duel, repassed(2, 217, 5))                              # un autre pilote
    assert not well(*duel, repassed(3, 290, 1), event(2, "off_track", 212))
    assert well(*duel, event(2, "off_track", 212))                       # la place, elle, est gardée


def test_un_virage_rate_seul_ne_gache_pas_une_action():
    """Une petite erreur d'après l'analyse (`corner`) n'a pas le poids d'une vraie faute."""
    assert actions.is_fault(event(1, "mistake", 100.0)) and actions.is_fault(event(1, "off_track", 100.0))
    assert not actions.is_fault(event(1, "mistake", 100.0, corner="V5"))


def test_une_place_gagnee_en_evitant_reste_belle_si_la_sortie_de_piste_la_reprend():
    dodge = passed(1, 200, 1, position_before=10, position_after=9) | {"counted": False, "my_reaction": "reaction"}
    off = event(2, "off_track", 202, position_before=9, position_after=12, caused_by="e01")
    assert "e01" in ranked(dodge, off)


def test_deux_voitures_passees_d_un_coup_une_seule_action():
    """Red Bull Ring, 22/12 : deux voitures passées en 0,3 s, le même extrait s'enchaînait deux fois dans Mes moments."""
    both = {"position_before": 12, "position_after": 10}
    alone = ranked(passed(1, 200.0, 1, **both), passed(2, 200.3, 2, **both), side(3, 198.0, 200.0, 2))
    assert list(alone) == ["e02"]                      # celle passée côte à côte
    apart = ranked(passed(1, 200.0, 1, position_before=12, position_after=11), passed(2, 203.0, 2, position_before=11, position_after=10))
    assert list(apart) == ["e01", "e02"]
