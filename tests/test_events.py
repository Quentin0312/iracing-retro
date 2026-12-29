"""Tests de la brique des événements (iretro/events/) : seule détection de l'outil.

Étape 1 de la centralisation : les détecteurs ont été déplacés de highlights.py sans changer le
résultat. Les moments forts sont donc exactement les événements, filmés ; events.json les écrit
avec des noms anglais, sans laisser passer un nom français.

Lancer : python -m pytest tests/test_events.py
"""
import json
import shutil
from pathlib import Path

import pytest

from iretro import course_data, events, highlights, simulate, trace as tr
from iretro.events import reaction, verdict as verdict_module
from iretro.events.causes import contact_confirmed, link_causes
from iretro.events.event import Event
from iretro.events.impacts import contacts
from iretro.events.settings import Settings
from iretro.formats import COURSE, EVENTS

DONNEES = Path(__file__).resolve().parent / "donnees" / "oulton_park"
# noms anglais d'events.json pour chaque nom de moments.json (tables du montage, `highlights.names.legacy`)
KINDS = {v: k for k, v in highlights.MOMENT_TYPES.items()}
TAGS = {v: k for k, v in highlights.MOMENT_TAGS.items()}
DETAILS = {v: k for k, v in highlights.MOMENT_DETAILS.items()}


@pytest.fixture(scope="module", params=["oulton_park", "demo"])
def trace(request):
    if request.param == "oulton_park":
        return tr.load(DONNEES / "trace.jsonl.gz")
    header, rows = simulate.generate(simulate.demo_scenario())
    return tr.from_rows(header, rows)


def test_un_evenement_par_moment_fort(trace):
    """Le montage lit events.json (étape 4) : chaque moment fort renvoie à son événement
    (`event_id`), dont il garde le type, les instants, le score, l'adversaire et les places. Les
    événements non filmés : l'incident proche sans réaction de ma part (règle 1), l'attaque et la
    défense probables, le côte à côte."""
    doc = events.document(trace)
    moments = highlights.detect(trace, events=doc)["moments"]
    evs = {e["id"]: e for e in doc["events"]}
    assert len({m["event_id"] for m in moments}) == len(moments) > 0
    filmed = {m["event_id"] for m in moments}
    assert all(e["kind"] in ("nearby_incident", "attack", "defense", "side_by_side")
               for i, e in evs.items() if i not in filmed)
    for m in moments:
        e = evs[m["event_id"]]
        assert e["kind"] == KINDS[m["type"]]
        assert (e["start_s"], e["end_s"], e["peak_s"], e["lap"], e["score"]) == \
            (m["start_s"], m["end_s"], m["peak_s"], m["lap"], m["score"])
        assert e["opponent"] == m["opponent"]
        assert (e["position_before"], e["position_after"]) == (m["position_before"], m["position_after"])
        battle = m["type"] == "bataille"   # rôle donné par ses moments (règle 4)
        assert [TAGS[t] for t in m["tags"] if not (battle and t in ("attaque", "defense"))] == \
            [t for t in e["tags"] if not (e["kind"] == "incident" and t == "probable_contact")]
        # `pieces` : lu par le montage pour choisir ses passages, absent de moments.json
        legacy = [k for k in e["details"] if k not in reaction.EVIDENCE_KEYS and k != "pieces"]
        assert legacy == [DETAILS[k] for k in m["details"] if not (battle and k == "role")]


def test_le_montage_ne_detecte_rien(trace, monkeypatch):
    """Avec events.json, highlights ne relance aucune détection (une seule par course)."""
    doc = events.document(trace)
    monkeypatch.setattr(events.output, "detect_events", lambda *a, **k: pytest.fail("détection relancée"))
    monkeypatch.setattr(highlights.document, "events_document", lambda *a, **k: pytest.fail("détection relancée"))
    assert highlights.detect(trace, events=doc)["moments"]


def test_aucun_nom_francais_dans_events_json(trace):
    doc = events.document(trace)
    for e in doc["events"]:
        assert e["kind"] in (*highlights.MOMENT_TYPES, "nearby_incident", "attack", "defense", "side_by_side")
        assert all(t in highlights.MOMENT_TAGS for t in e["tags"]), e["tags"]
        assert all(k in highlights.MOMENT_DETAILS or k in reaction.EVIDENCE_KEYS or k == "pieces" for k in e["details"]), list(e["details"])
        french = {v for k, v in highlights.MOMENT_VALUES.items() if k != v}
        assert not any(v in french for v in e["details"].values() if isinstance(v, str))
    for st in doc["pit_stops"]:
        assert (st.get("exit_action") or {}).get("exchange") in (None, "gained", "lost")


def test_chaque_type_de_moment_a_son_nom_anglais():
    assert set(highlights.MOMENT_TYPES.values()) == set(highlights.LABELS)


def test_chaque_nom_de_la_detection_a_son_nom_dans_moments_json(trace):
    """Le montage traduit chaque nom de la brique (anglais) dans ceux de moments.json : aucun nom
    anglais ne doit y passer tel quel."""
    for m in highlights.detect(trace)["moments"]:
        assert m["type"] in highlights.LABELS
        assert all(t in highlights.MOMENT_TAGS.values() for t in m["tags"]), m["tags"]
        assert all(k in highlights.MOMENT_DETAILS.values() for k in m["details"]), list(m["details"])


def test_reglages_de_detection_partages_avec_le_montage():
    s = highlights.Settings(battle_gap_s=0.8, cam_back_s=0.4)
    assert isinstance(s, events.Settings) and s.battle_gap_s == 0.8
    doc = events.document(tr.load(DONNEES / "trace.jsonl.gz"), settings=s)
    assert doc["settings"]["battle_gap_s"] == 0.8 and "cam_back_s" not in doc["settings"]


def test_events_json_ecrit_par_sa_seule_etape(tmp_path):
    d = tmp_path / "courses" / "oulton"
    d.mkdir(parents=True)
    shutil.copy(DONNEES / "trace.jsonl.gz", d / "trace.jsonl.gz")
    course_data.extraire(d, say=lambda *_: None)
    assert not EVENTS.path(d).exists(), "l'extraction n'écrit pas events.json"
    assert course_data.is_up_to_date(d), "course.json ne dépend pas d'events.json"
    assert not events.is_up_to_date(d)
    events.build(d, say=lambda *_: None)
    doc = EVENTS.load(d)
    assert (doc["format"], doc["version"]) == (EVENTS.name, EVENTS.version)
    n = len(COURSE.load(d)["moments"])
    # numérotés dans l'ordre ; seul trou : le second morceau de la bataille réunie avec la voiture n° 1
    numbers = sorted(int(e["id"][1:]) for e in doc["events"])
    assert numbers[:n] == [1, 2, 3, 4, *range(6, n + 2)] and len(set(numbers)) == len(numbers)
    assert events.is_up_to_date(d) and course_data.is_up_to_date(d)
    EVENTS.path(d).unlink()   # seuls les événements sont à refaire
    assert not events.is_up_to_date(d) and course_data.is_up_to_date(d)


def test_ligne_de_commande(tmp_path):
    shutil.copy(DONNEES / "trace.jsonl.gz", tmp_path / "trace.jsonl.gz")
    from iretro.events.__main__ import main
    assert main([str(tmp_path)]) == 0
    assert EVENTS.load(tmp_path)["events"]


