"""La pluie arrive, ou la piste sèche, en pleine course (iretro/track_state.py).

Mes tours ne se comparent entre eux, et à ceux des autres, que sur une piste dans le même état. Sans cela, la vraie course
d'Oulton Park, ralentie de 12 % à la fin de mon quatrième tour, donnait six virages ratés au lieu d'aucun ; sur une piste qui
sèche, onze attaques et défenses au lieu d'une.
"""
import gzip
import json
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from iretro import course_data, events, perf, reference
from iretro import trace as tr
from iretro.events import reaction
from iretro.events.track import track_state, usual_corner_times
from iretro.perf import synthetique
from iretro.perf.analyse import periodes_comparees
from iretro.semaine.donnees import CourseSemaine
from iretro.semaine.virages import enchainements_semaine
from iretro.track_state import TrackState

TRACE = Path(__file__).resolve().parent / "donnees" / "oulton_park" / "trace.jsonl.gz"
CHANGE = events.Settings().track_change


# ---------------------------------------------------------------- une vraie course, dont la piste change

def _raced(folder: Path, laps: int = 0, factor: float = 1.0, ramp_s: float = 1.0) -> dict:
    """events.json de la course. À la fin de mon tour `laps`, tout le monde se met en `ramp_s` secondes à prendre `factor`
    fois plus de temps : même ordre, mêmes actions, au même tour et au même virage."""
    dry = tr.load(TRACE)
    turn = dry.time_at_dist(dry.player, float(laps))
    with gzip.open(TRACE, "rt", encoding="utf-8") as f:
        header, *rows = [json.loads(line) for line in f]
    was = now = rows[0]["SessionTime"]
    for r in rows:
        t = r["SessionTime"]
        now += (t - was) * (1 + (factor - 1) * min(1.0, max(0.0, (t - turn) / ramp_s)))
        was, r["SessionTime"] = t, now
    d = folder / "courses" / "oulton_park"
    d.mkdir(parents=True)
    with gzip.open(d / "trace.jsonl.gz", "wt", encoding="utf-8") as f:
        f.writelines(json.dumps(x) + "\n" for x in (header, *rows))
    course_data.extraire(d, say=lambda *_: None)
    perf.analyser_dossier(d, folder)
    return events.compute(d)


@pytest.mark.parametrize("laps, factor, ramp_s", [(4, 1.12, 1.0), (3, 0.9, 60.0)], ids=["la pluie arrive", "la piste sèche"])
def test_un_tour_mouille_n_est_pas_une_suite_d_erreurs(tmp_path, laps, factor, ramp_s):
    dry, wet = _raced(tmp_path / "sec"), _raced(tmp_path / "pluie", laps, factor, ramp_s)

    def count(doc, *kinds):
        return sum(e["kind"] in kinds for e in doc["events"])

    assert count(dry, "mistake") == count(wet, "mistake") == 0
    assert count(dry, "attack", "defense") == 1 and count(wet, "attack", "defense") <= 3


@pytest.mark.parametrize("laps, factor, ramp_s", [(4, 1.12, 1.0), (4, 1.8, 30.0), (3, 0.55, 30.0)],
                         ids=["la pluie arrive", "un déluge", "le déluge s'arrête"])
def test_mes_fautes_sont_les_memes_sous_la_pluie(tmp_path, laps, factor, ramp_s):
    """Rouler lentement comme tout le monde n'est ni une faute, ni une voiture abîmée : dix fautes inventées sous le déluge,
    quinze quand il s'arrêtait, et une perte de contrôle qui passait pour un choc avec dégâts."""
    def faults(doc):
        return [(e["kind"], e["lap"], e["tags"]) for e in doc["events"] if e["kind"] in ("incident", "mistake", "off_track", "avoidance")]

    dry = faults(_raced(tmp_path / "sec"))
    assert dry and faults(_raced(tmp_path / "pluie", laps, factor, ramp_s)) == dry


# ---------------------------------------------------------------- le rythme du peloton, sur des courses dessinées

DRY, WET = 100.0, 112.0


