"""Page « Analyses » : la vue (iretro.analyses_view), ses actions (iretro.analyses_actions) et ses adresses
(iretro.server). Rien n'est lancé pour de vrai : le lancement et le Planificateur de tâches sont remplacés."""
import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from iretro import analyses_actions, analyses_view, batch_state, planification, server
from iretro.formats import ANALYSIS_SETTINGS, INDEX, write_json

NOW = datetime(2026, 12, 20, 21, 0, 0)
SCHEMA = json.loads((Path(__file__).resolve().parent.parent / "docs" / "schemas" / "analyses-view.schema.json").read_text(encoding="utf-8"))


def stamp(day: int, hour: int, minute: int = 0) -> float:
    return datetime(2026, 12, day, hour, minute).timestamp()


def valid(view: dict) -> dict:
    errors = list(Draft202012Validator(SCHEMA).iter_errors(view))
    assert not errors, "\n".join(f"{list(e.absolute_path)} : {e.message}" for e in errors)
    return view


@pytest.fixture()
def root(tmp_path) -> Path:
    index = {"format": INDEX.name, "version": INDEX.version,
             "courses": [{"id": "rf_1600_oulton_park7", "date": "2026-12-18T19:00:00", "circuit": "Oulton Park"}]}
    (tmp_path / "courses" / "rf_1600_oulton_park7").mkdir(parents=True)
    (tmp_path / "courses" / "rf_1600_oulton_park7" / "course.json").write_bytes(b"x" * 1_000_000)
    write_json(tmp_path / "courses" / "index.json", index)
    (tmp_path / "lot").mkdir()
    return tmp_path


def etat(root: Path, **replays) -> None:
    batch_state.save_state(root / "lot" / "etat.json", {"version": 1, "dernier_lot": "2026-12-19T00:30:00", "replays": replays})


REPLAYS = [("rf_1600_oulton_park8.rpy", stamp(20, 19, 20)), ("rf_1600_oulton_park9.rpy", stamp(20, 20, 5))]


def starter(root: Path, calls: list):
    """Remplace le lancement du lot : note la commande et pose le verrou comme le ferait le lot."""
    def spawn(cmd):
        calls.append(cmd)
        replays = cmd[cmd.index("--replay") + 1:cmd.index("--replay") + 2] if "--replay" in cmd else []
        (root / "lot" / "lot.verrou").write_text(json.dumps({"pid": os.getpid(), "started": "2026-12-20T21:00:00", "replays": replays}))
    return spawn


def closed() -> bool:
    return False


def test_vue_vide_conforme_au_schema(root):
    view = valid(analyses_view.build(root, NOW, replays=[], free_bytes=500_000_000_000))
    assert view["queue"] == [] and view["running"] is None and view["history"] == []
    assert view["disk"] == {"free_gb": 500.0, "races_left": 500_000}   # 1 Mo la course mesurée
    assert view["auto"] == {"nightly": False, "time": "00:00", "shutdown": False, "next_run": None, "ready_at": None}


def test_file_d_attente_dans_l_ordre_avec_l_heure_de_fin(root):
    etat(root)
    ANALYSIS_SETTINGS.write(root / "lot", {"nightly": True, "time": "00:00", "shutdown": True})
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))
    assert [q["id"] for q in view["queue"]] == ["rf_1600_oulton_park8", "rf_1600_oulton_park9"]
    assert view["queue"][0]["track"] == "Oulton Park"            # reconnu d'après mes courses déjà analysées
    # lancement à minuit, 35 min par course (aucune analyse faite : durée par défaut)
    assert [q["ready_at"] for q in view["queue"]] == ["2026-12-21T00:35:00", "2026-12-21T01:10:00"]
    assert view["auto"]["next_run"] == "2026-12-21T00:00:00" and view["auto"]["ready_at"] == "2026-12-21T01:10:00"
    assert view["auto"]["shutdown"] is True


def test_durée_habituelle_prise_sur_les_analyses_faites(root):
    etat(root, **{"a.rpy": {"statut": "fait", "duree_min": 50.0, "essais": 1, "dernier_essai": "2026-12-19T01:00:00"},
                  "b.rpy": {"statut": "fait", "duree_min": 30.0, "essais": 1, "dernier_essai": "2026-12-19T02:00:00"}})
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS[:1], free_bytes=10**12))
    assert view["queue"][0]["ready_at"] == "2026-12-20T21:40:00"   # maintenant + 40 min (médiane)


