"""Icône près de l'horloge : la vue (iretro.background_view), son adresse, et « iRacing est-il ouvert ? »."""
import json
import os
import sys
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from iretro import analyses_view, background_view, batch_state, server
from iretro.iracing import running

SCHEMA = json.loads((Path(__file__).resolve().parent.parent / "docs" / "schemas" / "background-view.schema.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 21, 1, 0)
WAITING = [("rf_1600_oulton_park9.rpy", datetime(2026, 12, 20, 20, 5).timestamp())]


def build(root: Path, **options) -> dict:
    view = background_view.build(root, **{"replays": lambda: WAITING, "sim_open": lambda: False, "can_run": True, "now": NOW, **options})
    errors = list(Draft202012Validator(SCHEMA).iter_errors(view))
    assert not errors, errors
    return view


@pytest.fixture()
def root(tmp_path) -> Path:
    (tmp_path / "lot" / "journal").mkdir(parents=True)
    (tmp_path / "lot" / "journal" / "2026-12-21_0000.log").write_text("", encoding="utf-8")
    def entry(start: str, status: str, **more) -> dict:
        return {"statut": status, "essais": 1, "dernier_essai": start, "etapes": {}, **more}
    batch_state.save_state(tmp_path / "lot", {"dernier_lot": "2026-12-20T18:00:00", "replays": {
        "spa.rpy": entry("2026-12-19T00:01:00", "fait"),                 # une analyse d'avant
        "monza.rpy": entry("2026-12-21T00:00:20", "fait"),
        "imola.rpy": entry("2026-12-21T00:30:00", "echec", etapes={"retro": "echec"})}})
    return tmp_path


def lock(root: Path, replays: list[str]) -> None:
    (root / "lot" / "lot.verrou").write_text(json.dumps({"pid": os.getpid(), "started": "2026-12-21T00:55:00", "replays": replays}))


def test_derniere_analyse_et_ce_qui_attend(root):
    view = build(root)
    assert view["running"] is None and view["waiting"] == 1 and view["can_run"]
    assert view["last_run"]["started"] == "2026-12-21T00:00:00"
    assert {(r["id"], r["ready"], r["reason"]) for r in view["last_run"]["races"]} == {("monza", True, None), ("imola", False, "filming")}


def test_pendant_une_analyse(root):
    lock(root, ["rf_1600_oulton_park9.rpy"])
    state = batch_state.load_state(root / "lot")
    state["replays"]["rf_1600_oulton_park9.rpy"] = {"statut": "en_cours", "essais": 1, "dernier_essai": "2026-12-21T00:55:02", "etapes": {}}
    batch_state.save_state(root / "lot", state)
    view = build(root, sim_open=lambda: True)          # c'est elle qui a ouvert iRacing
    assert view["running"]["id"] == "rf_1600_oulton_park9" and view["last_run"] is None


def test_pendant_que_le_plus_rapide_se_filme(root):
    lock(root, ["monza.rpy"])
    state = batch_state.load_state(root / "lot")
    state["replays"]["monza.rpy"] |= {"dernier_essai": "2026-12-21T00:55:02", "progress": {"current": "plus_rapide", "current_since": "2026-12-21T00:58:00", "finished": {}}}
    batch_state.save_state(root / "lot", state)
    view = build(root, sim_open=lambda: True)          # iRacing ouvert : c'est encore l'analyse, pas une course
    assert view["running"]["step"]["id"] == "plus_rapide" and view["running"]["ready_at"] is None
    assert {(r["id"], r["ready"]) for r in view["last_run"]["races"]} == {("monza", True), ("imola", False)}      # déjà prêtes : la notification part


def test_pendant_une_course_rien_n_est_lu(root, monkeypatch):
    monkeypatch.setattr(analyses_view, "build", lambda *a, **k: pytest.fail("rien ne doit être lu"))
    view = build(root, sim_open=lambda: True, replays=lambda: pytest.fail("rien ne doit être lu"))
    assert view["sim_open"] and view["running"] is None and view["waiting"] == 0


def test_analyse_qui_attend_la_fin_d_une_course(root, monkeypatch):
    """Le lot tient son verrou en attendant qu'iRacing se ferme : c'est une course, pas une capture."""
    (root / "lot" / "lot.verrou").write_text(json.dumps({"pid": os.getpid(), "started": "2026-12-21T00:55:00", "replays": ["monza.rpy"]}))
    monkeypatch.setattr(analyses_view, "build", lambda *a, **k: pytest.fail("rien ne doit être lu"))
    assert build(root, sim_open=lambda: True)["running"] is None


@pytest.mark.parametrize(("batch_date", "blocked"), [("2026-12-21T00:58:03", True), ("2026-12-21T00:00:00", False)])
def test_analyse_finie_sans_rien_traiter(root, batch_date, blocked):
    """Écran virtuel absent ou disque plein : la date du lot avance quand même ; pas après un arrêt demandé."""
    (root / "lot" / "journal" / "2026-12-21_0058.log").write_text("", encoding="utf-8")
    state = batch_state.load_state(root / "lot")
    batch_state.save_state(root / "lot", state | {
        "dernier_lot": batch_date, "replays": state["replays"] | {WAITING[0][0]: {"essais": 0, "etapes": {}}}})
    last = build(root)["last_run"]
    assert last["races"] == [] and last["blocked"] is blocked


def test_aucune_mesure_du_disque(root, monkeypatch):
    monkeypatch.setattr(analyses_view, "course_capacity", lambda *a: pytest.fail("trop lent pour une question répétée"))
    build(root)


def test_adresse(root):
    srv = server.make_server(root, 0, list_replays=lambda: WAITING, runnable=True, sim_open=lambda: False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/background", timeout=5) as r:
            assert json.loads(r.read())["format"] == background_view.FORMAT
    finally:
        srv.shutdown()
        srv.server_close()


def test_simulateur_reconnu(monkeypatch):
    monkeypatch.setattr(running, "process_names", lambda: {"iracingsim64dx11.exe", "explorer.exe"})
    assert running.sim_running()
    monkeypatch.setattr(running, "process_names", lambda: {"iracingui.exe"})
    assert not running.sim_running()


@pytest.mark.windows
def test_processus_de_windows():
    names = running.process_names()
    assert Path(sys.executable).name.lower() in names and len(names) > 5
    start = time.perf_counter()
    for _ in range(10):
        running.sim_running()
    assert time.perf_counter() - start < 2      # demandé toutes les quelques secondes