# ---------------------------------------------------------------- étape 2 : ma réaction, les causes

S = 30.0


def scene(me_gaps, other_gaps, other_off, me_off=()):
    """Rémi (voiture 2) roule devant moi (voiture 1) et part à la faute vers 400 s."""
    cars = [simulate.Car("Léo Leader", "1", [(S, 0.0), (1000, 0.0)]),
            simulate.Car("Moi", "42", me_gaps, off_track=list(me_off)),
            simulate.Car("Rémi Gros", "3", other_gaps, off_track=[other_off]),
            simulate.Car("Inès Faure", "66", [(S, 60.0), (1000, 60.0)])]
    header, rows = simulate.generate(simulate.Scenario(cars=cars, player=1, start_s=S))
    return tr.from_rows(header, rows)


REMI_SPINS = [(S, 1.0), (400, 1.0), (404, 8.0), (1000, 8.0)]


def remi(doc, kind):
    return [e for e in doc["events"] if e["kind"] == kind and (e["opponent"] or {}).get("car_idx") == 2]


def test_sans_reaction_incident_proche_et_place_gagnee_sans_reaction():
    doc = events.document(scene([(S, 2.0), (1000, 2.0)], REMI_SPINS, (400, 404)))
    (near,) = remi(doc, "nearby_incident")
    assert near["my_reaction"] == "none" and near["cost_s"] < 0.2
    assert not remi(doc, "avoidance")
    (over,) = remi(doc, "overtake")
    assert over["my_reaction"] == "none" and over["caused_by"] == near["id"]


def test_je_leve_le_pied_incident_evite():
    me = [(S, 2.0), (400.5, 2.0), (403.5, 2.5), (1000, 2.5)]   # 0,5 s perdues en passant
    doc = events.document(scene(me, REMI_SPINS, (400, 404)))
    (av,) = remi(doc, "avoidance")
    assert av["my_reaction"] == "reaction" and 0.3 <= av["cost_s"] <= 0.8
    assert av["details"]["my_min_speed_pct"] < av["details"]["usual_min_speed_pct"]
    assert av["sources"] == ["replay"]
    (over,) = remi(doc, "overtake")
    assert over["caused_by"] == av["id"] and over["my_reaction"] == "reaction"


def test_un_long_arret_n_est_pas_ma_vitesse_habituelle():
    """Red Bull Ring, 24/12 : presque arrêté 40 s là où j'ai été accroché, mon accident n'était vu que 3 s trop tard."""
    normal, stopped = ([(S, 2.0), (400, 2.0), *more, (1000, 2.0 if not more else 41.0)] for more in ([], [(440, 41.0)]))
    usual, mine = (scene(me, REMI_SPINS, (400, 404)).profile(1) for me in (normal, stopped))
    assert max(abs(a - b) for a, b in zip(usual, mine)) < 0.1 * max(usual)


def on_track(me, remi_gaps=((S, 30.0),), **kw):
    """Moi (voiture 1) et Rémi (voiture 2), dans une course sans autre histoire ; `kw` : mes absences, mes stands."""
    cars = [simulate.Car("Léo Leader", "1", [(S, 0.0)]), simulate.Car("Moi", "42", list(me), **kw),
            simulate.Car("Rémi Gros", "3", list(remi_gaps)), simulate.Car("Inès Faure", "66", [(S, 40.0)])]
    return simulate.generate(simulate.Scenario(cars=cars, player=1, start_s=S))


def my_faults(rows_of):
    return [e for e in events.document(tr.from_rows(*rows_of))["events"] if e["kind"] in ("mistake", "off_track", "incident")]


@pytest.mark.parametrize("lap", [1, 2, 3])
def test_accident_des_premiers_tours(lap):
    """Partie au premier tour, une voiture n'avait pas de vitesse habituelle ; au deuxième, c'était celle de son
    accident : dans les deux cas il passait inaperçu, le mien comme celui d'un autre."""
    at = S + (lap - 0.5) * 90
    crash = [(at, 0.0), (at + 12, 11.0)]   # presque arrêtée 12 s, puis partie
    (mine,) = my_faults(on_track([(S, 2.0), *((t, 2.0 + g) for t, g in crash)], absent=[(at + 12, 1e9)]))
    assert mine["kind"] == "incident" and "lost_control" in mine["tags"] and mine["peak_s"] == pytest.approx(at, abs=1.5)
    assert mine["details"]["time_lost_s"] >= 9

    header, rows = on_track([(S, 2.0)], [(S, 1.0), *((t, 1.0 + g) for t, g in crash)])
    found = events.document(tr.from_rows(header, [r for r in rows if r["SessionTime"] <= at + 12]))["events"]
    (over,) = [e for e in found if e["kind"] == "overtake"]
    assert not over["counted"] and "opponent_in_trouble" in over["tags"]


def test_accident_la_ou_la_seule_voiture_de_ma_classe_a_eu_le_sien():
    """Rémi s'arrête au deuxième tour et abandonne là où je pars au troisième : sa vitesse n'est pas l'habitude."""
    crash = lambda at, me_s: [(at, me_s), (at + 12, me_s + 11.0)]  # noqa: E731
    cars = [simulate.Car("Moi", "42", [(S, 2.0), *crash(S + 225, 2.0)], absent=[(S + 237, 1e9)]),
            simulate.Car("Rémi Gros", "3", [(S, 1.0), *crash(S + 135, 1.0)], absent=[(S + 147, 1e9)])]
    (mine,) = my_faults(simulate.generate(simulate.Scenario(cars=cars, player=0, start_s=S, laps=4)))
    assert mine["kind"] == "incident" and mine["peak_s"] == pytest.approx(S + 225, abs=1.5) and mine["details"]["time_lost_s"] >= 9


def test_gare_a_mon_stand_je_n_evite_plus_rien():
    """Après mon abandon, chaque accident d'une voiture qui passait près de mon stand était un incident évité."""
    parked = [(S, 2.0), (300, 2.0), (1000, 702.0)]                         # à l'arrêt, au stand, depuis 300 s
    remi_spins = [(S, 1.0), (390, 1.0), (394, 5.0), (400, 11.0)]           # une seconde devant mon stand
    doc = events.document(tr.from_rows(*on_track(parked, remi_spins, pit=[(300, 1e9)])))
    assert not [e for e in doc["events"] if e["kind"] in ("avoidance", "nearby_incident")]


LANE = [(400, 433)]     # mon arrêt : entrée dans la voie des stands, sortie


def my_stop(me_s, brake=((397, 0.0), (400, 1.5)), leave=((436, 28.8),)):
    """Mes retards autour de cet arrêt, dont 15 s sur place : je roule à `me_s`, je freine, je repars."""
    return [(S, me_s)] + [(t, me_s + g) for t, g in (*brake, (410, 7.5), (425, 22.5), (433, 27.3), *leave)]


def test_ralentir_pour_mon_arret_n_est_pas_une_faute():
    assert my_faults(on_track(my_stop(10.0), pit=LANE)) == []