def test_analyse_en_cours_exclue_de_la_file(root):
    etat(root, **{"rf_1600_oulton_park8.rpy": {"statut": "en_cours", "essais": 1, "dernier_essai": "2026-12-20T20:50:00"}})
    (root / "lot" / "lot.verrou").write_text(str(os.getpid()))
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))
    assert view["running"]["id"] == "rf_1600_oulton_park8"
    assert view["running"]["ready_at"] == "2026-12-20T21:25:00" and 0 < view["running"]["progress"] < 1
    assert [q["id"] for q in view["queue"]] == ["rf_1600_oulton_park9"]
    assert view["queue"][0]["ready_at"] == "2026-12-20T22:00:00"   # après celle qui tourne


def test_une_analyse_en_cours_ne_change_pas_can_run(root):
    # can_run dit que ce PC pilote iRacing : la page s'en sert pour montrer « Arrêter l'analyse ».
    (root / "lot" / "lot.verrou").write_text(str(os.getpid()))
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12, can_run=True))
    assert view["running"] is not None and view["can_run"] is True


def test_sans_verrou_rien_ne_tourne(root):
    etat(root, **{"rf_1600_oulton_park8.rpy": {"statut": "en_cours", "essais": 1, "dernier_essai": "2026-12-20T20:50:00"}})
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))
    assert view["running"] is None            # un lot planté laisse « en_cours » : la course est reprise
    assert "rf_1600_oulton_park8" in [q["id"] for q in view["queue"]]


def test_historique_par_nuit_avec_échecs_dits_en_clair(root):
    etat(root, **{
        "rf_1600_oulton_park7.rpy": {"statut": "fait", "essais": 1, "dernier_essai": "2026-12-19T01:10:00"},
        "x.rpy": {"statut": "echec", "essais": 1, "dernier_essai": "2026-12-19T01:50:00", "etapes": {"archive": "ok", "retro": "echec"}},
        "y.rpy": {"statut": "abandonne", "essais": 3, "dernier_essai": "2026-12-18T00:40:00", "etapes": {"extraction": "echec"}},
        "z.rpy": {"statut": "en_cours", "essais": 1, "dernier_essai": "2026-12-20T20:50:00"},
    })
    view = valid(analyses_view.build(root, NOW, replays=[], free_bytes=10**12))
    assert [h["night"] for h in view["history"]] == ["2026-12-18", "2026-12-17"]   # 1 h du matin : la nuit d'avant
    first, second = view["history"]
    ready = next(r for r in first["races"] if r["status"] == "ready")
    assert ready["track"] == "Oulton Park" and ready["date"] == "2026-12-18T19:00:00"
    failed = next(r for r in first["races"] if r["status"] == "failed")
    assert failed["reason"] == "filming" and failed["will_retry"] is True
    assert second["races"][0]["status"] == "abandoned" and second["races"][0]["reason"] == "data"
    assert second["races"][0]["will_retry"] is False


# ---------------------------------------------------------------- nuit sautée
def nightly(root: Path, since: str = "2026-12-18T20:00:00", time_: str = "00:00") -> None:
    ANALYSIS_SETTINGS.write(root / "lot", {"nightly": True, "time": time_, "shutdown": False, "since": since})


def ran(root: Path, start: datetime, end: datetime) -> None:
    f = root / "lot" / "journal" / f"{start:%Y-%m-%d_%H%M}.log"
    f.parent.mkdir(exist_ok=True)
    f.write_text("x")
    os.utime(f, (end.timestamp(), end.timestamp()))


EVENING_RACE = (("rf_1600_oulton_park8.rpy", stamp(19, 19)),)


def missed(root: Path, now: datetime = NOW, replays=EVENING_RACE) -> list[str]:
    view = valid(analyses_view.build(root, now, replays=list(replays), free_bytes=10**12))
    return [h["night"] for h in view["history"] if h["missed"]]


def test_nuit_sautee_dite_dans_l_historique(root):
    etat(root)
    nightly(root)
    assert missed(root) == ["2026-12-19"]                # course du 19 au soir, rien n'a tourné à minuit
    view = analyses_view.build(root, NOW, replays=[("rf_1600_oulton_park8.rpy", stamp(19, 19))], free_bytes=10**12)
    assert view["history"][0]["races"] == [] and len(view["queue"]) == 1


