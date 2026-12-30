"""Décisions de Quentin du 21/12/2026 sur les écarts du tableau des événements détectés (onglet
« Écarts à trancher ») : un test par règle de détection changée.

- N°5 : un tête-à-queue est toujours un incident (tests de `test_events.py` et `test_highlights.py`) ;
- N°13 : détection dès que chaque voiture a pris son rythme, sans les 20 s fixes après le départ ;
- N°15 : une seule fenêtre autour de ma faute, de la perte de contrôle au retour au rythme ;
- N°17 : la place gagnée sur la voiture que j'ai touchée fait partie de mon contact ;
- N°18 : « en difficulté » avec le seuil de l'incident évité (2 s perdues ou moins de 30 %) ;
- N°19 : les dégâts sont notés aussi après un contact, la faute suivante en est la suite ;
- N°20 : réaction inconnue traitée comme une réaction, partout ;
- N°12 : ma réaction se mesure jusqu'à ce que je passe la voiture, pas seulement là où elle a perdu le
  contrôle (course 9 du 21/12, tour 7 : gros freinage en ligne droite, jugé « sans réaction ») ;
- N°22 (décision du 22/12) : une faute à 0,0 s perdue que iRacing n'a pas notée n'est pas un événement.

Lancer : python -m pytest tests/test_ecarts_detection.py
"""
import pytest

from iretro import events, simulate, trace as tr
from iretro.events import reaction, verdict
from iretro.events import Event, Settings
from iretro.events.causes import link_causes
from iretro.events.faults import follows_damage
from iretro.events.impacts import count_points

S = 30.0
# Rémi, 0,2 s devant moi, ralentit (15 %) puis part en tête-à-queue ; je suis alors contre lui et j'y pars aussi
HIT_REMI = [(S, 1.0), (400, 1.0), (401, 1.15), (404, 8.0), (1000, 8.0)]


def course(me, others, player=1, me_off=()):
    """Une course simulée : Léo en tête loin devant, moi (voiture 1), puis les voitures `others`
    (nom, retard, sorties de piste)."""
    cars = [simulate.Car("Léo Leader", "1", [(S, 0.0), (1000, 0.0)]),
            simulate.Car("Moi", "42", me, off_track=list(me_off))]
    cars += [simulate.Car(name, str(10 + i), gaps, off_track=list(off)) for i, (name, gaps, off) in enumerate(others)]
    header, rows = simulate.generate(simulate.Scenario(cars=cars, player=player, start_s=S))
    return tr.from_rows(header, rows)


def of(doc, kind, car=None):
    return [e for e in doc["events"] if e["kind"] == kind and (car is None or (e["opponent"] or {}).get("car_idx") == car)]


# ---------------------------------------------------------------- N°18 : voiture en difficulté

def test_voiture_qui_sort_un_peu_large_est_un_vrai_depassement():
    # Rémi, 0,2 s devant, met deux roues dehors 1 s et y perd 0,5 s ; je le passe dans la foulée
    remi = [(S, 1.8), (400, 1.8), (402.5, 2.3), (1000, 2.3)]
    doc = events.document(course([(S, 2.0), (1000, 2.0)], [("Rémi Gros", remi, [(400, 401)])]))
    (over,) = of(doc, "overtake", 2)
    assert over["counted"] is True and "opponent_in_trouble" not in over["tags"]
    assert over["caused_by"] is None


def test_voiture_en_perdition_reste_en_difficulte():
    remi = [(S, 1.0), (400, 1.0), (404, 8.0), (1000, 8.0)]   # tête-à-queue : 7 s perdues
    doc = events.document(course([(S, 2.0), (1000, 2.0)], [("Rémi Gros", remi, [(400, 404)])]))
    (over,) = of(doc, "overtake", 2)
    assert over["counted"] is False and "opponent_in_trouble" in over["tags"]


def test_seuil_de_la_voiture_en_difficulte_dans_les_reglages():
    doc = events.document(course([(S, 2.0), (1000, 2.0)], [("Rémi Gros", [(S, 1.0), (1000, 1.0)], [])]))
    assert doc["settings"]["in_trouble_lost_s"] == 2.0 and doc["settings"]["in_trouble_ratio"] == 0.3
    assert "start_grace_s" not in doc["settings"]
    assert {"pressure_gap_s", "pressure_share", "contested_gap_s", "contested_loss_s"} <= set(doc["settings"])