def test_faute_juste_avant_mon_arret():
    """Elle garde ses instants et son coût, sans le freinage qui la suit."""
    (mine,) = my_faults(on_track(my_stop(10.0, brake=[(392, 0.0), (394, 1.2), (397, 1.2), (400, 2.7)]), pit=LANE))
    assert mine["kind"] == "mistake" and mine["details"]["time_lost_s"] < 1.5 and mine["peak_s"] == pytest.approx(392, abs=0.5)
    # presque arrêté juste avant d'entrer
    (mine,) = my_faults(on_track(my_stop(5.0, brake=[(393, 0.0), (396, 3.0), (397, 3.1), (400, 4.6)]), pit=LANE))
    assert mine["kind"] == "incident" and "lost_control" in mine["tags"]
    # j'y perds une roue, et je rentre au ralenti
    (mine,) = my_faults(on_track(my_stop(10.0, brake=[(390, 0.0), (393, 2.4), (400, 4.5)]), pit=LANE))
    assert "damage" in mine["tags"]


def test_choc_en_entrant_au_stand_vu_par_la_telemetrie():
    """Dans le replay, il se confond avec mon freinage ; le compteur d'iRacing le date."""
    trace = tr.from_rows(*on_track(my_stop(10.0), [(S, 10.05), (397, 10.05), (400, 11.55), (410, 12.0)], pit=LANE))
    times = [380 + k / 10 for k in range(400)]
    channels = {"t": times, "lap_pct": [None] * len(times), "incident_count": [4 if x >= 398 else 0 for x in times]}
    (hit,) = [e for e in events.document(trace, telemetry=channels)["events"] if e["kind"] == "incident"]
    assert hit["opponent"]["car_idx"] == 2 and "probable_contact" in hit["tags"] and hit["peak_s"] == pytest.approx(398, abs=0.2)
    assert not [e for e in events.document(trace)["events"] if e["kind"] == "incident"]


@pytest.mark.parametrize("brake", [((397, 0.0), (400, 1.5)), ((396, 0.0), (400, 1.0))], ids=["fort", "doux"])
def test_freiner_pour_mon_arret_n_est_pas_une_reaction(brake):
    remi_spins = [(S, 1.0), (395.5, 1.0), (399.5, 4.6), (404, 5.0)]   # j'arrive sur lui 3 à 5 s avant d'entrer
    doc = events.document(tr.from_rows(*on_track(my_stop(2.0, brake), remi_spins, pit=LANE)))
    assert not remi(doc, "avoidance") and not remi(doc, "nearby_incident")


def test_incident_devant_moi_peu_avant_mon_arret():
    """Ma réaction se mesure jusqu'à mon arrêt : je passe Rémi à mon rythme, ou je lève pour l'éviter."""
    def around(spin_s, brake):
        remi_spins = [(S, 1.0), (spin_s, 1.0), (spin_s + 4, 8.0)]
        doc = events.document(tr.from_rows(*on_track(my_stop(2.0, brake), remi_spins, pit=LANE)))
        assert remi(doc, "overtake")[0]["counted"] is False
        return [(e["kind"], e["my_reaction"]) for e in doc["events"] if e["kind"] in ("avoidance", "nearby_incident")]
    assert around(391, [(397, 0.0), (400, 1.5)]) == [("nearby_incident", "none")]
    assert around(388, [(388.5, 0.0), (391, 0.6), (397, 0.6), (400, 2.1)]) == [("avoidance", "reaction")]


def test_ralentir_puis_etre_remorque_n_est_pas_une_entree_au_stand():
    header, rows = on_track([(S, 10.0), (397, 10.0), (400, 11.5)])
    towed = next(r for r in rows if r["SessionTime"] >= 400)["CarIdxLapDistPct"][1]
    for r in rows:
        if r["SessionTime"] >= 400:   # posée à son stand
            r["CarIdxLapDistPct"][1], r["CarIdxTrackSurface"][1], r["CarIdxOnPitRoad"][1] = towed, tr.IN_PIT_STALL, True
    assert [e["kind"] for e in my_faults((header, rows))] == ["mistake"]


def test_je_le_touche_contact():
    # il ralentit devant moi puis part en tête-à-queue ; je suis contre lui et j'y pars aussi
    me = [(S, 1.2), (400.9, 1.2), (404, 7.9), (1000, 7.9)]
    remi_spins = [(S, 1.0), (400, 1.0), (401, 1.15), (404, 8.0), (1000, 8.0)]
    doc = events.document(scene(me, remi_spins, (400, 404), me_off=[(401, 404)]))
    (inc,) = [e for e in doc["events"] if e["kind"] == "incident"]
    assert (inc["opponent"] or {}).get("car_idx") == 2 and inc["my_reaction"] == "contact"
    assert "probable_contact" in inc["tags"]


def test_coup_de_volant_vu_par_la_telemetrie():
    t = scene([(S, 2.0), (1000, 2.0)], REMI_SPINS, (400, 404))
    me = t.player
    ok = [k for k in range(len(t)) if t.dist[me][k] is not None]
    channels = {"t": [t.t[k] for k in ok], "lap_pct": [t.dist[me][k] % 1.0 for k in ok],
                "steering_deg": [40.0 if 401 <= t.t[k] <= 402 else 0.0 for k in ok],
                "brake": [0.0 for _ in ok]}
    doc = events.document(t, telemetry=channels)
    assert doc["sources"] == ["replay", "telemetry"]
    (av,) = remi(doc, "avoidance")
    assert av["my_reaction"] == "reaction" and av["sources"] == ["replay", "telemetry"]
    assert av["details"]["steering_dev_deg"] >= 30
    assert av["cost_s"] < 0.2   # sans la télémétrie, ce coup de volant ne se voyait pas


def test_places_perdues_pendant_mon_erreur_causees_par_elle():
    doc = events.document(tr.load(DONNEES / "trace.jsonl.gz"))
    by_id = {e["id"]: e for e in doc["events"]}
    lost = [e for e in doc["events"] if e["kind"] == "overtaken" and e["lap"] == 5]
    # tour 5 : mon tête-à-queue, incident même sans verdict d'iRacing (écart N°5)
    assert len(lost) == 4 and {by_id[e["caused_by"]]["kind"] for e in lost} == {"incident"}
    assert all("lost_control" in by_id[e["caused_by"]]["tags"] for e in lost)
    # tour 4 : je lève le pied en passant la voiture 6 en perdition, la place gagnée vient de là
    (av,) = [e for e in doc["events"] if e["kind"] == "avoidance"]
    assert av["my_reaction"] == "reaction" and av["details"]["my_min_speed_pct"] < 80
    (over,) = [e for e in doc["events"] if e["kind"] == "overtake"]
    assert over["caused_by"] == av["id"]
    # le second incident du tour 7 est la suite du choc avec dégâts
    after = next(e for e in doc["events"] if "after_damage" in e["tags"])
    assert "damage" in by_id[after["caused_by"]]["tags"]


def test_events_json_1_0_complete_a_la_lecture():
    doc = EVENTS.check({"format": "iretro.events", "version": "1.0", "events": [{"id": "e01", "kind": "start"}]})
    assert doc["version"] == "1.0" and doc["sources"] == ["replay"]
    e = doc["events"][0]
    assert (e["my_reaction"], e["cost_s"], e["caused_by"], e["sources"]) == (None, None, None, ["replay"])


def test_events_json_ancien_fait_refaire_les_evenements_seuls(tmp_path):
    d = tmp_path / "courses" / "oulton"
    d.mkdir(parents=True)
    shutil.copy(DONNEES / "trace.jsonl.gz", d / "trace.jsonl.gz")
    course_data.extraire(d, say=lambda *_: None)
    events.build(d, say=lambda *_: None)
    assert events.is_up_to_date(d)
    old = EVENTS.load(d)
    old["version"] = "1.0"
    EVENTS.path(d).write_text(json.dumps(old))
    assert not events.is_up_to_date(d)
    assert course_data.is_up_to_date(d)