def test_nuit_sautee_reste_dite_apres_l_analyse_du_lendemain(root):
    etat(root, **{"rf_1600_oulton_park8.rpy": {"statut": "fait", "essais": 1, "dernier_essai": "2026-12-20T18:00:00"}})
    nightly(root)
    ran(root, datetime(2026, 12, 20, 18), datetime(2026, 12, 20, 18, 40))
    assert missed(root) == ["2026-12-19"]


def test_course_finie_puis_relancee_ne_fait_pas_dire_ses_nuits_sautees(root):
    etat(root, **{"rf_1600_oulton_park8.rpy": {"statut": "fait", "essais": 1, "dernier_essai": "2026-12-20T18:00:00"}})
    nightly(root)
    ran(root, datetime(2026, 12, 19, 20), datetime(2026, 12, 19, 21))     # le premier essai, avant minuit
    ran(root, datetime(2026, 12, 20, 18), datetime(2026, 12, 20, 18, 40))
    assert missed(root) == []


def test_nuit_faite_ou_sans_course_n_est_pas_sautee(root):
    etat(root)
    nightly(root)
    assert missed(root, replays=()) == []                                         # rien n'attendait
    assert missed(root, replays=[("rf_1600_oulton_park8.rpy", stamp(20, 19))]) == []   # courue après
    ran(root, datetime(2026, 12, 19, 22), datetime(2026, 12, 20, 0, 30))               # lancée avant, encore en route
    assert missed(root) == []


def test_nuit_analysee_le_matin_n_est_pas_sautee(root):
    etat(root)
    nightly(root)
    ran(root, datetime(2026, 12, 20, 9), datetime(2026, 12, 20, 9, 40))
    assert missed(root) == []


def test_nuit_d_avant_le_reglage_ou_a_peine_commencee_n_est_pas_sautee(root):
    etat(root)
    nightly(root, since="2026-12-20T10:00:00")
    assert missed(root) == []
    nightly(root)
    assert missed(root, now=datetime(2026, 12, 20, 0, 5)) == []        # l'analyse démarre peut-être
    assert missed(root, now=datetime(2026, 12, 20, 0, 20)) == ["2026-12-19"]


def test_depuis_quand_ne_bouge_que_si_l_heure_change(root):
    on = {"nightly": True, "time": "00:00", "shutdown": False}
    first, later = datetime(2026, 12, 18, 20), datetime(2026, 12, 20, 9)
    analyses_view.write_settings(root, on, first)
    analyses_view.write_settings(root, {**on, "shutdown": True}, later)
    assert analyses_view.scheduled_since(root) == first
    analyses_view.write_settings(root, {**on, "time": "01:00"}, later)
    assert analyses_view.scheduled_since(root) == later


def test_reglages_d_avant_prennent_la_date_du_fichier(root):
    path = ANALYSIS_SETTINGS.path(root / "lot")
    write_json(path, {"format": ANALYSIS_SETTINGS.name, "version": "1.0", "nightly": True, "time": "00:00", "shutdown": False})
    os.utime(path, (stamp(18, 20), stamp(18, 20)))
    etat(root)
    assert analyses_view.scheduled_since(root) == datetime(2026, 12, 18, 20) and missed(root) == ["2026-12-19"]


# ---------------------------------------------------------------- course abandonnée
def test_course_abandonnee_se_relance_tant_qu_iracing_a_son_replay(root):
    etat(root, **{"rf_1600_oulton_park8.rpy": {"statut": "abandonne", "essais": 3, "dernier_essai": "2026-12-20T00:10:00"}})
    def race(replays):
        return valid(analyses_view.build(root, NOW, replays=replays, free_bytes=10**12))["history"][0]["races"][0]
    assert race(REPLAYS)["can_retry"] is True and race([])["can_retry"] is False
    calls = []
    analyses_actions.run(root, {"id": "rf_1600_oulton_park8"}, replays=REPLAYS, spawn=starter(root, calls), runnable=True, sim_open=closed)
    assert calls[0][1:] == ["-m", "iretro.lot", "--replay", "rf_1600_oulton_park8.rpy"]
    (root / "lot" / "lot.verrou").unlink()
    with pytest.raises(analyses_actions.ActionError) as e:
        analyses_actions.run(root, {"id": "rf_1600_oulton_park8"}, replays=[], spawn=calls.append, runnable=True, sim_open=closed)
    assert e.value.status == 404


def test_reglages_par_defaut_et_fichier_abime(root):
    assert analyses_view.read_settings(root) == analyses_view.DEFAULT_SETTINGS
    (root / "lot" / "analysis_settings.json").write_text("{pas du json")
    assert analyses_view.read_settings(root) == analyses_view.DEFAULT_SETTINGS