# ---------------------------------------------------------------- N°13 : dès le départ

def test_faute_juste_apres_le_depart_detectee():
    # tête-à-queue 8 s après le départ, avant les 20 s qu'on attendait jusqu'ici
    me = [(S, 2.0), (S + 8, 2.0), (S + 12, 7.0), (1000, 7.0)]
    doc = events.document(course(me, [("Rémi Gros", [(S, 20.0), (1000, 20.0)], [])], me_off=[(S + 8, S + 12)]))
    (inc,) = [e for e in doc["events"] if e["kind"] == "incident" and abs(e["peak_s"] - (S + 8)) < 3]
    assert "lost_control" in inc["tags"]


def test_pas_de_faute_au_demarrage_avant_d_avoir_pris_son_rythme():
    t = course([(S, 2.0), (1000, 2.0)], [("Rémi Gros", [(S, 20.0), (1000, 20.0)], [])])
    s = Settings()
    race = events.find_race(t)
    from iretro.events.slowdowns import anomalies, at_pace_s
    paced = at_pace_s(t, t.player, t.index_at(race.start_s), s)
    assert paced is not None and paced - race.start_s < 5
    assert all(a["start"] >= paced for a in anomalies(t, race, t.player, s))


# ---------------------------------------------------------------- N°15, N°17, N°20 : les causes

def test_detection_au_plus_tard_20_s_apres_le_depart():
    # ma voiture ne prend jamais son rythme (90 % pendant 1 s) : on cherche quand même après 20 s
    t = course([(S, 2.0), (1000, 2.0)], [("Rémi Gros", [(S, 20.0), (1000, 20.0)], [])])
    s = Settings(onset_ratio=5.0)   # rythme impossible à atteindre
    race = events.find_race(t)
    from iretro.events.slowdowns import at_pace_s
    assert at_pace_s(t, t.player, t.index_at(race.start_s), s) is None
    s2 = Settings(onset_ratio=5.0, slow_ratio=5.0)   # tout est « lent » : une anomalie dès 20 s
    from iretro.events.slowdowns import anomalies
    (first, *_) = anomalies(t, race, t.player, s2)
    assert abs(first["start"] - (race.start_s + s2.pace_max_s)) < 0.5


def ev(typ, peak, opponent=None, window=None, reaction_=None, tags=()):
    return Event(typ, peak - 5, peak + 5, peak, 50, opponent=opponent, incident_window=window,
                 my_reaction=reaction_, tags=list(tags))


def test_une_seule_fenetre_autour_de_ma_faute():
    faute = ev("off_track", 100, window=(100.0, 108.0))
    pendant = ev("overtaken", 107.5, opponent=3)
    apres = ev("overtaken", 110.0, opponent=4, tags=["during_my_incident"])   # ancienne fenêtre du montage
    link_causes([faute, pendant, apres])
    assert pendant.caused_by is faute and pendant.counted is False
    assert apres.caused_by is None and apres.counted is True


def test_place_gagnee_sur_la_voiture_touchee_fait_partie_du_contact():
    contact = ev("incident", 100, opponent=2, window=(99.0, 104.0), tags=["probable_contact"])
    passe = ev("overtake", 103.0, opponent=2, window=(98.0, 103.0), reaction_=reaction.REACTION)
    autre = ev("overtake", 103.0, opponent=5)   # une autre voiture passée au même moment : rien à voir
    link_causes([contact, passe, autre])
    assert passe.caused_by is contact and passe.my_reaction == reaction.CONTACT and passe.counted is False
    assert autre.caused_by is None and autre.counted is True