def test_telemetrie_un_freinage_decale_de_quelques_metres_n_est_pas_une_reaction():
    # mes autres tours freinent entre 0,500 et 0,520 du tour ; ce tour-ci 5 m plus tôt (~1 position)
    def lap(t0, brake_from):
        ts = [t0 + i * 0.05 for i in range(400)]                      # 20 s, de 0,45 à 0,55 du tour
        pct = [0.45 + i * 0.00025 for i in range(400)]
        return ts, pct, [1.0 if p >= brake_from else 0.0 for p in pct]
    laps = [lap(100.0, 0.5), lap(200.0, 0.502), lap(300.0, 0.501), lap(400.0, 0.4985)]
    channels = {"t": sum((x[0] for x in laps), []), "lap_pct": sum((x[1] for x in laps), []),
                "brake": sum((x[2] for x in laps), []), "steering_deg": [0.0] * 1600}
    usual = [(100.0, 120.0), (200.0, 220.0), (300.0, 320.0)]
    r = reaction.telemetry_reaction(channels, 400.0, 420.0, usual, steer_deg=15.0, brake=0.3, min_laps=3)
    assert r["reacted"] is False


def test_rien_de_mesurable_reaction_inconnue(monkeypatch):
    monkeypatch.setattr(reaction, "replay_reaction", lambda *a, **k: {})
    t = scene([(S, 2.0), (1000, 2.0)], REMI_SPINS, (400, 404))
    doc = events.document(t)
    (av,) = remi(doc, "avoidance")          # pas « incident proche » : on ne sait pas
    assert av["my_reaction"] is None and av["cost_s"] is None


# ---------------------------------------------------------------- étape 2 : le verdict d'iRacing

MOI, VOISIN = 900010, 900006   # cust_id d'iRacing de Quentin et de la voiture 6 (car_idx 5)


def verdict(**laps):
    """Le verdict officiel d'Oulton Park, avec des tours de Quentin réécrits : verdict(q5=[...])."""
    doc = json.loads((DONNEES / "iracing_laps.json").read_text(encoding="utf-8"))
    me = next(d for d in doc["drivers"] if d["cust_id"] == MOI)
    for lap in me["laps"]:
        if f"q{lap['n']}" in laps:
            lap["events"] = laps[f"q{lap['n']}"]
            lap["incident"] = bool(lap["events"])
    return doc


@pytest.fixture(scope="module")
def oulton():
    return tr.load(DONNEES / "trace.jsonl.gz")


def by_peak(doc, peak):
    return next(e for e in doc["events"] if abs(e["peak_s"] - peak) < 0.5)


def test_verdict_d_iracing_perte_de_controle_est_un_incident(oulton):
    sans = events.document(oulton)
    avec = events.document(oulton, iracing_laps=verdict())
    assert by_peak(sans, 491.26)["kind"] == "incident"   # tête-à-queue : incident même sans verdict (N°5)
    e = by_peak(avec, 491.26)     # tour 5 : iRacing note sortie de piste et perte de contrôle
    assert e["kind"] == "incident" and "replay_kind" not in e["details"]
    assert e["details"]["iracing_events"] == ["off_track", "lost_control"] and "iracing" in e["sources"]
    assert avec["sources"] == ["replay", "iracing"]
    # tour 7 : pas de verdict pour ce tour (course non finie pour iRacing), le replay reste seul
    assert by_peak(avec, 732.06)["kind"] == "incident" and "iracing" not in by_peak(avec, 732.06)["sources"]


def test_verdict_d_iracing_rien_de_note_est_une_erreur(oulton):
    e = by_peak(events.document(oulton, iracing_laps=verdict(q5=[])), 491.26)
    assert e["kind"] == "mistake" and e["details"]["iracing_events"] == []


def test_verdict_d_iracing_sortie_seule(oulton):
    e = by_peak(events.document(oulton, iracing_laps=verdict(q5=["off_track"])), 491.26)
    assert e["kind"] == "off_track" and e["details"]["replay_kind"] == "incident"   # le verdict prime


def test_contact_note_par_iracing_des_deux_cotes(oulton):
    # tour 4 : la voiture 6 note un contact voiture ; si iRacing en notait un pour moi aussi
    doc = events.document(oulton, iracing_laps=verdict(q4=["car_contact"]))
    e = by_peak(doc, 381.13)
    assert e["kind"] == "incident" and e["my_reaction"] == "contact"
    assert by_peak(events.document(oulton, iracing_laps=verdict()), 381.13)["my_reaction"] == "reaction"


def test_contact_note_par_iracing_reaction_inconnue(oulton, monkeypatch):
    monkeypatch.setattr(reaction, "replay_reaction", lambda *a, **k: {})
    e = by_peak(events.document(oulton, iracing_laps=verdict(q4=["car_contact"])), 381.13)
    assert e["kind"] == "incident" and e["my_reaction"] == "contact"


def test_events_json_1_1_lu_tel_quel():
    doc = EVENTS.check({"format": "iretro.events", "version": "1.1", "sources": ["replay"],
                        "events": [{"id": "e01", "kind": "avoidance", "my_reaction": "reaction", "cost_s": 0.4,
                                    "caused_by": None, "sources": ["replay"]}]})
    assert doc["version"] == "1.1" and doc["events"][0]["my_reaction"] == "reaction"


def test_verdict_d_une_autre_course_ignore(oulton):
    doc = verdict()
    doc["subsession_id"] = 1
    assert events.document(oulton, iracing_laps=doc)["sources"] == ["replay"]


# ---------------------------------------------------------------- étape 2 : attaque et défense par moment

@pytest.fixture(scope="module")
def oulton_analysee(tmp_path_factory):
    """Oulton Park extraite puis analysée, puis ses événements calculés (ordre du lot)."""
    from iretro import perf
    root = tmp_path_factory.mktemp("oulton")
    d = root / "courses" / "rf_1600_oulton_park8"
    d.mkdir(parents=True)
    for f in ("trace.jsonl.gz", "iracing_laps.json"):
        shutil.copy(DONNEES / f, d / f)
    course_data.extraire(d, say=lambda *_: None)
    perf.analyser_dossier(d, root)
    events.build(d, say=lambda *_: None)
    return EVENTS.load(d)


def test_id_des_evenements_filmes_ne_dependent_que_du_replay(oulton, oulton_analysee):
    """Le verdict d'iRacing, l'analyse et la télémétrie requalifient les événements filmés sans les
    renuméroter : l'event_id d'un moment (moments.json, course.json) reste celui de son événement
    quand events.json est recalculé avec eux."""
    seul = events.document(oulton)
    filmed = {e["id"]: e for e in seul["events"] if e["kind"] in highlights.FILMED_KINDS | {"nearby_incident"}}
    after = {e["id"]: e for e in oulton_analysee["events"]}
    for i, e in filmed.items():
        assert (after[i]["start_s"], after[i]["peak_s"], after[i]["score"]) == (e["start_s"], e["peak_s"], e["score"])