def test_circuit_reconnu_meme_sans_le_mot_circuit():
    tracks = ["Oulton Park Circuit", "Spa-Francorchamps"]
    assert analyses_view.guess_track("rf_1600_oulton_park9", tracks) == "Oulton Park Circuit"
    assert analyses_view.guess_track("bmw_spa_francorchamps2", tracks) == "Spa-Francorchamps"
    assert analyses_view.guess_track("inconnu3", tracks) is None


def test_prochain_passage():
    assert analyses_view.next_run(NOW, "23:00") == datetime(2026, 12, 20, 23, 0)
    assert analyses_view.next_run(NOW, "01:00") == datetime(2026, 12, 21, 1, 0)


# ---------------------------------------------------------------- actions
def test_lancer_tout_et_une_seule_course(root):
    etat(root)
    calls = []
    out = analyses_actions.run(root, {"shutdown": True}, replays=REPLAYS, spawn=starter(root, calls), runnable=True, sim_open=closed)
    assert out == {"started": True, "count": 2}
    assert calls[0][1:] == ["-m", "iretro.lot", "--eteindre"]
    (root / "lot" / "lot.verrou").unlink()
    analyses_actions.run(root, {"id": "rf_1600_oulton_park9"}, replays=REPLAYS, spawn=starter(root, calls), runnable=True, sim_open=closed)
    assert calls[1][1:] == ["-m", "iretro.lot", "--replay", "rf_1600_oulton_park9.rpy"]


def test_lancer_refuse_ailleurs_que_sous_windows_ou_pendant_une_analyse(root):
    etat(root)
    with pytest.raises(analyses_actions.ActionError) as e:
        analyses_actions.run(root, {}, replays=REPLAYS, spawn=lambda c: None, runnable=False)
    assert e.value.status == 409
    (root / "lot" / "lot.verrou").write_text(str(os.getpid()))
    with pytest.raises(analyses_actions.ActionError, match="déjà en cours"):
        analyses_actions.run(root, {}, replays=REPLAYS, spawn=lambda c: None, runnable=True)
    (root / "lot" / "lot.verrou").unlink()
    with pytest.raises(analyses_actions.ActionError) as e:
        analyses_actions.run(root, {"id": "inconnue"}, replays=REPLAYS, spawn=lambda c: None, runnable=True)
    assert e.value.status == 404
    with pytest.raises(analyses_actions.ActionError, match="Aucune course"):
        analyses_actions.run(root, {}, replays=[], spawn=lambda c: None, runnable=True)


def test_lancer_refuse_quand_iracing_est_deja_ouvert(root):
    etat(root)
    calls = []
    with pytest.raises(analyses_actions.ActionError, match="iRacing est ouvert") as e:
        analyses_actions.run(root, {}, replays=REPLAYS, spawn=calls.append, runnable=True, sim_open=lambda: True)
    assert e.value.status == 409 and calls == []


def test_lancer_dit_quand_le_lot_ne_demarre_pas(root):
    etat(root)
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    with pytest.raises(analyses_actions.ActionError, match="pas démarré") as e:
        analyses_actions.run(root, {}, replays=REPLAYS, spawn=lambda c: dead, runnable=True, sim_open=closed)
    assert e.value.status == 500
    # lent à démarrer mais vivant : on répond quand même, la page le verra à sa prochaine lecture
    out = analyses_actions.run(root, {}, replays=REPLAYS, spawn=lambda c: None, runnable=True, sim_open=closed, start_timeout_s=0)
    assert out["started"] is True


def test_verrou_d_un_lot_arrete_ne_bloque_rien(root):
    etat(root, **{"rf_1600_oulton_park8.rpy": {"statut": "en_cours", "essais": 1, "dernier_essai": "2026-12-20T20:50:00"}})
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    (root / "lot" / "lot.verrou").write_text(json.dumps({"pid": dead.pid, "started": "2026-12-20T20:49:00",
                                                         "replays": ["rf_1600_oulton_park8.rpy"]}))
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))
    assert view["running"] is None and "rf_1600_oulton_park8" in [q["id"] for q in view["queue"]]


def test_entre_deux_courses_on_ne_devine_pas(root):
    # La première course est finie, la seconde pas commencée (ou sautée faute de place) : barre sans nom.
    etat(root, **{"rf_1600_oulton_park8.rpy": {"statut": "fait", "essais": 1, "dernier_essai": "2026-12-20T20:30:00"}})
    (root / "lot" / "lot.verrou").write_text(json.dumps({"pid": os.getpid(), "started": "2026-12-20T20:29:00",
                                                         "replays": ["rf_1600_oulton_park8.rpy", "rf_1600_oulton_park9.rpy"]}))
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))
    assert view["running"]["id"] is None