def test_contact_contredit_par_le_verdict_la_place_reste_une_esquive():
    # avant-après du 21/12, course 4 avec le verdict : iRacing ne note qu'une sortie de piste dans mon
    # tour (pas de contact voiture) ; le verdict prime, la place gagnée n'est pas celle d'un contact
    contact = ev("incident", 100, opponent=2, window=(99.0, 104.0), tags=["probable_contact"])
    contact.evidence["iracing_events"] = ["off_track"]
    passe = ev("overtake", 103.0, opponent=2, window=(98.0, 103.0), reaction_=reaction.REACTION)
    link_causes([contact, passe])
    assert passe.caused_by is None and passe.my_reaction == reaction.REACTION
    contact.evidence["iracing_events"] = ["car_contact", "off_track"]
    passe = ev("overtake", 103.0, opponent=2, window=(98.0, 103.0), reaction_=reaction.REACTION)
    link_causes([contact, passe])
    assert passe.caused_by is contact and passe.my_reaction == reaction.CONTACT


def test_verdict_pose_sur_mon_contact_probable_avant_link_causes(monkeypatch):
    # verdict.qualify_contacts note le verdict du tour sur mon contact probable, que link_causes lit
    from iretro.events import verdict
    t = course([(S, 1.2), (1000, 1.2)], [])
    for noted, expected in ((["off_track"], reaction.REACTION), (["car_contact"], reaction.CONTACT)):
        monkeypatch.setattr(verdict, "laps_of_car", lambda trace, doc, car, n=noted: [(0.0, 1e9, {"events": n})])
        contact = ev("incident", 100, opponent=2, window=(99.0, 104.0), tags=["probable_contact"])
        passe = ev("overtake", 103.0, opponent=2, window=(98.0, 103.0), reaction_=reaction.REACTION)
        assert verdict.qualify_contacts(t, [contact, passe], {"any": "doc"})
        assert contact.evidence["iracing_events"] == noted
        link_causes([contact, passe])
        assert passe.my_reaction == expected


def test_place_gagnee_sur_la_voiture_touchee_sans_qu_elle_soit_en_perdition():
    contact = ev("incident", 100, opponent=2, window=(99.0, 104.0), tags=["probable_contact"])
    passe = ev("overtake", 102.0, opponent=2)
    link_causes([contact, passe])
    assert passe.caused_by is contact and passe.counted is False


def test_reaction_inconnue_comme_une_reaction():
    evite = ev("avoidance", 100, opponent=2, window=(100.0, 104.0), reaction_=None)
    passe_moi = ev("overtaken", 103.0, opponent=3)   # je lève (sans qu'on puisse le mesurer), Inès passe
    link_causes([evite, passe_moi])
    assert passe_moi.caused_by is evite and passe_moi.counted is False


# ---------------------------------------------------------------- N°19 : dégâts après un contact

def test_degats_notes_apres_un_contact():
    # je touche Rémi en perdition, puis je reste lent (voiture abîmée) pendant plus de 20 s
    me = [(S, 1.2), (400.9, 1.2), (404, 7.9), (430, 10.9), (1000, 10.9)]
    doc = events.document(course(me, [("Rémi Gros", HIT_REMI, [(400, 404)])], me_off=[(401, 404)]))
    (inc,) = [e for e in doc["events"] if e["kind"] == "incident" and abs(e["peak_s"] - 400) < 3]
    assert {"probable_contact", "damage"} <= set(inc["tags"])
    assert inc["details"]["pace_after_pct"] < 93


def test_suite_des_degats_voiture_encore_lente_et_sans_autre_cause():
    # avant-après du 21/12, course 4 : une faute n'est la suite des dégâts que si la voiture est encore
    # lente juste avant, et sans nouveau contact (qui a sa propre cause)
    s = Settings()
    choc = Event("incident", 100, 115, 105, 80, tags=["probable_contact", "damage"])

    def faute(tags=(), before=None, peak=183):
        return Event("mistake", peak - 3, peak + 3, peak, 80, tags=list(tags), details={"pace_before_pct": before})

    assert follows_damage(choc, faute(before=88), 95.0, s)
    assert follows_damage(choc, faute(), 95.0, s)                       # rythme inconnu : encore lente
    assert not follows_damage(choc, faute(before=99), 95.0, s)          # rythme retrouvé
    assert not follows_damage(choc, faute(["probable_contact"], before=88), 95.0, s)
    assert not follows_damage(choc, faute(before=88, peak=300), 95.0, s)