def test_attaque_probable_dans_un_virage_regroupee_dans_sa_bataille(oulton_analysee):
    doc = oulton_analysee
    assert doc["sources"] == ["replay", "iracing", "analyse"]
    by_id = {e["id"]: e for e in doc["events"]}
    (att,) = [e for e in doc["events"] if e["kind"] == "attack"]
    assert (att["lap"], att["corner"], att["confidence"]) == (2, "V1", "probable")
    assert att["opponent"]["car_number"] == "6" and att["cost_s"] >= 0.1 and att["details"]["gap_s"] < 0.5
    battle = next(e for e in doc["events"] if att["id"] in e["children"])
    assert battle["kind"] == "battle" and battle["opponent"] == att["opponent"]
    # la bataille n'a plus de rôle global : ce sont ses moments qui le disent
    assert all(by_id[c]["kind"] in ("attack", "defense", "side_by_side") for c in battle["children"])
    assert not {"attack", "defense"} & set(battle["tags"]) and "role" not in battle["details"]


def test_sans_analyse_ni_attaque_ni_defense(oulton):
    doc = events.document(oulton)
    assert not [e for e in doc["events"] if e["kind"] in ("attack", "defense")]
    assert all(e["confidence"] == "measured" and e["corner"] is None for e in doc["events"])


def test_cote_a_cote():
    cars = [simulate.Car("Léo Leader", "1", [(S, 0.0), (1000, 0.0)]),
            simulate.Car("Moi", "42", [(S, 2.0), (1000, 2.0)]),
            simulate.Car("Rémi Gros", "3", [(S, 3.0), (300, 3.0), (310, 2.05), (320, 2.05), (330, 3.0), (1000, 3.0)]),
            simulate.Car("Inès Faure", "66", [(S, 60.0), (1000, 60.0)])]
    header, rows = simulate.generate(simulate.Scenario(cars=cars, player=1, start_s=S))
    doc = events.document(tr.from_rows(header, rows))
    (sbs,) = [e for e in doc["events"] if e["kind"] == "side_by_side"]
    assert sbs["opponent"]["car_idx"] == 2 and 300 < sbs["start_s"] < sbs["end_s"] < 335
    assert sbs["details"]["min_gap_s"] <= 0.1


def test_cote_a_cote_en_metres(monkeypatch):
    # une longueur (4 m) : le même écart de 0,15 s en est un dans un virage lent, pas en ligne droite
    def sides(gap, lap_m):
        cars = [simulate.Car("Léo Leader", "1", [(S, 0.0), (1000, 0.0)]),
                simulate.Car("Moi", "42", [(S, 2.0), (1000, 2.0)]),
                simulate.Car("Rémi Gros", "3", [(S, 3.0), (300, 3.0), (310, 2 + gap), (320, 2 + gap), (330, 3.0), (1000, 3.0)])]
        t = tr.from_rows(*simulate.generate(simulate.Scenario(cars=cars, player=1, start_s=S, lap_s=90.0, wobble=0.0)))
        t.lap_length_m = lap_m
        return [e for e in events.document(t)["events"] if e["kind"] == "side_by_side"]
    lap_s = 90.0
    assert sides(0.15, 60 / 3.6 * lap_s) and not sides(0.15, 180 / 3.6 * lap_s)
    assert not sides(0.05, 20 / 3.6 * lap_s)      # au pas, après un accrochage
    assert not sides(lap_s, 180 / 3.6 * lap_s)    # voisine au classement, mais à un tour


def test_events_json_1_2_complete_a_la_lecture():
    doc = EVENTS.check({"format": "iretro.events", "version": "1.2", "sources": ["replay"],
                        "events": [{"id": "e01", "kind": "battle", "my_reaction": None, "cost_s": None,
                                    "caused_by": None, "sources": ["replay"]}]})
    e = doc["events"][0]
    assert (e["corner"], e["confidence"], e["children"]) == (None, "measured", [])


def test_events_json_absent_ou_illisible_est_a_refaire(tmp_path):
    assert not events.is_up_to_date(tmp_path)
    EVENTS.path(tmp_path).write_text("abime")
    assert not events.is_up_to_date(tmp_path)


@pytest.mark.parametrize("entree", ["analyse.json", "telemetrie.json.gz", "iracing_laps.json"])
def test_entree_plus_recente_fait_refaire_les_evenements(tmp_path, entree):
    import os
    d = tmp_path / "courses" / "oulton"
    d.mkdir(parents=True)
    shutil.copy(DONNEES / "trace.jsonl.gz", d / "trace.jsonl.gz")
    course_data.extraire(d, say=lambda *_: None)
    events.build(d, say=lambda *_: None)
    assert events.is_up_to_date(d)
    (d / entree).write_bytes(b"{}")   # analyse ou télémétrie arrivée après les événements
    t = EVENTS.path(d).stat().st_mtime + 5
    os.utime(d / entree, (t, t))
    assert not events.is_up_to_date(d)
    # le verdict d'iRacing et ma télémétrie, eux, jugent aussi mes tours : l'extraction est à refaire
    assert course_data.is_up_to_date(d) == (entree == "analyse.json")


# ---------------------------------------------------------------- étape 2 : tours à l'air libre

def test_tours_a_l_air_libre_oulton(oulton):
    laps = {lap["n"]: lap for lap in events.document(oulton)["laps"]}
    assert laps[1]["clear_air"] is None and laps[1]["first_lap"]          # le départ ne compte pas
    assert [laps[n]["clear_air"] for n in (2, 3, 4, 5, 6)] == [False, False, False, False, True]
    assert laps[2]["disturbed_share"] == 1.0 and laps[6]["disturbed_share"] == 0.0
    assert laps[2]["pressing"] and laps[2]["pressing_share"] == 1.0       # collé à la n°6 au tour 2


def test_air_libre_course_sans_histoire_et_attarde():
    sc = simulate.clean_scenario()        # voitures espacées de 6 s
    header, rows = simulate.generate(sc)
    laps = events.document(tr.from_rows(header, rows))["laps"]
    assert all(lap["clear_air"] for lap in laps if lap["n"] > 1)
    # un attardé (un tour de retard, 10 s devant moi en piste) ralentit au tour 3 : je le rattrape,
    # je le passe, il finit 10 s derrière. Ce tour-là seulement n'est plus à l'air libre.
    lap = 12.0 + 90.0
    sc.cars.append(simulate.Car("Attardé", "77", [(S, lap - 10), (200, lap - 10), (230, lap - 0.5), (240, lap - 0.5),
                                                  (260, lap + 10), (1000, lap + 10)]))
    header, rows = simulate.generate(sc)
    laps = {x["n"]: x for x in events.document(tr.from_rows(header, rows))["laps"]}
    assert laps[3]["clear_air"] is False and 0 < laps[3]["disturbed_share"] < 1
    assert all(laps[n]["clear_air"] for n in (2, 4, 5))
    assert not laps[3]["pressing"]   # un attardé ne met pas la pression : ce n'est pas ma voisine en course


def test_tour_avec_arret_au_stand_pas_juge():
    cars = [simulate.Car("Léo Leader", "1", [(S, 0.0), (1000, 0.0)]),
            simulate.Car("Moi", "42", [(S, 20.0), (395, 20.0), (425, 45.0), (1000, 45.0)], pit=[(395, 425)])]
    header, rows = simulate.generate(simulate.Scenario(cars=cars, player=1, start_s=S))
    pit = [lap for lap in events.document(tr.from_rows(header, rows))["laps"] if lap["pit"]]
    assert pit and all(lap["clear_air"] is None for lap in pit)