def test_course_lancee_en_cours_des_le_verrou_avant_son_traitement(root):
    # Le lot vient de démarrer : il attend qu'iRacing se ferme ou archive le replay, rien n'est encore
    # « en_cours » dans etat.json, mais son verrou dit quelle course il traite.
    etat(root, **{"rf_1600_oulton_park9.rpy": {"statut": "fait", "essais": 1, "dernier_essai": "2026-12-19T01:00:00"}})
    (root / "lot" / "lot.verrou").write_text(json.dumps({"pid": os.getpid(), "started": "2026-12-20T20:59:00",
                                                         "replays": ["rf_1600_oulton_park8.rpy"]}))
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))
    assert view["running"]["id"] == "rf_1600_oulton_park8" and view["running"]["track"] == "Oulton Park"
    assert view["running"]["ready_at"] == "2026-12-20T21:34:00"     # 35 min depuis le démarrage du lot
    assert "rf_1600_oulton_park8" not in [q["id"] for q in view["queue"]]


def test_course_relancee_en_cours_avant_de_redevenir_en_cours(root):
    # Une course déjà faite, relancée seule : son ancien essai date d'avant le lot, c'est elle qui démarre.
    etat(root, **{"rf_1600_oulton_park7.rpy": {"statut": "fait", "essais": 1, "dernier_essai": "2026-12-19T01:00:00"}})
    (root / "lot" / "lot.verrou").write_text(json.dumps({"pid": os.getpid(), "started": "2026-12-20T20:59:00",
                                                         "replays": ["rf_1600_oulton_park7.rpy"]}))
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))
    assert view["running"]["id"] == "rf_1600_oulton_park7"


def test_ancienne_course_en_cours_d_un_lot_plante_ignoree(root):
    etat(root, **{"x.rpy": {"statut": "en_cours", "essais": 1, "dernier_essai": "2026-12-18T01:00:00"}})
    (root / "lot" / "lot.verrou").write_text(json.dumps({"pid": os.getpid(), "started": "2026-12-20T20:59:00",
                                                         "replays": ["rf_1600_oulton_park8.rpy"]}))
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))
    assert view["running"]["id"] == "rf_1600_oulton_park8"


def test_reglages_enregistres_et_programmes(root):
    applied = []
    out = analyses_actions.save_settings(root, {"nightly": True, "time": "1h00", "shutdown": True},
                                         apply_schedule=applied.append, runnable=True)
    assert out == {"nightly": True, "time": "01:00", "shutdown": True} and applied == [out]
    assert analyses_view.read_settings(root) == out
    with pytest.raises(analyses_actions.ActionError) as e:
        analyses_actions.save_settings(root, {"nightly": True, "time": "25:00", "shutdown": False}, runnable=True)
    assert e.value.status == 422
    with pytest.raises(analyses_actions.ActionError):
        analyses_actions.save_settings(root, {"nightly": "oui", "time": "01:00", "shutdown": False}, runnable=True)


def test_reglages_sans_windows_ne_touchent_pas_le_planificateur(root):
    out = analyses_actions.save_settings(root, {"nightly": True, "time": "02:00", "shutdown": False}, runnable=False)
    assert out["time"] == "02:00"      # noté, sera programmé depuis le PC Windows


def test_planification_options_et_commande():
    assert planification.options_du_lot({"shutdown": True}) == ["--eteindre"]
    assert planification.options_du_lot({"shutdown": False}) == []
    xml = planification.task_xml("01:00", planification.options_du_lot({"shutdown": True}))
    assert "T01:00:00" in xml and "-m iretro.lot --eteindre" in xml
    assert analyses_actions.command(replay="r.rpy", shutdown=True)[1:] == ["-m", "iretro.lot", "--replay", "r.rpy", "--eteindre"]


# ---------------------------------------------------------------- serveur
@pytest.fixture()
def live(root):
    etat(root)
    spawned, applied = [], []
    srv = server.make_server(root, 0, list_replays=lambda: REPLAYS, spawn=starter(root, spawned), apply_schedule=applied.append,
                             runnable=True, sim_open=closed)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", spawned, applied
    srv.shutdown()
    srv.server_close()