def test_petite_faute_avec_contact_probable_est_un_incident():
    # avant-après du 21/12, course 4 : peu de temps perdu, mais une voiture en perdition contre moi
    me = [(S, 1.2), (400.9, 1.2), (402.5, 2.6), (1000, 2.6)]
    doc = events.document(course(me, [("Rémi Gros", HIT_REMI, [(400, 404)])], me_off=[(401, 402.5)]))
    (e,) = [e for e in doc["events"] if "probable_contact" in e["tags"]]
    assert e["kind"] == "incident" and e["details"]["time_lost_s"] < 3


def test_pas_de_degats_si_la_voiture_roulait_deja_aussi_lentement_avant():
    # je roule à 92 % de mon rythme dans le trafic, une petite faute, puis toujours 92 % : pas abîmée
    me = [(S, 1.2), (1000, 1.2)]
    t = course(me, [], me_off=[(200, 201)])
    from iretro.events.slowdowns import anomalies
    race = events.find_race(t)
    sp = t.speed(t.player)
    for k in range(t.index_at(180), t.index_at(230)):    # 92 % de 180 s à 230 s, faute comprise
        if sp[k] is not None:
            sp[k] *= 0.92
    (a,) = [x for x in anomalies(t, race, t.player, Settings()) if abs(x["start"] - 200) < 3]
    assert a["pace_before"] is not None and a["pace_before"] < 0.95
    assert not a["damage"]


def test_events_json_1_5_lu_tel_quel_et_a_refaire():
    from iretro.formats import EVENTS
    doc = EVENTS.check({"format": "iretro.events", "version": "1.5", "sources": ["replay"], "laps": [],
                        "settings": {"start_grace_s": 20.0},
                        "events": [{"id": "e01", "kind": "overtake", "counted": False, "my_reaction": None}]})
    assert doc["events"][0]["counted"] is False and EVENTS.version == "1.21"


# ---------------------------------------------------------------- N°12 : ma réaction, jusqu'au passage

# Rémi perd le contrôle à 400 s, roule encore 4 s presque normalement, puis s'arrête presque plus loin
REMI_ROULE_ENCORE = [(S, 1.2), (400, 1.2), (404, 2.0), (409, 5.0), (412, 7.0), (1000, 7.0)]


def test_je_leve_seulement_en_le_rejoignant_plus_loin_c_est_une_reaction():
    # je lève à 407,5 s, plus de 4 s après être arrivé là où il a perdu le contrôle, juste avant de le passer
    me = [(S, 4.6), (407.5, 4.6), (408.5, 5.3), (1000, 5.3)]
    doc = events.document(course(me, [("Rémi Gros", REMI_ROULE_ENCORE, [])]))
    (av,) = of(doc, "avoidance", 2)
    assert av["my_reaction"] == "reaction" and av["cost_s"] >= 0.4
    (over,) = of(doc, "overtake", 2)
    assert over["my_reaction"] == "reaction" and over["caused_by"] == av["id"]


def test_je_le_rejoins_plus_loin_sans_lever_reste_sans_reaction():
    doc = events.document(course([(S, 4.6), (1000, 4.6)], [("Rémi Gros", REMI_ROULE_ENCORE, [])]))
    assert not of(doc, "avoidance", 2)
    (near,) = of(doc, "nearby_incident", 2)
    assert near["my_reaction"] == "none"


# ---------------------------------------------------------------- contact probable (22/12/2026)
# Mesuré sur les courses 1 à 8 face au verdict d'iRacing : 11 fautes étiquetées, 3 vrais contacts.

def my_faults(t):
    return [e for e in events.document(t)["events"] if e["kind"] in ("incident", "off_track", "mistake")]


def test_roues_dehors_sans_perdre_de_vitesse_pas_un_contact():
    # course 7, tour 6 : je sors large à côté d'une voiture sans ralentir, iRacing ne note rien
    (e,) = my_faults(course([(S, 2.0), (1000, 2.0)], [("Rémi Gros", [(S, 1.95), (1000, 1.95)], [])],
                            me_off=[(400, 401)]))
    assert e["kind"] == "off_track" and not e["tags"] and e["opponent"] is None


