"""Repères de la voiture (car.py), équilibre jugé sur des voitures simulées (voiture_simulee.py) et budget d'adhérence.

L'examen complet, à repasser quand la règle change : `python -m tests.examen_techniques atelier|premier|…|sixieme|examen`.
Ici, une course par voiture, de quoi voir une régression en quelques secondes."""
import dataclasses
import json
import math

import pytest

from iretro import telemetrie
from iretro.formats import DRIVING, write_json
from iretro.telemetrie import car as car_refs
from iretro.telemetrie import extraction, grip, references, techniques
from iretro.telemetrie.car import WHEELBASE_M, quantile
from iretro.telemetrie.signals import Signals

from . import examen_techniques as exam
from . import voiture_simulee as sim

CARS = {c.name: c for c in (*sim.WORKSHOP, *sim.FIRST_EXAM, *sim.SECOND_EXAM, *sim.THIRD_EXAM, *sim.FOURTH_EXAM, *sim.FIFTH_EXAM, *sim.SIXTH_EXAM, *sim.EXAM)}


def _judged(run):
    s = Signals(run["channels"], run["front_weight"])
    score = exam.judge(run, techniques.detect(s, run["length_m"], run["laps"], run["corners"]))
    return s, [sum(x) for x in zip(*score.values())]


def _true_aero(car):
    """Appui de chaque essieu, en part du poids qu'il porte par (m/s)²."""
    total, front = car.downforce / car.mass / sim.G, car.front if car.aero_front is None else car.aero_front
    return total * front / car.front, total * (1 - front) / (1 - car.front)


@pytest.mark.parametrize("name, track", [("coupe-propulsion", "atelier-2"), ("tourisme-traction", "examen-1"),
                                         ("sport-prototype", "examen-7"), ("vieille-monoplace", "examen-6"),
                                         ("monoplace-ovale", "examen-8"), ("gt3-moteur-avant", "examen-10"), ("prototype-lourd", "examen-13")])
def test_voiture_inconnue_mesuree_et_ses_gestes_reconnus(name, track):
    car = CARS[name]
    s, (clear, found, said, wrong) = _judged(sim.race(car, sim.TRACKS[track](), 5, 9))
    assert s.car["steering_ratio"] == pytest.approx(car.ratio * car.wheelbase / WHEELBASE_M, rel=0.25)
    for axle, peak, mu, true_aero in zip(("front", "rear"), car.peak, car.mu, _true_aero(car)):
        assert s.car[axle]["aero_per_ms2"] == pytest.approx(true_aero, rel=0.1, abs=1.5e-5)
        if s.car[axle]["limit_seen"]:
            assert s.car[axle]["full_deg"] == pytest.approx(peak, rel=0.4)
            assert s.car[axle]["grip_g"] == pytest.approx(mu, rel=0.25)
    # une seule course, peu de gestes : un peu plus large que l'examen, qui juge à 85 %
    assert clear >= 5 and found >= 0.8 * clear and wrong <= 0.2 * said


def test_sans_hauteur_de_caisse():
    """Fichier d'avant 1.4 : l'appui se devine à l'adhérence qui monte avec la vitesse, le même pour les deux essieux."""
    run = sim.race(CARS["sport-prototype"], sim.TRACKS["examen-7"](), 5, 9)
    run["channels"] = {k: v for k, v in run["channels"].items() if not k.endswith("_height_mm")}
    s, (clear, found, said, wrong) = _judged(run)
    assert car_refs.downforce(s) is None and s.car["front"]["aero_per_ms2"] == s.car["rear"]["aero_per_ms2"] > 0
    assert clear >= 5 and found >= 0.85 * clear and wrong <= 0.2 * said


def test_piste_glissante_a_un_seul_endroit():
    """Un virage à 80 % de l'adhérence des autres : les gestes s'y jugent aussi bien, la dérive du pneu ne change pas."""
    car = CARS["coupe-propulsion"]
    _, (clear, found, said, wrong) = _judged(sim.race(car, sim.TRACKS["atelier-2"](), 5, 9, slippery=(3, 0.8)))
    assert clear >= 5 and found >= 0.85 * clear and wrong <= 0.2 * said