def call(url, data=None, headers=None):
    req = urllib.request.Request(url, data=None if data is None else json.dumps(data).encode(), headers=headers or {},
                                 method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


JSON = {"Content-Type": "application/json"}


def test_serveur_sert_la_vue_et_lance(live):
    base, spawned, applied = live
    status, view = call(f"{base}/api/analyses")
    assert status == 200 and valid(view)["can_run"] is True and len(view["queue"]) == 2
    status, out = call(f"{base}/api/analyses/run", {"shutdown": False}, JSON)
    assert status == 200 and out["count"] == 2 and len(spawned) == 1
    status, view = call(f"{base}/api/analyses/settings", {"nightly": True, "time": "00:00", "shutdown": True}, JSON)
    assert status == 200 and view["auto"]["nightly"] is True and len(applied) == 1


def test_serveur_refuse_les_actions_d_un_autre_site(live):
    base, spawned, _ = live
    assert call(f"{base}/api/analyses/run", {}, {**JSON, "Origin": "https://exemple.org"})[0] == 403
    assert call(f"{base}/api/analyses/run", {}, {"Content-Type": "text/plain"})[0] == 403   # pas de « requête simple » d'une page web
    assert call(f"{base}/api/analyses/run", {}, {**JSON, "Origin": "http://localhost:5173"})[0] == 200
    assert len(spawned) == 1
    assert call(f"{base}/api/analyses/inconnue", {}, JSON)[0] == 404


def test_etat_d_un_outil_plus_recent_repond_clairement(live, root):
    """Un état du lot illisible pour cet outil : un message clair, jamais une connexion coupée, et
    rien n'est supprimé par la remise à zéro."""
    base, _, _ = live
    f = root / "lot" / "etat.json"
    f.write_text(json.dumps({"format": "iretro.batch-state", "version": "2.0", "dernier_lot": None, "replays": {}}),
                 encoding="utf-8")
    status, out = call(f"{base}/api/analyses")
    assert status == 503 and "illisible" in out["error"]
    status, out = call(f"{base}/api/analyses/reset", {"answer": "hamilton"}, JSON)
    assert status == 500 and f.exists() and not (root / "lot" / "lot.verrou").exists()


def test_course_deja_filmee_ne_demande_que_quelques_minutes(root, monkeypatch):
    etat(root, **{"rf_1600_oulton_park8.rpy": {"statut": "en_cours", "essais": 1, "dernier_essai": "2026-12-20T20:58:00"}})
    (root / "lot" / "lot.verrou").write_text(str(os.getpid()))
    folder = root / "courses" / "rf_1600_oulton_park8"
    folder.mkdir()
    (folder / "moments.json").write_text("{}")
    monkeypatch.setattr(analyses_view, "is_filmed", lambda d: True)
    monkeypatch.setattr(analyses_view, "needs_compression", lambda d: False)
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))
    assert view["running"]["ready_at"] == "2026-12-20T21:01:00"      # 3 min, pas les 35 d'une analyse complète
    assert 0.5 < view["running"]["progress"] < 0.95
    # la course d'à côté, jamais filmée, garde la durée habituelle
    assert view["queue"][0]["ready_at"] == "2026-12-20T21:36:00"


def test_avancement_d_apres_les_etapes_reelles(root):
    # Archive finie, filmage commencé depuis 10 min : 3 % + 70 % × 10 / (35 × 0,70).
    etat(root, **{"rf_1600_oulton_park8.rpy": {"statut": "en_cours", "essais": 1, "dernier_essai": "2026-12-20T20:40:00",
                                                "progress": {"current": "capture", "current_since": "2026-12-20T20:50:00",
                                                             "finished": {"archive": "2026-12-20T20:50:00"}}}})
    (root / "lot" / "lot.verrou").write_text(str(os.getpid()))
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))
    assert view["version"] == "1.5"
    assert view["running"]["step"] == {"id": "capture", "index": 2, "count": 6}
    assert view["running"]["progress"] == round(0.03 + 0.70 * 10 / (35 * 0.70), 2)


def test_etape_trop_longue_ne_finit_pas_la_barre_et_etape_sautee_comptee(root):
    # Course déjà filmée : pas de capture dans finished ; la compression dure plus que prévu.
    etat(root, **{"rf_1600_oulton_park8.rpy": {"statut": "en_cours", "essais": 1, "dernier_essai": "2026-12-20T19:00:00",
                                                "progress": {"current": "extraction", "current_since": "2026-12-20T19:00:00",
                                                             "finished": {"archive": "x", "compression": "x"}}}})
    (root / "lot" / "lot.verrou").write_text(str(os.getpid()))
    running = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))["running"]
    assert running["step"]["index"] == 4
    assert running["progress"] == round(0.03 + 0.70 + 0.12 + 0.07 * 0.9, 2)