def test_voiture_a_plus_d_une_longueur_pas_un_contact():
    # course 3, tour 3 : je pars à la faute derrière une voiture qui continue, 5 à 10 m devant moi
    (e,) = my_faults(course([(S, 2.0), (400, 2.0), (404, 8.0), (1000, 8.0)],
                            [("Rémi Gros", [(S, 1.8), (1000, 1.8)], [])]))
    assert e["kind"] == "incident" and e["tags"] == ["lost_control"] and e["opponent"] is None


def test_voiture_presque_arretee_que_je_croise_pas_un_contact():
    # course 3, tour 3 : je passe une voiture en tête-à-queue, l'écart défile sans ralentir, je pars à la faute
    me = [(S, 2.0), (401.6, 2.0), (407, 7.0), (1000, 7.0)]
    remi = [(S, 1.0), (400, 1.0), (404, 4.8), (1000, 4.8)]
    (e,) = my_faults(course(me, [("Rémi Gros", remi, [])]))
    assert "probable_contact" not in e["tags"] and e["opponent"] is None


def test_voiture_arretee_que_je_percute_est_un_contact():
    # j'arrive à pleine vitesse sur une voiture presque arrêtée et je m'arrête contre elle
    me = [(S, 2.0), (401, 2.0), (407, 7.9), (1000, 7.9)]
    remi = [(S, 1.0), (400, 1.0), (407, 7.9), (1000, 7.9)]
    faults = my_faults(course(me, [("Rémi Gros", remi, [])]))
    (e,) = [e for e in faults if "probable_contact" in e["tags"]]
    assert e["opponent"]["car_idx"] == 2


def test_contact_juge_en_metres_avec_la_longueur_du_circuit():
    from iretro.events.neighbours import apart_m
    t = course([(S, 2.0), (1000, 2.0)], [("Rémi Gros", [(S, 1.9), (1000, 1.9)], [])])
    race, k = events.find_race(t), t.index_at(400)
    assert t.lap_length_m is None            # longueur inconnue : 40 m/s de moyenne
    unknown = apart_m(t, race, 2, k)
    t.lap_length_m = race.ref_lap_s * 60     # circuit rapide, 60 m/s de moyenne
    assert unknown > 0 and abs(apart_m(t, race, 2, k) - 1.5 * unknown) < 0.01


def test_contact_ne_d_un_autre_incident_contredit_par_le_verdict(monkeypatch):
    # l'autre avait perdu le contrôle avant moi (réaction « contact ») ; iRacing ne note aucun contact dans mon tour
    from iretro.events import verdict
    t = course([(S, 1.2), (1000, 1.2)], [])
    monkeypatch.setattr(verdict, "laps_of_car", lambda trace, doc, car: [(0.0, 1e9, {"events": ["lost_control"]})])
    contact = ev("incident", 100, opponent=2, window=(99.0, 104.0), tags=["probable_contact"], reaction_=reaction.CONTACT)
    passe = ev("overtake", 103.0, opponent=2, window=(98.0, 103.0), reaction_=reaction.REACTION)
    verdict.qualify_contacts(t, [contact, passe], {"any": "doc"})
    link_causes([contact, passe])
    assert contact.my_reaction is None and passe.caused_by is None


# ---------------------------------------------------------------- N°22 : faute sans coût

def wide(monkeypatch, noted, me=((S, 2.0), (1000, 2.0)), others=(), points=None, off=((400, 401),), until=600):
    """Je mets les roues dehors à 400 s (`off`) ; `noted` : ce qu'iRacing a noté dans ce tour (None : pas de verdict) ;
    `points` : ceux que compte ma télémétrie, {instant: points} (None : pas de télémétrie), enregistrée jusqu'à `until`."""
    laps = [] if noted is None else [(0.0, 10_000.0, {"n": 1, "events": noted})]
    monkeypatch.setattr(verdict, "laps_of_car", lambda trace, doc, car: laps if car == trace.player else [])
    return events.document(course(list(me), list(others), me_off=list(off)), telemetry=None if points is None else counter(points, until))


def counter(points, until=600):
    """Ma télémétrie depuis 300 s, dix relevés par seconde, avec son compteur : {instant: points ajoutés}."""
    t = [300 + k / 10 for k in range((until - 300) * 10)]
    return {"t": t, "lap_pct": [None] * len(t), "incident_count": [sum(n for at, n in points.items() if at <= x) for x in t]}