def _trace(laps: dict[int, list[float]], slow: tuple[int, float, float] | None = None) -> tr.Trace:
    """Une voiture par entrée, à vitesse constante dans chaque tour (`laps` : ses temps, en s) ; la mienne est la 0.
    `slow` : (tour, endroit, secondes) où toutes les autres s'arrêtent, comme derrière un accident."""
    t = [k / 4 for k in range(int(4 * max(map(sum, laps.values()))) + 1)]
    dist = {}
    for car, times in laps.items():
        marks = [(0.0, 0.0)]
        for n, lap_s in enumerate(times, 1):
            if slow and slow[0] == n and car:
                here = marks[-1][0] + slow[1] * lap_s
                marks += [(here, n - 1 + slow[1]), (here + slow[2], n - 1 + slow[1] + 1e-6)]
                marks.append((here + slow[2] + (1 - slow[1]) * lap_s, float(n)))
            else:
                marks.append((marks[-1][0] + lap_s, float(n)))
        dist[car], i = [], 0
        for x in t:
            while i < len(marks) - 1 and marks[i + 1][0] < x:
                i += 1
            (a, da), (b, db) = marks[i], marks[min(i + 1, len(marks) - 1)]
            dist[car].append(da + (db - da) * (x - a) / (b - a) if b > a and x <= b else None)
    return tr.Trace(t=t, player=0, cars=list(laps), dist=dist, state=[4] * len(t),
                    surface={c: [3] * len(t) for c in laps}, pit={c: [False] * len(t) for c in laps})


def _field(times: list[float], mine: list[float] | None = None, cars: int = 5) -> dict[int, list[float]]:
    return {0: mine or times, **{c: [x + c / 4 for x in times] for c in range(1, cars + 1)}}


def _middle(times: list[float], lap: int) -> float:
    """L'instant du milieu d'un tour."""
    return sum(times[:lap - 1]) + times[lap - 1] / 2


def test_seuls_les_tours_sur_la_meme_piste_se_comparent():
    times = [DRY] * 6 + [WET] * 4
    track = track_state(_trace(_field(times)), {}, CHANGE)
    dry, late_dry, wet, late_wet = (_middle(times, n) for n in (2, 6, 8, 10))
    assert track.changed
    assert track.alike(dry, late_dry) and track.alike(wet, late_wet) and not track.alike(late_dry, wet) and not track.alike(late_wet, dry)
    assert track.scale(wet, dry) == pytest.approx(1.12, abs=0.005) and track.scale(dry, wet) == pytest.approx(1 / 1.12, abs=0.005)


def test_la_pluie_arrive_au_milieu_d_un_tour():
    """Mon cinquième tour commence au sec et finit sous la pluie : c'est l'instant qui compte, pas le numéro du tour."""
    trace = _trace(_field([DRY] * 8))
    trace.t = [t if t <= 450 else 450 + (t - 450) * WET / DRY for t in trace.t]
    track = track_state(trace, {}, CHANGE)
    assert track.changed
    for dry in (150, 225, 300, 425):
        assert track.alike(dry, 375) and not track.alike(dry, 500)
        assert track.scale(500, dry) == pytest.approx(1.12, abs=0.01)
    assert all(track.alike(wet, 500) for wet in (475, 575, 650, 825))


@pytest.mark.parametrize("trace, finish_s", [
    (_trace(_field([DRY] * 8)), {}),
    (_trace(_field([130.0] + [DRY] * 7)), {}),
    (_trace(_field([DRY] * 8), slow=(5, 0.35, 25.0)), {}),
    (_trace(_field([DRY] * 8), slow=(5, 0.35, 90.0)), {}),
    (_trace(_field([DRY] * 7 + [160.0])), {c: 700.0 + c for c in range(6)}),
    (_trace(_field([DRY] * 8, mine=[DRY] * 4 + [115.0] * 3)), {}),
    (_trace(_field([DRY] * 4 + [WET] * 4, cars=2)), {}),
    (_trace({0: [DRY] * 8}), {}),
], ids=["même piste", "premier tour lent", "tous ralentis par un accident", "tous arrêtés par un accident", "décélération",
        "moi seul au ralenti", "deux autres voitures seulement", "seul en piste"])