def test_sans_etapes_ecrites_estimation_par_la_duree(root):
    etat(root, **{"rf_1600_oulton_park8.rpy": {"statut": "en_cours", "essais": 1, "dernier_essai": "2026-12-20T20:50:00"}})
    (root / "lot" / "lot.verrou").write_text(str(os.getpid()))
    running = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))["running"]
    assert running["step"] is None and 0 < running["progress"] < 1


def test_pendant_que_le_plus_rapide_se_filme_la_course_est_deja_prete(root):
    # À la fin du lot, 7 min après le début du film : elle est dans l'historique, et ce qui se filme a sa propre barre.
    etat(root, **{"rf_1600_oulton_park8.rpy": {"statut": "fait", "essais": 1, "dernier_essai": "2026-12-20T20:20:00", "duree_min": 30.0,
                                                "progress": {"current": "plus_rapide", "current_since": "2026-12-20T20:53:00",
                                                             "finished": {"telemetrie": "2026-12-20T20:50:00"}}}})
    analyses_view.write_settings(root, {"nightly": True, "time": "00:00", "shutdown": False})
    verrou = root / "lot" / "lot.verrou"
    verrou.write_text(json.dumps({"pid": os.getpid(), "started": "2026-12-20T20:19:00", "replays": ["rf_1600_oulton_park8.rpy"]}))
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS[:1], free_bytes=10**12))
    running = view["running"]
    assert running["id"] == "rf_1600_oulton_park8" and running["step"]["id"] == "plus_rapide" and running["progress"] == 0.5
    assert running["ready_at"] is None and view["auto"]["ready_at"] is None, "rien n'attend plus d'être prêt"
    assert [r["status"] for r in view["history"][0]["races"]] == ["ready"]
    # une autre course attend : ce lot a passé toutes les siennes, ce sera pour l'analyse de minuit
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))
    assert [q["ready_at"] for q in view["queue"]] == ["2026-12-21T00:30:00"] and view["auto"]["ready_at"] == "2026-12-21T00:30:00"
    analyses_view.write_settings(root, {"nightly": False, "time": "00:00", "shutdown": False})
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))
    assert view["queue"][0]["ready_at"] == "2026-12-20T21:37:00", "lancée à la main, au plus tôt après ce film"
    verrou.unlink()                     # lot mort pendant le film : rien ne tourne, et la course reste prête
    view = valid(analyses_view.build(root, NOW, replays=REPLAYS[:1], free_bytes=10**12))
    assert view["running"] is None and view["queue"] == [] and view["history"][0]["races"][0]["status"] == "ready"


def test_arreter_pose_la_demande_et_la_vue_le_dit(root):
    with pytest.raises(analyses_actions.ActionError, match="Aucune analyse") as e:
        analyses_actions.stop(root)
    assert e.value.status == 409
    etat(root, **{"rf_1600_oulton_park8.rpy": {"statut": "en_cours", "essais": 1, "dernier_essai": "2026-12-20T20:50:00"}})
    (root / "lot" / "lot.verrou").write_text(str(os.getpid()))
    assert valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))["running"]["stopping"] is False
    assert analyses_actions.stop(root) == {"stopping": True}
    assert (root / "lot" / "arret.demande").exists()
    assert valid(analyses_view.build(root, NOW, replays=REPLAYS, free_bytes=10**12))["running"]["stopping"] is True


def test_serveur_arrete(live):
    base, _, _ = live
    assert call(f"{base}/api/analyses/stop", {}, JSON)[0] == 409


# ---------------------------------------------------------------- tout supprimer
def test_reponse_hamilton_sans_casse_ni_espaces():
    for answer in ("Hamilton", " hamilton ", "HAMILTON", "Ham ilton", "Lewis Hamilton"):
        assert analyses_actions.answer_ok(answer), answer
    for answer in ("Verstappen", "", None, 44, "hamiltonn"):
        assert not analyses_actions.answer_ok(answer), answer