def test_faute_sans_cout_ni_note_d_iracing_n_est_pas_un_evenement(monkeypatch):
    assert [e["kind"] for e in wide(monkeypatch, [])["events"]] == ["start"]


@pytest.mark.parametrize("noted", [["off_track"], None])
def test_faute_sans_cout_notee_ou_sans_verdict_reste(monkeypatch, noted):
    (off,) = of(wide(monkeypatch, noted), "off_track")
    assert off["details"]["time_lost_s"] == 0


SPIN = ((S, 2.0), (400, 2.0), (404, 8.0), (1000, 8.0))


@pytest.mark.parametrize("points, me, kinds", [
    ({}, None, []), ({450: 1}, None, []),                                  # rien de compté pour la faute : pas un événement
    ({400.5: 1}, None, ["off_track"]), ({400.5: 2}, None, ["incident"]),
    ({402.5: 2}, None, ["incident"]), ({398: 1}, None, ["off_track"]),     # compté un peu après mon retour, ou un peu avant
    ({400.5: 1}, SPIN, ["off_track"]), ({400.5: 2}, SPIN, ["incident"]),   # tête-à-queue compté comme une sortie de piste
    ({}, SPIN, ["incident"])])                                             # une faute qui coûte reste ce qu'en dit le replay
def test_sans_verdict_le_compteur_de_ma_telemetrie(monkeypatch, points, me, kinds):
    faults = [e for e in wide(monkeypatch, None, *([me] if me else []), points=points)["events"] if e["kind"] in verdict.MY_FAULTS]
    assert [e["kind"] for e in faults] == kinds
    for e in faults:
        assert e["sources"] == ["replay"] + ["telemetry"] * bool(points)
        assert e["details"].get("replay_kind") == ({"off_track": "incident", "incident": "off_track"}[e["kind"]]
                                                   if (me, e["kind"]) in ((SPIN, "off_track"), (None, "incident")) else None)


def test_le_verdict_d_iracing_passe_avant_le_compteur(monkeypatch):
    assert of(wide(monkeypatch, ["off_track"], points={}), "off_track")


def test_un_trou_de_la_telemetrie_ne_retire_pas_une_faute(monkeypatch):
    """L'enregistrement s'arrête pendant la faute : rien ne dit qu'iRacing n'a pas compté la sortie."""
    assert of(wide(monkeypatch, None, points={}, until=401), "off_track") and not of(wide(monkeypatch, None, points={}), "off_track")


def test_un_trou_pendant_la_faute_laisse_l_avis_du_replay():
    """Un point vu, puis l'enregistrement coupé : le reste de l'enchaînement est peut-être dans le trou."""
    channels = counter({400.5: 1, 403: 1})
    keep = [k for k, t in enumerate(channels["t"]) if not 401 < t < 404]
    spin = ev("incident", 400, window=(400.0, 408.0))
    count_points([spin], {key: [values[k] for k in keep] for key, values in channels.items()}, Settings())
    assert spin.counted_points is None
    count_points([spin], channels, Settings())
    assert [r.points for r in spin.counted_points] == [1, 1]


def test_deux_sorties_de_pres_une_seule_comptee(monkeypatch):
    """Le point est celui de la première : la seconde, à 0,0 s et sans point à elle, n'est pas un événement."""
    offs = of(wide(monkeypatch, None, points={400.8: 1}, off=[(400, 401), (405.3, 406.3)]), "off_track")
    assert [int(e["peak_s"]) for e in offs] == [400]
    assert len(of(wide(monkeypatch, None, points={400.8: 1, 405.8: 1}, off=[(400, 401), (405.3, 406.3)]), "off_track")) == 2


def judged(points, *faults, known=()):
    """Le type et les preuves de chacune de mes fautes, d'après le seul compteur de ma télémétrie."""
    count_points(list(known), counter(points), Settings())
    count_points(list(faults), counter(points), Settings(), known)
    verdict.qualify_faults(course([(S, 2.0), (1000, 2.0)], []), list(faults), None, known)
    return [(e.iracing_type or e.type, e.evidence.get("iracing_events")) for e in faults]