def test_ce_qui_n_est_pas_une_piste_qui_change(trace, finish_s):
    track = track_state(trace, finish_s, CHANGE)
    assert not track.changed and track.alike(150, 750) and track.scale(150, 750) == 1.0


@pytest.mark.parametrize("factor", [1.06, 1.55, 2.0], ids=["piste humide", "piste noyée", "derrière la voiture de sécurité"])
def test_peu_ou_beaucoup_plus_lent(factor):
    times = [DRY] * 6 + [DRY * factor] * 4
    track = track_state(_trace(_field(times)), {}, CHANGE)
    dry, wet = _middle(times, 3), _middle(times, 9)
    assert track.changed and not track.alike(wet, dry) and track.scale(wet, dry) == pytest.approx(factor, rel=0.01)


@pytest.mark.parametrize("gone", [5, 7])
def test_abandonner_sous_la_pluie_ne_cache_pas_que_la_piste_seche(gone):
    """Une voiture qui n'a connu que le mouillé y roule à son habitude : elle ne dit rien de la piste."""
    cars = _field([WET] * 4 + [DRY] * 6, cars=10)
    cars.update({c: cars[c][:4] for c in range(1, gone + 1)})
    track = track_state(_trace(cars), {}, CHANGE)
    assert track.changed and track.scale(200, 800) == pytest.approx(1.12, abs=0.01)


def test_la_pluie_arrive_dans_le_tour_ou_je_quitte_la_course():
    """Le replay s'arrête avant la fin de ce tour : ce que le peloton en a déjà roulé compte."""
    trace = _trace(_field([DRY] * 6 + [WET]))
    kept = trace.index_at(695)
    trace.t, trace.dist = trace.t[:kept], {c: d[:kept] for c, d in trace.dist.items()}
    track = track_state(trace, {}, CHANGE)
    trace.follow(track)
    assert track.changed and not track.alike(660, 250)
    seen = reaction.measure(trace, 0, 650.0, 658.0, [], trace.t[-1], events.Settings())
    assert seen.my_reaction == reaction.NONE


def test_attarde_ma_piste_est_celle_du_moment():
    """À un tour du peloton : la pluie tombe à son tour 7, et à mon tour 6."""
    mine = [DRY, DRY, 2 * DRY] + [DRY] * 2 + [WET] * 4
    track = track_state(_trace(_field([DRY] * 6 + [WET] * 5, mine=mine)), {}, CHANGE)
    fourth, fifth, sixth, ninth = (_middle(mine, n) for n in (4, 5, 6, 9))
    assert track.changed and track.alike(fourth, fifth) and track.alike(sixth, ninth) and not track.alike(fifth, sixth)


@pytest.mark.parametrize("times, mine, expected", [
    ([DRY] * 7 + [WET] * 3, None, [(0.0, 700.0)]),
    ([DRY] * 3 + [WET] * 5, None, [(300.0, 860.0)]),
    ([DRY] * 3 + [WET] * 2 + [DRY] * 3, None, [(0.0, 300.0), (524.0, 824.0)]),
    ([DRY] * 7 + [WET] * 3, [750.0, 850.0, 150.0], [(700.0, 1036.0)]),
    ([DRY] * 8, None, None),
    ([DRY] * 7 + [WET] * 3, [], None),
], ids=["sèche surtout", "mouillée surtout", "une averse", "j'ai surtout roulé sous la pluie", "même piste", "aucun passage à moi"])
def test_les_periodes_ou_j_ai_le_plus_roule(times, mine, expected):
    end = sum(times)
    seen = track_state(_trace(_field(times)), {}, CHANGE).main_periods(
        [_middle(times, n) for n in range(2, len(times) + 1)] if mine is None else mine, 0.0, end)
    assert seen == (expected and [pytest.approx(p, abs=15) for p in expected])