def test_roue_bloquee_jugee_a_sa_vraie_vitesse():
    """Une roue 55 % plus lente que la voiture est bloquée, même si elle tourne toujours un peu moins vite au frein."""
    run = sim.race(CARS["tourisme-integrale"], sim.TRACKS["examen-13"](), 8, 601)
    s = Signals(run["channels"], run["front_weight"])
    clear, found, _, wrong = exam.judge(run, techniques.detect(s, run["length_m"], run["laps"], run["corners"]))["wheel_lock"]
    assert clear >= 5 and found == clear and wrong == 0


def test_voiture_faussee_par_un_choc():
    """1,5° de travers à partir de la mi-course : relevé en ligne droite et retiré, les gestes restent les mêmes."""
    car = CARS["monoplace-ecole"]
    runs = [sim.race(car, sim.TRACKS["atelier-1"](), 6, 5, bent=bent) for bent in (0.0, 1.5)]
    (plain, _), (bent, score) = (_judged(r) for r in runs)
    assert plain.bent_deg < 0.3 and bent.bent_deg == pytest.approx(1.5, abs=0.3)
    assert bent.car["rear"]["full_deg"] == pytest.approx(plain.car["rear"]["full_deg"], rel=0.1)
    assert score[1] >= 0.85 * score[0]


def test_trop_peu_de_virages_pas_d_equilibre_invente():
    run = sim.race(CARS["coupe-propulsion"], sim.TRACKS["atelier-1"](), 1, 3)
    short = {k: v[:900] for k, v in run["channels"].items()}
    s = Signals(short, run["front_weight"])
    assert s.car is None
    kinds = {m["kind"] for m in techniques.detect(s, run["length_m"], run["laps"], run["corners"])}
    assert not kinds & {"understeer", "oversteer", "four_wheel_drift", "spin"}


def test_course_trop_prudente_pas_de_pneu_invente():
    """Jamais près de la limite : la force monte toujours avec la dérive, rien ne dit où elle plafonne."""
    slip = [0.002 * k for k in range(1, 1000)]
    _, full, _, seen = car_refs.tyre(slip, [2.5 * car_refs.saturation(x / 12) for x in slip])
    assert not seen and full >= 2.4 * quantile(slip, 0.95)                  # un minimum : jamais dit glisser à tort
    _, full, _, seen = car_refs.tyre([5 * x for x in slip], [2.5 * car_refs.saturation(5 * x / 12) for x in slip])
    assert seen and full == pytest.approx(12, rel=0.05)


# ---------------------------------------------------------------- la piste change en pleine course

def _end_to_end(runs):
    """Plusieurs courses de la même voiture mises bout à bout, et l'instant où commence chacune."""
    whole, starts = {**runs[0], "laps": []}, []
    whole["channels"], whole["truth"] = ({k: [] for k in runs[0][name]} for name in ("channels", "truth"))
    for run in runs:
        t, travelled = whole["channels"]["t"], whole["truth"]["travelled"]
        later, further = (t[-1] + 1 / 60, travelled[-1]) if t else (0.0, 0.0)
        starts.append(later)
        whole["laps"] += [{"n": len(whole["laps"]) + 1 + k, "debut_s": x["debut_s"] + later, "fin_s": x["fin_s"] + later}
                          for k, x in enumerate(run["laps"])]
        for name, moved, by in (("channels", "t", later), ("truth", "travelled", further)):
            for k, values in run[name].items():
                whole[name][k] += [round(x + by, 3) for x in values] if k == moved else values
    return whole, starts


@pytest.fixture(scope="module")
def rain():
    """Sec, mouillé, sec : quatre tours de chaque, avec la même voiture."""
    car = CARS["coupe-propulsion"]
    wet = dataclasses.replace(car, mu=tuple(0.65 * x for x in car.mu))
    return _end_to_end([sim.race(c, sim.TRACKS["atelier-2"](), 4, seed) for c, seed in ((car, 9), (wet, 10), (car, 11))])