OFF, LOST = ("off_track", ["off_track"]), ("incident", ["lost_control"])


def test_un_point_ne_juge_qu_une_faute():
    """Celle qui commence au plus près, à 3 s au plus ; un écart avant son début pèse double."""
    def faults():
        return ev("off_track", 400, window=(400.0, 401.0)), ev("mistake", 404.5, window=(404.5, 407.0))

    assert judged({401.5: 2}, *faults()) == [LOST, ("mistake", None)]              # juste après la première
    assert judged({403.5: 1}, *faults()) == [("off_track", None), OFF]             # juste avant la seconde
    assert judged({400.5: 1, 405: 2}, *faults()) == [OFF, LOST]
    assert judged({396: 2, 411: 2}, *faults()) == [("off_track", None), ("mistake", None)]         # ni l'une ni l'autre
    # la seconde commence avant mon retour au rythme après la première : à chacune le point compté à son début, même un peu avant
    for at, seen in ((400.8, [LOST, ("mistake", None)]), (404.2, [("mistake", None), LOST]), (405, [("mistake", None), LOST])):
        assert judged({at: 2}, ev("mistake", 400, window=(400.0, 406.0)), ev("mistake", 404.5, window=(404.5, 407.0))) == seen
    assert judged({400.8: 2}, ev("mistake", 400, window=(400.0, 401.0)), ev("mistake", 401.5, window=(401.5, 404.0))) == [LOST, ("mistake", None)]


def test_deux_points_en_deux_fois():
    """Deux sorties de piste, ou une perte de contrôle comptée en deux temps (1 puis 2) ? Le compteur ne le dit pas : un incident
    du replay le reste, une sortie de piste ou une erreur est une sortie de piste. Dans la même faute ou dans deux qui se suivent."""
    for points in ({400.5: 1, 402: 1}, {400.5: 1, 404.5: 1}):
        for kind, seen in (("incident", ("incident", ["off_track"])), ("off_track", OFF), ("mistake", OFF)):
            assert judged(points, ev(kind, 400, window=(400.0, 408.0))) == [seen]
    for kind, seen in (("off_track", OFF), ("incident", ("incident", ["off_track"]))):
        assert judged({401.5: 1, 404.2: 1}, ev("off_track", 400, window=(400.0, 401.0)), ev(kind, 404, window=(404.0, 405.0))) == [OFF, seen]
    assert judged({400.2: 1, 401: 1, 402: 2}, ev("off_track", 400, window=(400.0, 402.0))) == [("incident", ["off_track", "lost_control"])]


def contact(peak, *window):
    return ev("incident", peak, window=window, tags=["probable_contact"])


@pytest.mark.parametrize("points", [{405: 4}, {404.6: 2, 405: 2}])
def test_un_contact_compte_ne_fait_qu_un_incident(points):
    """Ses points sont à la faute qui le porte (`impacts.qualify_impacts`), jamais à la sortie de piste d'à côté : celle-ci, à
    0,0 s et sans point à elle, n'est pas un événement."""
    hit, off = contact(398, 398.0, 406.0), ev("off_track", 404.5, window=(404.5, 408.0))
    off.details["time_lost_s"] = 0.0
    assert judged(points, hit, off) == [("incident", None), ("off_track", None)]
    assert verdict.costless_faults(course([(S, 2.0), (1000, 2.0)], []), [hit, off], None) == [off]
    for at in (400.8, 401.8):   # la sortie comptée avant un choc nu garde son point (1, puis 3 de plus)
        hit, off = contact(402, 402.0, 402.0), ev("off_track", 400, window=(400.0, 401.0))
        assert judged({at: 1, 402.3: 3}, hit, off) == [("incident", None), OFF]
    # une voiture tout près d'après le replay, mais 2 points comptés : ils sont à cette faute-là, pas à la sortie d'avant
    hit, off = contact(400, 400.0, 405.0), ev("off_track", 396, window=(396.0, 397.0))
    assert judged({399.8: 2}, hit, off) == [("incident", None), ("off_track", None)]


def test_un_contact_plus_tot_dans_la_course_ne_change_rien():
    assert judged({320: 4, 400.5: 2}, contact(320, 320.0, 320.0), ev("off_track", 400, window=(400.0, 402.0))) == [("incident", None), LOST]