def test_events_json_1_3_sans_tours():
    doc = EVENTS.check({"format": "iretro.events", "version": "1.3", "sources": ["replay"], "events": []})
    assert doc["laps"] is None


def test_tours_sans_passage_de_ligne_connu_pas_donnes():
    from iretro.events import laps as lap_view
    cars = [simulate.Car("Léo Leader", "1", [(S, 0.0), (1000, 0.0)]),
            simulate.Car("Moi", "42", [(S, 6.0), (1000, 6.0)], absent=[(150, 260)])]   # trou de 110 s
    header, rows = simulate.generate(simulate.Scenario(cars=cars, player=1, start_s=S))
    t = tr.from_rows(header, rows)
    laps = lap_view.my_laps(t, events.find_race(t))
    assert all(80 < lap["end_s"] - lap["start_s"] < 100 for lap in laps)   # jamais deux tours comptés pour un
    assert [lap["first_lap"] for lap in laps].count(True) == 1 and laps[0]["first_lap"]


# ---------------------------------------------------------------- étape 2 : ce qui compte comme dépassement

def test_place_gagnee_sans_reaction_pas_un_depassement_ordinaire():
    doc = events.document(scene([(S, 2.0), (1000, 2.0)], REMI_SPINS, (400, 404)))
    (over,) = remi(doc, "overtake")
    assert over["my_reaction"] == "none" and over["counted"] is False    # en gris là où c'est pertinent


def test_ce_qui_compte_comme_depassement(oulton):
    doc = events.document(oulton)
    passes = [e for e in doc["events"] if e["kind"] in ("overtake", "overtaken")]
    # tour 4 : place gagnée en évitant la n°6 (montrée dans l'esquive) ; tour 5 : places perdues pendant ma sortie
    assert passes and all(e["counted"] is False for e in passes)
    assert all(e["counted"] is None for e in doc["events"] if e["kind"] not in ("overtake", "overtaken"))
    header, rows = simulate.generate(simulate.demo_scenario())
    demo = events.document(tr.from_rows(header, rows))
    clean = [e for e in demo["events"] if e["kind"] in ("overtake", "overtaken") and e["counted"]]
    assert {(e["kind"], e["opponent"]["car_idx"]) for e in clean} == {("overtake", 3), ("overtake", 5), ("overtaken", 6)}


def test_events_json_1_4_sans_counted():
    doc = EVENTS.check({"format": "iretro.events", "version": "1.4", "sources": ["replay"], "laps": [],
                        "events": [{"id": "e01", "kind": "overtake"}]})
    assert doc["events"][0]["counted"] is None


def test_place_perdue_pendant_que_j_evite_un_incident():
    # Rémi part à la faute devant moi, je lève le pied (0,9 s perdues) et Inès, collée derrière, me passe
    me = [(S, 2.0), (400.5, 2.0), (404.5, 2.9), (1000, 2.9)]
    cars = [simulate.Car("Léo Leader", "1", [(S, 0.0), (1000, 0.0)]),
            simulate.Car("Moi", "42", me),
            simulate.Car("Rémi Gros", "3", REMI_SPINS, off_track=[(400, 404)]),
            simulate.Car("Inès Faure", "66", [(S, 2.6), (400.5, 2.6), (404.5, 2.6), (1000, 2.6)])]
    header, rows = simulate.generate(simulate.Scenario(cars=cars, player=1, start_s=S))
    doc = events.document(tr.from_rows(header, rows))
    (av,) = remi(doc, "avoidance")
    (lost,) = [e for e in doc["events"] if e["kind"] == "overtaken" and e["opponent"]["car_idx"] == 3]
    assert lost["caused_by"] == av["id"] and lost["counted"] is False



def test_moments_tires_du_replay_et_du_verdict_seuls(tmp_path):
    """La capture et l'extraction choisissent les moments sur les mêmes entrées (`for_moments`), que
    l'analyse de la course existe déjà ou non (course refilmée après un lot)."""
    from iretro import perf
    d = tmp_path / "courses" / "rf_1600_oulton_park8"
    d.mkdir(parents=True)
    for f in ("trace.jsonl.gz", "iracing_laps.json"):
        shutil.copy(DONNEES / f, d / f)
    trace = tr.load(d / "trace.jsonl.gz")
    avant = events.for_moments(d, trace)
    course_data.extraire(d, say=lambda *_: None)
    perf.analyser_dossier(d, tmp_path)
    apres = events.for_moments(d, trace)
    assert apres["events"] == avant["events"] and "analyse" not in apres["sources"]
    assert "analyse" in events.compute(d, trace)["sources"]


# ---------------------------------------------------------------- contacts comptés par iRacing (télémétrie)

def struck(gaps, counts, jolt_s=None, ines=60.0, markers=None):
    """La scène, avec Rémi à `gaps` secondes et le compteur d'iRacing : [(instant, valeur)…]."""
    cars = [simulate.Car("Léo Leader", "1", [(S, 0.0), (1000, 0.0)]),
            simulate.Car("Moi", "42", [(S, 20.0), (1000, 20.0)]),
            simulate.Car("Rémi Gros", "3", [(S, 20.0 + gaps), (1000, 20.0 + gaps)]),
            simulate.Car("Inès Faure", "66", [(S, ines), (1000, ines)])]
    header, rows = simulate.generate(simulate.Scenario(cars=cars, player=1, start_s=S))
    t = tr.from_rows(header, rows, markers)
    times = [300 + i / 10 for i in range(3000)]
    channels = {"t": times, "lap_pct": [None] * len(times),
                "incident_count": [max([v for a, v in counts if a <= x], default=0) for x in times]}
    if jolt_s is not None:
        channels["lat_accel_g"] = [3.0 if abs(x - jolt_s) < 0.01 else 0.0 for x in times]
        channels["long_accel_g"] = [0.0] * len(times)
    return [e for e in events.document(t, telemetry=channels)["events"] if e["kind"] == "incident"]


def test_contact_compte_par_iracing_sans_ralentissement():
    (e,) = struck(0.03, [(400.0, 1), (420.4, 5)], jolt_s=420.0)
    assert e["peak_s"] == 420.0 and e["opponent"]["car_idx"] == 2
    assert e["tags"] == ["probable_contact"] and e["details"]["incident_points"] == 4
    assert e["sources"] == ["replay", "telemetry"]


def test_contact_apres_une_sortie_de_piste_dans_le_meme_enchainement():
    (e,) = struck(0.03, [(400.0, 1), (401.0, 4)])   # 1 puis 4 : seul le plus grave compte, le compteur monte de 3
    assert e["details"]["incident_points"] == 3 and e["peak_s"] == 401.0   # sans accéléromètre : le compteur


def test_petites_hausses_du_compteur_pas_un_contact():
    assert not struck(0.03, [(400.0, 1), (420.0, 3)])