@pytest.mark.parametrize("compared, share", [([1], 0.65), ([0, 2], 1.0)])
def test_la_pluie_en_pleine_course(rain, compared, share):
    """Chaque état de la piste se juge sur ses propres repères, que ce soit celui où j'ai le plus roulé ou l'autre."""
    run, starts = rain
    ends = [*starts[1:], run["channels"]["t"][-1] + 1]
    telem = {"channels": run["channels"], "track": {"length_m": run["length_m"]}, "vehicle": {"front_weight": run["front_weight"]}}
    doc = telemetrie.calculer(telem, run["laps"], run["corners"], {}, periodes=[{"debut_s": starts[k], "fin_s": ends[k]} for k in compared])
    assert doc["car"]["source"] == references.PART_OF_RACE
    assert doc["car"]["measured"]["rear"]["grip_g"] == pytest.approx(share * CARS["coupe-propulsion"].mu[1], rel=0.2)
    for a, b in zip(starts, ends):
        here = [m for m in doc["techniques"] if a <= m["start_s"] and m["end_s"] < b]
        i, j = (sum(t < x for t in run["channels"]["t"]) for x in (a, b))
        part = {**run, **{name: {k: v[i:j] for k, v in run[name].items()} for name in ("channels", "truth")}}
        clear, found, said, wrong = (sum(x) for x in zip(*exam.judge(part, here).values()))
        assert clear >= 5 and found >= 0.8 * clear and wrong <= 0.2 * said
        assert any(m["measures"].get("at_limit") for m in here)
    assert doc["techniques"] == sorted(doc["techniques"], key=techniques.IN_ORDER)


def test_la_piste_change_entre_deux_gestes(rain):
    """Au milieu d'un geste, la limite attend que je sois à fond en ligne droite : aucun n'est coupé, perdu ni compté deux fois."""
    run, starts = rain
    s = Signals(run["channels"], run["front_weight"])
    moments = techniques.detect(s, run["length_m"], run["laps"], run["corners"])
    assert len(moments) > 100
    for m in moments:
        at = s.quiet_from((m["start_s"] + m["end_s"]) / 2)
        assert m["end_s"] <= at and not any(x["start_s"] < at < x["end_s"] for x in moments)
    assert all(t <= s.quiet_from(t) < t + 20 for t in starts[1:])
    assert (s.quiet_from(s.t[0] - 5), s.quiet_from(s.t[-1] + 5)) == (s.t[0] - 5, math.inf)


def test_moins_d_un_tour_n_est_pas_mesure(rain):
    """Quelques secondes de ligne droite entre deux averses : un petit virage n'y devient pas un vrai, ni un freinage la limite."""
    run, starts = rain
    s = Signals(run["channels"], run["front_weight"])
    lap = run["laps"][1]
    for end_s, measured in ((lap["fin_s"], True), (lap["debut_s"] + 12, False), (lap["debut_s"], False)):
        part = s.measured_during([lap["debut_s"] <= t < end_s for t in s.t])
        assert (part.car is not None, part.max_braking is not None, part.max_lat != s.max_lat) == (measured,) * 3
        assert part.valid is s.valid


# ---------------------------------------------------------------- course trop courte : mes autres courses

def _doc(vehicle, full, source="race", samples=9000, rear_seen=True, aero=0.0, aero_source="ride height"):
    axle = {"full_deg": full, "grip_g": 1.5, "aero_per_ms2": 0.0, "limit_seen": True, "usual": 0.4, "usual_p90": 0.6}
    return {"format": DRIVING.name, "version": DRIVING.version, "race": "x", "telemetry": {}, "track_length_m": 1000.0,
            "segmentation": {"source": "analyse.json", "corners": []}, "corners": [], "passes": [], "techniques": [], "grip": None,
            "car": {"vehicle": vehicle, "source": source, "races": [], "bent_deg": 0.0,
                    "measured": {"rear_axle_m": 1.4, "steering_ratio": 13.0, "aero_per_ms2": aero, "aero_source": aero_source, "samples": samples,
                                 "front": axle, "rear": {**axle, "limit_seen": rear_seen}}}}


def _write(root, **docs):
    for name, doc in docs.items():
        (root / "courses" / name).mkdir(parents=True, exist_ok=True)
        write_json(DRIVING.path(root / "courses" / name), doc)


CAR = {"id": 7, "version": "2026.12"}


def _refs(full, **kw):
    return _doc(CAR, full, **kw)["car"]["measured"]