def test_ce_que_le_compteur_ne_juge_pas():
    """Un contact léger ne vaut aucun point : le compteur ne contredit pas un contact probable. Un incident que seul un
    marqueur du replay signale en est souvent un : il ne change que si un point est compté à cet instant, à 3 s près."""
    assert judged({400: 1}, contact(400, 399.0, 404.0)) == [("incident", None)]
    assert judged({392: 1, 405: 1}, ev("incident", 400)) == [("incident", None)]
    assert judged({401: 1}, ev("incident", 400)) == [OFF]


def test_virage_rate_et_compte_par_iracing():
    """Un point compté dans le virage est le sien, même si j'ai fait une autre faute dans le tour (celle-ci garde les siens)."""
    def scene():
        return ev("mistake", 450, window=(445.0, 455.0)), ev("off_track", 400, window=(400.0, 401.0))

    corner, off = scene()
    assert judged({400.5: 1, 452: 1}, corner, known=[off]) == [OFF]
    corner, off = scene()
    assert judged({400.5: 1}, corner, known=[off]) == [("mistake", None)] and len(off.counted_points) == 1


def test_faute_qui_coute_reste_une_erreur_meme_non_notee(monkeypatch):
    doc = wide(monkeypatch, [], me=[(S, 2.0), (400, 2.0), (402, 3.0), (1000, 3.0)])
    (e,) = of(doc, "mistake")
    assert e["details"]["time_lost_s"] > 0


def test_place_perdue_pendant_une_faute_retiree_est_un_vrai_depassement(monkeypatch):
    remi = [("Rémi Gros", [(S, 2.3), (399, 2.3), (402, 1.8), (1000, 1.8)], [])]
    (over,) = of(wide(monkeypatch, [], others=remi), "overtaken", 2)
    assert over["counted"] is True and over["caused_by"] is None and "during_my_incident" not in over["tags"]
    (over,) = of(wide(monkeypatch, ["off_track"], others=remi), "overtaken", 2)
    assert over["counted"] is False        # la faute reste : la place en fait partie


def test_faute_retiree_ne_renumerote_pas_les_autres(monkeypatch):
    # un dépassement après la faute : même id avec et sans elle, moments.json y renvoie
    remi = [("Rémi Gros", [(S, 1.5), (600, 1.5), (604, 2.6), (1000, 2.6)], [])]
    kept, dropped = (wide(monkeypatch, noted, others=remi) for noted in (["off_track"], []))
    assert len(dropped["events"]) == len(kept["events"]) - 1
    (a,), (b,) = of(kept, "overtake", 2), of(dropped, "overtake", 2)
    assert a["id"] == b["id"] and b["id"] > of(kept, "off_track")[0]["id"]


def test_incident_evite_cache_par_une_faute_retiree(monkeypatch):
    # je mets les roues dehors, sans rien perdre, quand Rémi part en tête-à-queue 2 s devant moi
    remi = [("Rémi Gros", [(S, 0.5), (398, 0.5), (402, 8.0), (1000, 8.0)], [(398, 402)])]
    around = ("avoidance", "nearby_incident")
    kept, dropped = (wide(monkeypatch, noted, others=remi) for noted in (["off_track"], []))
    assert not [e for e in kept["events"] if e["kind"] in around]
    (e,) = [e for e in dropped["events"] if e["kind"] in around]
    assert e["opponent"]["car_idx"] == 2
    assert e["id"] not in {x["id"] for x in kept["events"] if x["kind"] not in ("attack", "defense", "side_by_side")}


def test_numero_d_une_faute_retiree_n_est_pas_repris(monkeypatch):
    # la faute a le dernier numéro du montage ; le côte à côte qui suit ne le prend pas
    remi = [("Rémi Gros", [(S, 2.3), (598, 2.3), (600, 2.05), (620, 2.05), (660, 9.0), (1000, 9.0)], [])]
    kept, dropped = (wide(monkeypatch, noted, others=remi) for noted in (["off_track"], []))
    gone = of(kept, "off_track")[0]["id"]
    assert of(dropped, "side_by_side") and gone not in {e["id"] for e in dropped["events"]}