@pytest.mark.parametrize("pace, expected", [
    ([1.0] * 10 + [1.065, 1.07, 1.08, 1.09, 1.1] + [1.12, 1.13, 1.14] * 3 + [1.17] * 3 + [1.12, 1.13, 1.14] * 3, [(62.5, 175.0)]),
    ([1.0] * 6 + [1.12] * 9 + [1.17] * 2 + [1.12] * 9, [(27.5, 125.0)]),
    ([1.0] * 6 + [1.12] * 9 + [1.17] * 3 + [1.12] * 9, [(27.5, 72.5), (87.5, 130.0)]),
], ids=["le milieu du mouillé, pas son début", "dix secondes de bruit", "elle change encore"])
def test_les_bords_d_une_periode(pace, expected):
    track = TrackState([])
    track.t, track.pace, track.changed = [5.0 * i for i in range(len(pace))], pace, True
    assert track.main_periods(track.t, 0.0, track.t[-1]) == expected


def test_des_arrets_au_stand_ne_sont_pas_une_averse():
    """Un circuit coupé en deux virages, et presque tout le monde s'arrête au même tour."""
    def laps(car):
        t, out = 0.0, {n: [] for n in range(1, 9)}
        for n, passes in out.items():
            for stop in (False, car > 1 and n == 4):
                seconds = 90.0 if stop else 50.0
                passes.append({"debut_s": t, "fin_s": t + seconds, "temps_s": seconds, "propre": n > 1 and not stop, "stand": stop})
                t += seconds
        return out

    assert periodes_comparees(SimpleNamespace(joueur=0, t=[0.0, 900.0]), {car: laps(car) for car in range(5)}) is None


# ---------------------------------------------------------------- moi face aux autres, virage par virage

def _compared(root: Path, dry_laps: int | None = None) -> tuple[dict, dict]:
    """analyse.json et reference_gap.json de la course dessinée ; tout le monde met 12 % de temps en plus après mon tour
    `dry_laps`. J'ai quitté la piste au V4 du tour 4."""
    race = synthetique.generer()
    rain_s = race.instant(synthetique.JOUEUR, dry_laps) if dry_laps else race.t[-1]

    def when(t):
        return t + 0.12 * max(0.0, t - rain_s)

    race.t = [when(t) for t in race.t]
    for car in race.manifeste["voitures"]:
        for lap in car["tours"]:
            lap["debut_s"], lap["fin_s"] = when(lap["debut_s"]), when(lap["fin_s"])
            lap["temps_s"] = lap["fin_s"] - lap["debut_s"]
    d = root / "courses" / f"pluie_{dry_laps}"
    synthetique.ecrire(d, race)
    return perf.analyser_dossier(d, root), reference.analyse_folder(d)   # mêmes virages d'une course à l'autre : ceux de la première