def test_contact_compte_en_deux_fois_par_iracing():
    """Une perte de contrôle (2), que le choc fort remplace aussitôt (4) : le compteur monte deux fois de 2."""
    s = Settings()
    def count(*steps):
        times = [k / 10 for k in range(3000)]
        return {"t": times, "incident_count": [max([n for a, n in steps if a <= t], default=0) for t in times]}
    assert contacts(count((100.0, 2), (100.5, 4)), s) == [(100.5, 4, (100.0, 100.5))]
    assert not contacts(count((100.0, 2), (110.0, 4)), s)          # deux pertes de contrôle sans rapport
    assert not contacts(count((100.0, 1), (101.0, 2)), s)
    assert contacts(count((100.0, 1), (101.0, 5), (102.0, 6)), s) == [(101.0, 4, (101.0,))]   # le choc, pas l'herbe d'avant
    assert not contacts(count((100.0, 1), (102.0, 2), (104.0, 3), (106.0, 4)), s)   # quatre fois hors piste
    assert contacts(count((100.0, 4), (102.5, 5), (105.0, 9)), s) == [(100.0, 4, (100.0,)), (105.0, 4, (105.0,))]   # deux contacts
    late = count((100.0, 2), (102.5, 4))   # le choc se voit à la secousse, avant la 2e hausse
    late["lat_accel_g"] = [3.0 if 102.25 < t < 102.35 else 0.0 for t in late["t"]]
    late["long_accel_g"] = [0.0] * len(late["t"])
    assert contacts(late, s) == [(102.3, 4, (100.0, 102.5))]


def test_contact_a_trois_de_front_ou_sans_voisine_sans_adversaire():
    assert struck(0.03, [(420.0, 4)], ines=19.97)[0]["opponent"] is None
    assert struck(5.0, [(420.0, 4)])[0]["opponent"] is None


def test_marqueur_du_replay_repete_et_recale_sur_le_choc():
    markers = [(422.5, 1), (427.6, 1), (432.6, 1)]
    (e,) = struck(0.03, [(420.4, 4)], jolt_s=420.0, markers=markers)
    assert e["peak_s"] == 420.0 and e["opponent"]["car_idx"] == 2 and "replay_marker" in e["details"]
    assert len(struck(0.03, [], markers=markers)) == 1


def test_marqueur_du_replay_a_mon_stand_n_est_pas_un_incident(monkeypatch):
    from iretro import trace
    markers = [(420.0, 1)]
    (e,) = struck(5.0, [], markers=markers)
    assert e["details"].get("replay_marker")
    avant = trace.Trace.index_at

    def au_stand(self, x):                       # la voiture est à son stand au moment du marqueur
        k = avant(self, x)
        if x == 420.0:
            self.surface[self.player][k] = trace.IN_PIT_STALL
        return k
    monkeypatch.setattr(trace.Trace, "index_at", au_stand)
    assert not struck(5.0, [], markers=markers)