def filled(root: Path) -> None:
    """iRacingRetro/ après quelques analyses."""
    for rel in ("courses/rf_1600_oulton_park7/clips/clip_01.mp4", "videos/rf_1600_oulton_park7.mp4", "semaines/s/semaine.json",
                "circuits/123/decoupage.json", "logs/lot.log", "diagnostics/d.txt", "replays/rf_1600_oulton_park7.rpy",
                "etat/son.json", "lot/journal.log", "autre/a-moi.txt"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("x", encoding="utf-8")
    write_json(root / "lot" / "analysis_settings.json", {"format": ANALYSIS_SETTINGS.name, "version": ANALYSIS_SETTINGS.version,
                                                          "nightly": True, "time": "01:00", "shutdown": False})
    etat(root, **{"rf_1600_oulton_park7.rpy": {"statut": "fait", "essais": 1, "dernier_essai": "2026-12-18T23:00:00"},
                  "rf_1600_oulton_park8.rpy": {"statut": "abandonne", "essais": 3, "dernier_essai": "2026-12-20T00:10:00"}})


def test_tout_supprimer_vide_les_donnees_et_garde_reglages_et_replays(root):
    filled(root)
    with pytest.raises(analyses_actions.ActionError, match="bonne réponse") as e:
        analyses_actions.reset(root, {"answer": "Verstappen"})
    assert e.value.status == 422 and (root / "courses").exists()

    assert analyses_actions.reset(root, {"answer": "hamilton"}) == {"reset": True}
    for name in ("courses", "videos", "semaines", "circuits", "logs", "diagnostics"):
        assert not (root / name).exists(), name
    assert not (root / "lot" / "journal.log").exists() and not (root / "lot" / "lot.verrou").exists()
    assert (root / "replays" / "rf_1600_oulton_park7.rpy").exists()
    assert (root / "etat" / "son.json").exists() and (root / "autre" / "a-moi.txt").exists()   # pas à l'outil, ou son fonctionnement
    assert ANALYSIS_SETTINGS.read(root / "lot")["nightly"] is True
    view = valid(analyses_view.build(root, NOW, replays=[("rf_1600_oulton_park7.rpy", stamp(18, 19)), *REPLAYS], free_bytes=10**12))
    assert view["history"] == []                # ni course, ni nuit sautée : ses journaux viennent d'être effacés
    assert analyses_view.scheduled_since(root) > datetime.now() - timedelta(minutes=5)
    assert [q["id"] for q in view["queue"]] == ["rf_1600_oulton_park7", "rf_1600_oulton_park8", "rf_1600_oulton_park9"]


def test_tout_supprimer_garde_ce_qui_ne_se_refait_pas(root):
    """L'appli ne sait ni retélécharger iracing_laps.json ni refilmer un circuit seule : ils restent à leur place, et eux seuls."""
    filled(root)
    verdict = root / "courses" / "rf_1600_oulton_park7" / "iracing_laps.json"
    verdict.write_text("{}", encoding="utf-8")
    write_json(root / "courses" / "rf_1600_oulton_park8" / "course.json", {})
    write_json(root / "courses" / "index.json", {"courses": []})
    photo = [root / "circuits" / "403" / name for name in ("photo.json", "photo/20261230-100000/whole.webp")]
    for path in (*photo, root / "circuits" / "403" / "edges.json", root / "circuits" / "180" / "edges.json"):
        write_json(path, {})
    assert analyses_actions.reset(root, {"answer": "hamilton"}) == {"reset": True}
    assert [p for p in (root / "courses").rglob("*") if p.is_file()] == [verdict]
    assert sorted(p for p in (root / "circuits").rglob("*") if p.is_file()) == sorted(photo) and not (root / "circuits" / "180").exists()
    assert not (root / "courses" / "rf_1600_oulton_park8").exists()
    assert analyses_view.course_capacity(root, 100) is None   # ce dossier ne compte pas comme une course


def test_tout_supprimer_refuse_pendant_une_analyse(root):
    filled(root)
    (root / "lot" / "lot.verrou").write_text(str(os.getpid()))
    with pytest.raises(analyses_actions.ActionError, match="en cours") as e:
        analyses_actions.reset(root, {"answer": "Hamilton"})
    assert e.value.status == 409 and (root / "courses").exists() and (root / "lot" / "lot.verrou").exists()


def test_serveur_tout_supprimer(live):
    base, _, _ = live
    assert call(f"{base}/api/analyses/reset", {"answer": "Verstappen"}, JSON)[0] == 422
    assert call(f"{base}/api/analyses/reset", {"answer": "Hamilton"}, {"Content-Type": "text/plain"})[0] == 403
    assert call(f"{base}/api/analyses/reset", {"answer": "Hamilton"}, JSON) == (200, {"reset": True})