@pytest.mark.parametrize("dry_laps, factor", [(5, 1.0), (2, 1.12)], ids=["surtout au sec", "surtout sous la pluie"])
def test_la_pluie_ne_change_pas_mon_ecart_aux_autres(tmp_path, monkeypatch, dry_laps, factor):
    """Chaque pilote prend chaque virage toujours dans le même temps. Mon tour 4 ne compte pas au V4 : la moitié de mes
    passages y étaient mouillés, moins de la moitié des leurs, et j'y perdais 0,5 s pour rien."""
    monkeypatch.setattr(random.Random, "gauss", lambda *_: 0.0)
    dry, dry_duel = _compared(tmp_path)
    wet, wet_duel = _compared(tmp_path, dry_laps)
    assert dry["periodes_comparees"] is None and len(wet["periodes_comparees"]) == 1
    for a, b in zip(dry["comparaison"]["virages"], wet["comparaison"]["virages"]):
        assert b["mon_median_s"] == pytest.approx(factor * a["mon_median_s"], abs=0.02), a["virage"]
        assert b["ecart_a_rythme_egal_s"] == pytest.approx(factor * a["ecart_a_rythme_egal_s"], abs=0.02), a["virage"]
        assert b["rang"] == a["rang"]
    for a, b in zip(dry["enchainements"]["liste"], wet["enchainements"]["liste"]):
        assert b["ecart_a_rythme_egal_s"] == pytest.approx(factor * a["ecart_a_rythme_egal_s"], abs=0.03), a["id"]
    week = [enchainements_semaine([CourseSemaine("c", None, {}, x, None)], {"c"})["liste"] for x in (dry, wet)]
    for a, b in zip(*week):
        assert b["perte_enchainement_s"] == pytest.approx(factor * a["perte_enchainement_s"], abs=0.03), a["id"]
    # face au pilote plus rapide, nos vitesses et nos freinages viennent des mêmes tours que nos temps
    assert dry_duel["reference"]["car_idx"] == wet_duel["reference"]["car_idx"]
    for a, b in zip(dry_duel["corners"], wet_duel["corners"]):
        for key, close in (("loss_s", 0.02), ("entry_loss_s", 0.05), ("best_lap_loss_s", 0.05)):
            assert b[key] == pytest.approx(factor * a[key], abs=close), (a["id"], key)
        for key in ("my_min_speed_kmh", "ref_min_speed_kmh", "my_exit_speed_kmh", "ref_exit_speed_kmh"):
            assert b[key] == pytest.approx(a[key] / factor, abs=1.5), (a["id"], key)
    # mes passages restent tous propres : c'est la comparaison qui les trie
    assert [p["propre"] for p in wet["passages"]] == [p["propre"] for p in dry["passages"]]
    lost = {t["n"]: t["perte_s"] for t in wet["tours"]}
    assert all(x is None for x in lost[8 if factor == 1.0 else 2]) and None not in lost[5 if factor == 1.0 else 8]


def test_mon_meilleur_tour_est_celui_de_la_piste_comparee(tmp_path):
    """Un seul tour propre au sec, puis la pluie : le duel compare nos tours mouillés. Sans tour propre sous la pluie, celui
    que j'ai choisit encore un pilote plus rapide, mais mes virages mouillés ne se comparent pas aux siens."""
    wet, duel = _compared(tmp_path, 2)
    assert duel["me"]["best_lap"]["n"] > 2 and duel["reference"]["best_lap"]["n"] > 2
    course = json.loads((tmp_path / "courses" / "pluie_2" / "course.json").read_text(encoding="utf-8"))
    for lap in course["voitures"][synthetique.JOUEUR]["tours"]:
        lap["propre"] = lap["n"] == 2
    duel = reference.build(course, wet)
    assert duel["me"]["best_lap"]["n"] == 2 and duel["reference"]["kind"] == reference.DRIVER
    for car in course["voitures"]:
        car["tours"] = [lap for lap in car["tours"] if car["car_idx"] == synthetique.JOUEUR]
    alone = reference.build(course, wet)
    assert alone["reference"] is None and all(c["loss_s"] is None for c in alone["corners"])


# ---------------------------------------------------------------- ma vitesse habituelle

RAIN = [DRY] * 6 + [WET] * 5
LEAVING = {c: [0.96 * DRY] * 6 for c in range(6, 11)}   # cinq voitures plus rapides, qui abandonnent à la pluie


@pytest.mark.parametrize("cars, others_class, lap, pace", [
    (_field(RAIN), (), 3, 1.0),
    (_field(RAIN), (), 9, 1.0),
    (_field(RAIN, mine=[DRY] * 6 + [WET]), (), 7, 1.0),
    (_field(RAIN, mine=[1.05 * DRY] * 6 + [1.05 * WET] * 3), (), 9, 1.0),
    (_field(RAIN, mine=[DRY, DRY, 4 * DRY, WET]), (), 4, 1.0),
    (_field(RAIN, mine=[DRY, DRY, 4 * DRY, WET]), range(1, 6), 4, 1.0),
    (_field(RAIN, mine=[DRY] * 6 + [WET] + [1.15 * WET] * 3), range(1, 6), 9, 1 / 1.15),
    (_field(RAIN, mine=[DRY] * 6 + [WET] + [1.1 * WET] * 3) | LEAVING, range(2, 6), 9, 1 / 1.1),
], ids=["au sec", "sous la pluie", "un seul tour mouillé", "plus lent que les autres", "deux tours seulement",
        "deux tours seulement, seul de ma classe", "abîmé, seul de ma classe", "abîmé, quand les plus rapides ont abandonné"])