def test_la_fin_du_replay_n_est_pas_un_incident():
    """Au bout du replay, la recherche d'iRacing se pose sur la dernière image, la caméra encore sur la voiture de
    l'incident d'avant : un marqueur de trop par course (5 sur 5), un faux incident à moi si j'avais eu le dernier."""
    header, rows = simulate.generate(simulate.clean_scenario())
    rows = rows[:len(rows) // 2]                 # je quitte la course en pleine piste
    me = header["player"]["car_idx"]
    trace = tr.from_rows(header, rows, [(200.0, me), (rows[-1]["SessionTime"] + 0.1, me)])
    assert [e["peak_s"] for e in events.document(trace)["events"] if e["kind"] == "incident"] == [200.0]


def test_deux_hausses_du_meme_accrochage_un_seul_incident():
    (e,) = struck(0.03, [(420.4, 4), (421.9, 8)], jolt_s=420.0)
    assert e["peak_s"] == 420.0 and e["details"]["incident_points"] == 8


def test_hausse_pendant_une_coupure_de_l_enregistrement_ignoree():
    s = Settings()
    assert not contacts({"t": [400.0, 900.0, 900.1], "incident_count": [0, 4, 4]}, s)
    assert contacts({"t": [400.0, 400.1], "incident_count": [0, 4]}, s) == [(400.1, 4, (400.1,))]
    # la suite, reprise juste après la coupure, n'est pas l'étape d'un enchaînement dont on ignore l'instant
    assert not contacts({"t": [400.0, 900.0, 901.0, 901.1], "incident_count": [0, 2, 2, 4]}, s)


def shocked(peak=420.0, **kw):
    return Event("incident", peak - 6, peak + 6, peak, 65, opponent=2, tags=["probable_contact"],
                 evidence={"incident_points": 4}, incident_window=(peak, peak), **kw)


def test_place_gagnee_juste_avant_le_choc_reste_un_depassement():
    before, after = Event("overtake", 414, 424, 419.3, 70, opponent=2), Event("overtake", 416, 426, 421.0, 70, opponent=2)
    lost = Event("overtaken", 416, 426, 421.0, 70, opponent=3)
    link_causes([shocked(), before, after, lost])
    assert before.counted and before.caused_by is None
    assert after.caused_by is not None and after.my_reaction == reaction.CONTACT
    assert lost.counted   # le choc ne m'a pas ralenti : la place perdue ensuite est un dépassement subi


def test_verdict_du_tour_va_au_contact_date_par_la_telemetrie(monkeypatch):
    noted = {"events": ["off_track", "car_contact"]}
    monkeypatch.setattr(verdict_module, "laps_of_car", lambda *_: [(300, 430, noted), (430, 560, {"events": []})])
    off, hit = Event("off_track", 330, 345, 336, 83), shocked()
    late = shocked(peak=559.8)   # choc juste avant la ligne : iRacing le note au tour suivant
    trace = type("T", (), {"player": 1})()
    assert verdict_module.qualify_faults(trace, [off, hit, late], {})
    assert off.iracing_type is None and hit.iracing_type is None and late.iracing_type is None
    assert contact_confirmed(late)


def _battles_with(gaps, join_s=10.0):
    """Les batailles d'une course où ma voisine passe par ces écarts : [(durée en s, écart)]."""
    from types import SimpleNamespace
    from iretro.events.battles import detect_battles, join_battles
    seq = [g for dur, g in gaps for _ in range(int(dur * 4))]
    trace = tr.Trace(t=[k / 4 for k in range(len(seq))], player=0, cars=[0, 1], state=[], surface={}, pit={},
                     dist={0: [k / 400 for k in range(len(seq))], 1: [k / 400 for k in range(len(seq))]})
    race = SimpleNamespace(standing=SimpleNamespace(position=lambda *_: 2), start_s=0.0, ref_lap_s=100.0)
    s, near = events.Settings(battle_join_s=join_s), {1: seq}
    found = detect_battles(trace, race, s, near)
    for i, e in enumerate(found):
        e.number = i + 1
    return join_battles(trace, race, s, near, found)


def test_bataille_coupee_en_deux_par_un_ecart_a_peine_trop_grand():
    b, = _battles_with([(20, 0.8), (7, 1.1), (30, -0.4)])
    assert (b.number, b.start_s, b.end_s) == (1, -3.0, 59.75)
    assert b.details["min_gap_s"] == 0.4 and b.details["duration_s"] == 56.8 and b.details["position_changes"] == 1


def test_bataille_coupee_par_une_voiture_qui_se_glisse_entre_nous():
    assert len(_battles_with([(20, 0.8), (6, None), (20, 0.8)])) == 1


def test_un_retour_bref_relie_les_deux_morceaux():
    assert len(_battles_with([(20, 0.8), (8, 1.1), (4, 0.9), (8, 1.1), (20, 0.8)])) == 1


def test_deux_batailles_vraiment_separees_restent_deux():
    assert [b.number for b in _battles_with([(20, 0.8), (15, 1.4), (20, 0.8)])] == [1, 2]
    assert _battles_with([(6, 0.8), (5, 1.1), (6, 0.8)]) == []      # réunir n'invente aucune bataille


def test_bataille_reunie_filmee_comme_ses_morceaux():
    """Réunir deux batailles ne retire rien de la vidéo : mêmes passages filmés, morceaux gardés dans events.json."""
    from iretro.highlights.clips import clip_windows
    from iretro.highlights.moment import moment_of
    from iretro.highlights.settings import Settings as Montage
    from iretro.events.output import event_entry
    for last in (0.3, 0.7):   # second morceau roue dans roue, ou sans passage serré
        for long in (20, 60):
            gaps = [(20, 0.8), (7, 1.1), (long, last)]
            filmed = [[w for b in _battles_with(gaps, join_s) for w in clip_windows(moment_of(b), Montage())]
                      for join_s in (0.0, 10.0)]
            assert filmed[0] == filmed[1]
    b, = _battles_with([(20, 0.8), (7, 1.1), (20, 0.3)])
    b.opponent = None
    pieces = event_entry(None, b, "e01")["details"]["pieces"]
    assert [(p["start_s"], p["end_s"]) for p in pieces] == [(-3.0, 22.75), (24.0, 49.75)]


def _missed(passages, found=(), stops=(), other=None, **seen):
    """Mes virages ratés (d'habitude 21,4 s) ; `passages` : (début, temps perdu) ; `other` : l'avance de l'autre voiture,
    en tours (tour de 100 s) ; `seen` : ce qu'analyse.json dit de ces passages."""
    from types import SimpleNamespace
    from iretro.events.faults import detect_missed_corners
    t = [k / 4 for k in range(1200)]
    dist = {0: [x / 100 for x in t], 1: [None if other is None else x / 100 + other for x in t]}
    trace = tr.Trace(t=t, player=0, cars=[0, 1], state=[], surface={}, pit={}, dist=dist)
    trace.on_track = lambda c, k: True
    race = SimpleNamespace(standing=SimpleNamespace(position=lambda *_: 3), ref_lap_s=100.0)
    analyse = {"passages": [{"virage": "V5", "tour": 2, "propre": True, "debut_s": a, "fin_s": a + 21.4 + cost,
                             "temps_s": 21.4 + cost, **more} for a, cost, more in
                            [*[(a, cost, seen) for a, cost in passages], *[(x, 0.0, {}) for x in (0, 10, 260, 270)]]]}
    return [e.start_s for e in detect_missed_corners(trace, race, events.Settings(), list(found), analyse, list(stops))]


def test_freiner_pour_mon_arret_n_est_pas_une_defense():
    """0,3 s perdue dans un virage avec une voiture juste derrière moi : je me défends, sauf si j'entre au stand après."""
    from types import SimpleNamespace
    from iretro.events.battles import detect_contested
    t = [k / 4 for k in range(1200)]
    race = SimpleNamespace(standing=SimpleNamespace(position=lambda *_: 3))
    analyse = {"passages": [{"virage": "V5", "tour": 2, "propre": True, "debut_s": a, "fin_s": a + x, "temps_s": x}
                            for a, x in ((100, 10.0), (200, 9.7), (250, 9.7))]}
    gaps = SimpleNamespace(closest_cars=lambda a, b: ((None, None), (0.3, 1)))
    for entry, kinds in ((114, []), (116, ["defense"])):
        trace = tr.Trace(t=t, player=0, cars=[0, 1], state=[], surface={}, dist={}, pit={0: [entry <= x <= 140 for x in t]})
        assert [e.type for e in detect_contested(trace, race, events.Settings(), [], analyse, gaps)] == kinds


def test_virage_rate_seul_est_une_erreur():
    assert _missed([(100, 0.8)]) == [100]
    assert _missed([(100, 0.6)]) == []
    assert _missed([(100, 0.8)], other=0.05) == [100] and _missed([(100, 0.8)], other=0.005) == []
    assert _missed([(100, 0.8)], other=1.005) == [] == _missed([(100, 0.8)], other=-0.995)   # tour pris, attardé


def test_virage_rate_ou_iracing_m_a_compte_un_point():
    """Son passage n'est plus propre, mais c'est la faute la plus sûre. Le premier tour, une sortie vue par le replay et le stand ont
    leurs propres règles."""
    assert _missed([(100, 0.8), (150, 0.6)], propre=False) == [100]
    for other_rule in ({"tour": 1}, {"hors_piste": True}, {"stand": True}):
        assert _missed([(100, 0.8)], propre=False, **other_rule) == []


def test_virage_rate_explique_par_autre_chose():
    assert _missed([(100, 0.8)], [Event("off_track", 105, 118, 110, 50)]) == []
    # j'arrive encore lent de l'incident évité, du stand ou du virage raté d'avant
    assert _missed([(100, 0.8)], [Event("avoidance", 85, 97, 90, 60)]) == []
    assert _missed([(100, 0.8)], [Event("avoidance", 80, 93, 85, 60)]) == [100]
    assert _missed([(100, 0.8)], [Event("avoidance", 85, 97, 90, 60, my_reaction=reaction.NONE)]) == [100]
    assert _missed([(100, 0.8)], stops=[{"car_idx": 0, "entry_s": 70, "exit_s": 98}]) == []
    assert _missed([(100, 0.8)], stops=[{"car_idx": 1, "entry_s": 70, "exit_s": 98}]) == [100]
    # ou j'y freine déjà pour mon arrêt
    assert _missed([(100, 0.8)], stops=[{"car_idx": 0, "entry_s": 127, "exit_s": 160}]) == []
    assert _missed([(100, 0.8)], stops=[{"car_idx": 0, "entry_s": 128, "exit_s": 160}]) == [100]
    assert _missed([(100, 0.8), (122.2, 0.9), (200, 0.8)]) == [100, 200]
    # voiture abîmée : plus aucun virage n'est jugé jusqu'à l'arrivée
    assert _missed([(100, 0.8), (200, 0.8)], [Event("incident", 40, 50, 45, 80, tags=["damage"])]) == []


@pytest.mark.parametrize("kind", ["avoidance", "overtake"])
def test_sortie_de_piste_en_evitant_un_incident_en_fait_partie(kind):
    """Demande de Quentin du 25/12 : l'évitement et ma sortie de piste qui en vient font une seule action."""
    from iretro.events.causes import link_dodges
    def cause(start, my_reaction=reaction.REACTION, typ="off_track", seen=103, **kw):
        dodge = Event(kind, 97, 109, seen, 60, opponent=2, my_reaction=my_reaction, incident_window=(100, 112))
        passing = [Event("overtake", 97, 109, seen, 60, opponent=2, caused_by=dodge)] if kind == "avoidance" else []
        mine = Event(typ, start - 6, start + 7, start, 50, incident_window=(start, start + 2), **kw)
        link_dodges([dodge, *passing, mine])
        return mine.caused_by is dodge
    assert cause(101) and cause(106.5) and cause(101, typ="mistake")
    assert not cause(100.5, seen=110)                           # seul dans un autre virage, bien avant d'arriver sur elle
    assert not cause(98) and not cause(108)                     # avant l'incident, ou bien après l'avoir passée
    assert not cause(101, reaction.NONE)                        # je n'ai pas réagi : ma sortie est à moi
    assert not cause(101, typ="incident")                       # contact ou perte de contrôle : mon incident
    assert not cause(101, iracing_type="incident")