def test_reperes_de_mes_autres_courses(tmp_path):
    """Course trop courte pour mesurer la voiture : ni elle-même, ni une autre voiture, ni une course qui a emprunté."""
    old = {"id": 7, "version": "2026.09"}
    _write(tmp_path, a=_doc(CAR, 5.0), b=_doc(CAR, 6.0), c=_doc(CAR, 7.0), ancienne=_doc(old, 20.0),
           autre=_doc({"id": 8, "version": "2026.12"}, 30.0), empruntee=_doc(CAR, 40.0, source="other races"),
           pluie=_doc(CAR, 45.0, source=references.PART_OF_RACE),
           courte=_doc(CAR, 50.0, samples=3000), avant={**_doc(CAR, 60.0), "version": "1.4"})
    refs, source, races = references.complete(tmp_path, CAR, "c", None)
    assert refs["front"]["full_deg"] == 5.5 and races == ["a", "b"] and source == "other races"
    new = {"id": 7, "version": "2027.03"}                                   # nouvelle physique : faute de mieux...
    assert references.complete(tmp_path, new, "c", None)[2] == ["a", "ancienne", "b"]
    own = _refs(9.0, samples=3000)                                          # ... mais une mesure, même courte, vaut mieux
    assert references.complete(tmp_path, new, "c", own) == (own, "race", [])
    assert references.complete(tmp_path, CAR, "c", own)[1] == "other races"
    for unknown in ({"id": 9}, {}):
        assert references.complete(tmp_path, unknown, "c", None) == (None, None, [])


def test_course_mouillee_jugee_sur_elle_meme(tmp_path):
    """Trop courte, elle ne s'en remet pas pour autant à une course au sec : sur l'eau, le pneu ne tient ni autant, ni au même angle."""
    _write(tmp_path, seche=_doc(CAR, 5.0), mouillee=_doc(CAR, 9.0, source=references.WET_RACE))
    run = sim.race(CARS["coupe-propulsion"], sim.TRACKS["atelier-2"](), 1, 9)
    telem = {"channels": run["channels"], "track": {"length_m": run["length_m"]}, "vehicle": {**CAR, "front_weight": run["front_weight"]}}
    dry, wet = (telemetrie.calculer(telem, run["laps"], run["corners"], {}, {"conditions": {"wet_track_pct": share}}, tmp_path)["car"]
                for share in (0.0, 100.0))
    assert dry["source"] == "other races" and dry["races"] == ["seche"]     # la course mouillée ne prête rien non plus
    assert wet["source"] == references.WET_RACE and wet["races"] == []
    assert wet["measured"] == Signals(run["channels"], run["front_weight"]).car


def test_essieu_loin_de_sa_limite_repris_a_mes_autres_courses(tmp_path):
    """Course assez longue, mais arrière jamais poussé : son pneu vient d'une autre course, mon ordinaire reste le mien."""
    own = _refs(5.0, rear_seen=False)
    assert references.complete(tmp_path, CAR, "c", own) == (own, "race", [])
    _write(tmp_path, a=_doc(CAR, 10.0), devine=_doc(CAR, 30.0, aero_source="grip"))
    # six courses plus récentes qui n'ont pas montré la limite non plus ne cachent pas celle qui l'a montrée
    _write(tmp_path, **{f"prudente{k}": _doc(CAR, 20.0, rear_seen=False) for k in range(6)})
    refs, source, races = references.complete(tmp_path, CAR, "c", own)
    assert (source, races, refs["front"]) == ("race", ["a"], own["front"])
    assert refs["rear"] == {**own["rear"], "full_deg": 10.0, "usual": 0.2, "usual_p90": 0.3}
    assert references.complete(tmp_path, CAR, "c", None)[0]["rear"]["full_deg"] == 10.0
    assert references.complete(tmp_path, CAR, "c", _refs(5.0)) == (_refs(5.0), "race", [])


def test_appui_lu_sur_la_caisse_prefere_a_l_appui_devine(tmp_path):
    _write(tmp_path, devine=_doc(CAR, 9.0, aero=0.0002, aero_source="grip"))
    assert references.complete(tmp_path, CAR, "c", None)[2] == ["devine"]
    _write(tmp_path, mesure=_doc(CAR, 5.0, aero=0.0007))
    refs, _, races = references.complete(tmp_path, CAR, "c", None)
    assert races == ["mesure"] and refs["aero_per_ms2"] == 0.0007 and refs["aero_source"] == "ride height"