def test_ma_vitesse_habituelle_suit_la_piste(cars, others_class, lap, pace):
    """La pluie ne ralentit que les virages, de 0,2 à 0,8 tour : 72 s au lieu de 60, et rien dans la ligne droite. `pace` : ma
    vitesse, rapportée à mon habitude ; le peloton ne dit la pluie qu'un tiers de tour après son arrivée. Le tour de 400 s est
    un arrêt au stand."""
    trace = _trace(cars)
    trace.drivers = {c: {"CarClassID": int(c in others_class)} for c in cars}
    trace.pit[0] = [d is not None and d < len(cars[0]) and cars[0][int(d)] == 4 * DRY for d in trace.dist[0]]
    for dist in trace.dist.values():
        rain = next((d for t, d in zip(trace.t, dist) if t >= 6 * DRY and d is not None), 0.0)
        for k, d in enumerate(dist):
            if d is not None and d >= round(rain) > 0:
                at = WET * (d % 1)
                dist[k] = int(d) + (at / 100 if at < 20 else 0.2 + (at - 20) / 120 if at < 92 else (at - 12) / 100)
    trace.follow(track_state(trace, {}, CHANGE))
    assert trace.track.changed
    k0, k1 = (trace.index_at(sum(cars[0][:n])) for n in (lap - 1, lap))
    seen = {round(trace.dist[0][k] % 1, 2): trace.speed(0)[k] / trace.expected_speed(0, k) for k in range(k0 + 8, k1 - 8)}
    assert [seen[place] for place in (0.4, 0.5, 0.6, 0.7, 0.9)] == pytest.approx([pace] * 5, abs=0.02)


def _at_pace(trace: tr.Trace, car: int, time_s: float) -> float:
    trace.follow(track_state(trace, {}, CHANGE))
    assert trace.track.changed
    k = trace.index_at(time_s)
    return trace.speed(car)[k] / trace.expected_speed(car, k)


def test_un_carambolage_au_premier_virage_mouille_n_est_pas_la_pluie():
    """Toutes les autres voitures s'y arrêtent, à leur seul tour mouillé."""
    trace = _trace(_field([DRY] * 7 + [WET]), slow=(8, 0.5, 20.0))
    assert _at_pace(trace, 1, 765.0) < events.Settings().spin_ratio


def test_chaque_classe_a_son_prix_de_la_pluie():
    """La mienne perd 12 %, l'autre, plus nombreuse, 6 % : au rythme de ma classe, je ne suis pas en retard."""
    mine, others = [DRY] * 6 + [WET] * 3, [DRY] * 6 + [1.06 * DRY] * 4
    trace = _trace(_field(mine, cars=3) | {c: others for c in range(4, 12)})
    trace.drivers = {c: {"CarClassID": int(c > 3)} for c in trace.cars}
    assert _at_pace(trace, 0, _middle(mine, 8)) == pytest.approx(1.0, abs=0.02)


# ---------------------------------------------------------------- mes temps habituels

def _analyse(corner: list[float], laps: list[float]) -> dict:
    """Un virage au milieu du tour ; `corner` : mon temps à chaque tour, à partir du deuxième. Le temps médian d'analyse.json
    ne vient que de mes tours secs."""
    return {"virages": [{"virage": "V1", "median_s": 10.0}],
            "passages": [{"virage": "V1", "tour": n, "propre": True, "temps_s": x, "debut_s": _middle(laps, n)}
                         for n, x in enumerate(corner, 2)]}