def test_une_course_de_plus_ne_refait_pas_toutes_les_autres(tmp_path):
    own = _refs(5.0, rear_seen=False)
    _write(tmp_path, **{f"r{k}": _doc(CAR, 6.0) for k in range(4)})
    races = references.complete(tmp_path, CAR, "c", own)[2]
    assert len(races) == 4 and references.settled(tmp_path, CAR, "c", own, races)
    _write(tmp_path, r4=_doc(CAR, 6.0))                                     # moins de cinq prêteuses : elle compte
    assert not references.settled(tmp_path, CAR, "c", own, races)
    races = references.complete(tmp_path, CAR, "c", own)[2]
    _write(tmp_path, r5=_doc(CAR, 6.0), r6=_doc(CAR, 6.0))                  # déjà cinq : rien à refaire
    assert references.settled(tmp_path, CAR, "c", own, races)
    _write(tmp_path, r0=_doc(CAR, 6.0, rear_seen=False))                    # une prêteuse ne l'est plus
    assert not references.settled(tmp_path, CAR, "c", own, races)


def test_circuit_plat_appui_non_lu_sur_la_caisse():
    """Sans relief, rien ne dit de combien la caisse s'enfonce pour un poids connu : l'appui se devine comme avant."""
    track = sim.TRACKS["examen-7"]()
    track.crest = [0.05 * x for x in track.crest]
    run = sim.race(CARS["sport-prototype"], track, 5, 9)
    s = Signals(run["channels"], run["front_weight"])
    assert s.heights and car_refs.downforce(s) is None and s.car["aero_source"] == "grip"


def test_portance_ne_renverse_pas_le_freinage():
    """Une voiture que l'air soulève : la charge calculée ne tombe jamais à zéro, même à très haute vitesse."""
    s = Signals((run := sim.race(CARS["sport-prototype"], sim.TRACKS["atelier-2"](), 2, 9))["channels"], run["front_weight"])
    s.use_car({**s.car, "aero_per_ms2": -0.01})
    assert all(-x / 0.3 == pytest.approx(g) for x, g, v in zip(s.lon, s.braking_g, s.speed) if v > 60)


@pytest.mark.parametrize("name, laps", [("berline-course", 2), ("stock-car", 4)])
def test_voiture_lourde_toujours_lisible(name, laps):
    assert Signals((run := sim.race(CARS[name], sim.TRACKS["examen-10"](), laps, 9))["channels"], run["front_weight"]).car


def test_reperes_repris_servent_aussi_au_freinage():
    """Freinage à la limite : avec des repères repris, l'appui compte comme s'il avait été mesuré sur la course."""
    s = Signals((run := sim.race(CARS["sport-prototype"], sim.TRACKS["atelier-2"](), 3, 9))["channels"], run["front_weight"])
    measured, before = s.car, (s.braking_g, s.max_braking)
    assert measured["aero_per_ms2"] > 0
    s.use_car(None)
    assert s.max_braking > before[1]
    s.use_car(measured)
    assert (s.braking_g, s.max_braking) == before


def test_course_trop_courte_refaite_quand_une_autre_la_renseigne(tmp_path):
    course = telemetrie_synthetique(tmp_path)
    doc = DRIVING.load(course)
    vehicle = {"id": 7, "version": "2026.12"}
    short = {**doc, "car": {"vehicle": vehicle, "source": None, "races": [], "bent_deg": 0.0, "measured": None}}
    DRIVING.write(course, short)
    assert telemetrie.a_jour(course)                                         # rien à lui prêter : on n'y revient pas
    (tmp_path / "courses" / "longue").mkdir()
    DRIVING.write(tmp_path / "courses" / "longue", _doc(vehicle, 5.0))
    assert not telemetrie.a_jour(course)
    DRIVING.write(course, {**short, "car": {**short["car"], "source": "other races", "races": ["longue"], "measured": {}}})
    assert telemetrie.a_jour(course)
    for alone in references.ALONE:
        DRIVING.write(course, {**short, "car": {**short["car"], "source": alone}})
        assert telemetrie.a_jour(course)                                     # la piste a changé ou était mouillée : elle n'emprunte rien
    DRIVING.write(course, {**short, "car": {**short["car"], "bent_deg": None}})
    assert telemetrie.a_jour(course)                                         # sans les voies de l'équilibre, inutile


def test_poids_de_chaque_roue_dans_la_feuille_de_reglages():
    def wheel(n):
        return {"CornerWeight": f"{n} N", "RideHeight": "55 mm"}
    setup = {"Chassis": {"LeftFront": wheel(1132), "RightFront": wheel(1132), "LeftRear": wheel(1365), "RightRear": wheel(1365)}}
    assert extraction.part_avant({"CarSetup": setup}) == pytest.approx(0.4533, abs=1e-4)
    del setup["Chassis"]["LeftRear"]
    assert extraction.part_avant({"CarSetup": setup}) is None and extraction.part_avant({}) is None


# ---------------------------------------------------------------- budget d'adhérence

def test_budget_d_adherence():
    """Quatre passages qui freinent puis tournent ; au troisième tour, un creux entre les deux."""
    hz, lap_s, length = 60, 20.0, 1000.0
    ch = {k: [] for k in ("t", "lap_pct", "lat_accel_g", "long_accel_g")}
    for i in range(int(4 * lap_s * hz)):
        n, x = divmod(i / hz, lap_s)
        angle = min(1.0, max(0.0, (x - 6) / 3)) * math.pi / 2       # du freinage pur au virage pur
        level = 0.0 if not 5 <= x <= 11 else 1.0 if n == 2 and 7 <= x <= 8 else 1.6
        for k, v in (("t", i / hz), ("lap_pct", x / lap_s), ("lat_accel_g", level * math.sin(angle)), ("long_accel_g", -level * math.cos(angle))):
            ch[k].append(v)
    laps = [{"n": n + 1, "debut_s": n * lap_s, "fin_s": (n + 1) * lap_s} for n in range(4)]
    passes = [{"id": f"V1-T{n}", "corner": "V1", "lap": n, "start_s": (n - 1) * lap_s + 2, "end_s": n * lap_s - 2, "time_s": 16.0,
               "clean": True, "min_speed_m": 500.0, "braking": {"start_m": 260.0}} for n in range(1, 5)]
    doc = grip.budget(ch, length, laps, passes)
    assert max(x for x in doc["best_g"] if x) == pytest.approx(1.6, abs=0.02)
    full, dip = passes[0]["grip"], passes[2]["grip"]
    assert full["used_pct"] == pytest.approx(100, abs=1) and dip["used_pct"] < 95
    assert dip["lowest_pct"] == pytest.approx(62.5, abs=2) and 350 <= dip["lowest_m"] <= 400
    assert grip.budget({"t": ch["t"], "lap_pct": ch["lap_pct"]}, length, laps, passes) is None

    # un virage qui commence ou finit sur la ligne : l'horloge des tours y tombe à quelques centièmes près
    for start, end in ((-0.03, -2), (2, 0.03)):
        for q in passes:
            q.pop("grip", None)
            q["start_s"], q["end_s"] = (q["lap"] - 1) * lap_s + start, q["lap"] * lap_s + end
        assert grip.budget(ch, length, laps, passes)["best_g"].count(None) <= 20
        assert all("grip" in q for q in passes)


def test_fichier_d_avant_relu(tmp_path):
    """Un pilotage.json 1.3 se lit, sans repères ni budget, et n'est plus à jour."""
    r = telemetrie_synthetique(tmp_path)
    doc = json.loads(DRIVING.path(r).read_text(encoding="utf-8"))
    assert doc["version"] == DRIVING.version and "car" in doc and "grip" in doc
    del doc["car"], doc["grip"]
    DRIVING.path(r).write_text(json.dumps({**doc, "version": "1.3"}), encoding="utf-8")
    assert DRIVING.load(r)["car"] is None and DRIVING.load(r)["grip"] is None and not telemetrie.a_jour(r)
    old = _doc({"id": 7}, 5.0)
    for axle in ("front", "rear"):          # 1.4 : un seul appui pour la voiture
        old["car"]["measured"][axle] = {k: v for k, v in old["car"]["measured"][axle].items() if k not in ("aero_per_ms2", "limit_seen")}
    old["car"]["measured"]["aero_per_ms2"] = 0.0003
    del old["car"]["measured"]["aero_source"]
    write_json(DRIVING.path(r), {**old, "version": "1.4"})
    assert DRIVING.load(r)["car"]["measured"]["rear"] == {"full_deg": 5.0, "grip_g": 1.5, "usual": 0.4, "usual_p90": 0.6,
                                                          "aero_per_ms2": 0.0003, "limit_seen": True}
    assert DRIVING.load(r)["car"]["measured"]["aero_source"] == "grip"


def telemetrie_synthetique(root):
    from iretro.telemetrie import synthetique
    r = synthetique.ecrire(root)
    telemetrie.analyser_dossier(r["dossier"], dossier_ibt=r["ibt"].parent)
    return r["dossier"]