@pytest.mark.parametrize("counted", [False, True], ids=["rien de compté", "iRacing y compte un point"])
def test_mon_temps_habituel_suit_la_piste(counted):
    laps = [DRY] * 6 + [WET] * 4
    analyse = _analyse([10.0, 10.1, 10.0, 10.1, 10.0, 11.3, 11.2, 12.4, 11.2], laps)
    analyse["passages"][7]["propre"] = not counted
    assert set(usual_corner_times(analyse, TrackState([])).values()) == {10.1}, "piste inconnue : mon temps médian"
    usual = usual_corner_times(analyse, track_state(_trace(_field(laps)), {}, CHANGE))
    assert [usual["V1", n] for n in (2, 6)] == pytest.approx([10.05, 10.05], abs=0.01)
    # sous la pluie, un virage n'est raté que face aux autres virages mouillés
    lost = {p["tour"]: round(p["temps_s"] - usual["V1", p["tour"]], 1) for p in analyse["passages"]}
    assert [n for n, x in lost.items() if x >= events.Settings().missed_corner_loss_s] == [9]


@pytest.mark.parametrize("wet, usual", [([11.6], [11.6]), ([11.2, 12.4], [11.2, 12.4]), ([11.2, 12.4, 11.3], [11.85, 11.25, 11.8])],
                         ids=["un tour mouillé", "deux", "trois"])
def test_il_faut_deux_autres_passages_sur_la_meme_piste(wet, usual):
    """Sans eux, un passage ne perd rien ; avec eux, il ne compte pas dans sa propre référence, qui cacherait la moitié de l'erreur."""
    laps = [DRY] * 7 + [WET] * len(wet)
    track = track_state(_trace(_field(laps)), {}, CHANGE)
    seen = usual_corner_times(_analyse([10.0] * 6 + wet, laps), track)
    assert [seen["V1", 8 + k] for k in range(len(wet))] == pytest.approx(usual, abs=0.02)


# ---------------------------------------------------------------- ma réaction à l'incident d'un autre

@pytest.mark.parametrize("wet_laps", [4, 1], ids=["d'autres tours mouillés", "un seul tour mouillé"])
@pytest.mark.parametrize("lifted", [False, True], ids=["à mon rythme", "je lève le pied"])
def test_passer_un_incident_au_rythme_de_la_pluie_n_est_pas_une_reaction(wet_laps, lifted):
    times = [DRY] * 6 + [WET] * wet_laps
    trace = _trace(_field(times))
    onset = _middle(times, 7)
    if lifted:   # 1 s perdue dans les 8 s où je passe l'incident
        k0, k1, mine = trace.index_at(onset), trace.index_at(onset + 8), trace.dist[0]
        d0, d1 = mine[k0], mine[k1]
        for k in range(k0, len(mine)):
            if mine[k] is not None:
                mine[k] = d0 + (mine[k] - d0) * 7 / 8 if k <= k1 else mine[k] - (d1 - d0) / 8
    trace.follow(track_state(trace, {}, CHANGE))
    seen = reaction.measure(trace, 0, onset, onset + 8.0, [], trace.t[-1], events.Settings())
    assert seen.my_reaction == (reaction.REACTION if lifted else reaction.NONE)
    assert seen.cost_s == pytest.approx(1.0 if lifted else 0.0, abs=0.15)


@pytest.mark.parametrize("wet_laps, every_time, expected", [
    (7, True, reaction.NONE), (7, False, reaction.REACTION), (3, False, reaction.NONE), (1, True, reaction.NONE),
], ids=["comme aux autres tours mouillés", "cette fois seulement", "trop peu de tours mouillés pour le dire", "un seul tour mouillé"])
def test_freiner_plus_tot_sous_la_pluie_n_est_pas_une_reaction(wet_laps, every_time, expected):
    """D'après ma télémétrie : au milieu du tour, je freine là où je ne freinais jamais sur le sec."""
    times = [DRY] * 6 + [WET] * wet_laps
    trace = _trace(_field(times))
    onset = _middle(times, 7)
    mine = [d if d is not None else 0.0 for d in trace.dist[0]]
    channels = {"t": trace.t, "lap_pct": [d % 1 for d in mine],
                "brake": [0.8 if d >= 6 and 0.5 <= d % 1 < 0.56 and (every_time or d < 7) else 0.0 for d in mine]}
    trace.follow(track_state(trace, {}, CHANGE))
    seen = reaction.measure(trace, 0, onset, onset + 8.0, [], trace.t[-1], events.Settings(), channels)
    assert seen.my_reaction == expected
