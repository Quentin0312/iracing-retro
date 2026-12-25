"""Page « Réglages » : la vue (iretro.settings_view), l'écriture dans config.toml (iretro.config) et ses
adresses (iretro.server), sur des dossiers temporaires."""
import io
import json
import sys
import threading
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from iretro import batch_state, server, settings_view
from iretro import config as cf
from iretro.settings_view import SettingError

SCHEMA = json.loads((Path(__file__).resolve().parent.parent / "docs" / "schemas" / "settings-view.schema.json").read_text(encoding="utf-8"))


@pytest.fixture()
def root(tmp_path, monkeypatch) -> Path:
    for var in cf.VARIABLES:
        monkeypatch.delenv(var, raising=False)
    folder = tmp_path / "iRacingRetro"
    (folder / "lot").mkdir(parents=True)
    settings = tmp_path / "reglages" / "config.toml"
    settings.parent.mkdir()
    # Le vrai modèle, comme au premier lancement.
    settings.write_text(cf.fill_template(cf.TEMPLATE_FILE.read_text(encoding="utf-8"), {"dossiers": {"sorties": str(folder)}}), encoding="utf-8")
    monkeypatch.setenv("IRETRO_CONFIG", str(settings))
    return folder


def valid(view: dict) -> dict:
    errors = list(Draft202012Validator(SCHEMA).iter_errors(view))
    assert not errors, "\n".join(f"{list(e.absolute_path)} : {e.message}" for e in errors)
    return view


def text() -> str:
    return cf.config().fichier.read_text(encoding="utf-8")


# ---------------------------------------------------------------- écriture dans config.toml
def test_ecrire_un_reglage_garde_tout_le_reste(root):
    before = text()
    cf.write_setting("capture", "images_par_s", 30)
    assert cf.config().capture.images_par_s == 30
    changed = [(a, b) for a, b in zip(before.splitlines(), text().splitlines(), strict=True) if a != b]
    assert changed == [("# images_par_s = 60", "images_par_s = 30")]
    cf.write_setting("capture", "images_par_s", 60)
    assert text().count("images_par_s = ") == 1
    cf.write_setting("capture", "images_par_s", None)
    assert cf.config().origines["capture.images_par_s"] == "défaut"


@pytest.mark.parametrize("value", [r"C:\Users\q\Documents\iRacing", "/home/l'été/iRacing"])
def test_chemins_ecrits_tels_quels(root, value):
    cf.write_setting("dossiers", "telemetrie", value)
    assert tomllib.loads(text())["dossiers"]["telemetrie"] == value


def test_section_absente_ou_en_fin_de_fichier():
    assert tomllib.loads(cf.set_in_text("", "lot", "max_essais", 2)) == {"lot": {"max_essais": 2}}
    two = "[lot] # nuit\nmax_essais = 3\n[appli]\nport = 1\n"
    assert tomllib.loads(cf.set_in_text(two, "appli", "avance_video_s", 4.0)) == {"lot": {"max_essais": 3}, "appli": {"port": 1, "avance_video_s": 4.0}}
    assert tomllib.loads(cf.set_in_text(two, "lot", "max_essais", 5))["lot"] == {"max_essais": 5}


def test_fichier_ecrit_autrement_a_la_main_jamais_abime(root):
    cf.config().fichier.write_text("lot = { max_essais = 3 }\n", encoding="utf-8")
    with pytest.raises(cf.ErreurConfig):
        cf.write_setting("lot", "max_essais", 5)
    assert text() == "lot = { max_essais = 3 }\n" and len(list(cf.config().fichier.parent.iterdir())) == 1


# ---------------------------------------------------------------- la vue et l'enregistrement
def test_vue_par_defaut(root):
    view = valid(settings_view.build(root))
    assert view["values"] == {"frame_rate": 60, "max_tries": 3, "max_race_hours": 4.0,
                              "max_wait_hours": 2.0, "min_free_gb": 30.0, "video_lead_s": 5.0}
    assert view["data"] == {"path": str(root), "locked": False}
    assert view["move"] is None and not view["analysis_running"]
    assert not any(p["custom"] or p["locked"] for p in view["paths"])


def test_enregistrer_puis_revenir_au_dossier_trouve_tout_seul(root, tmp_path):
    settings_view.save(root, {"id": "frame_rate", "value": 30})
    settings_view.save(root, {"id": "max_race_hours", "value": 6})
    settings_view.save(root, {"id": "replays", "value": str(tmp_path)})
    cfg = cf.config()
    assert (cfg.capture.images_par_s, cfg.lot.duree_max_course_h, cfg.dossiers.replays) == (30, 6.0, tmp_path)
    view = valid(settings_view.build(root))
    replays = next(p for p in view["paths"] if p["id"] == "replays")
    assert replays == {"id": "replays", "kind": "folder", "path": str(tmp_path), "exists": True, "custom": True, "locked": False}
    settings_view.save(root, {"id": "replays", "value": None})
    assert cf.config().dossiers.replays == cf.config().dossiers.iracing / "replay"


def test_ancien_choix_du_son_sans_effet(root):
    """« enceintes », enregistré avant le retrait du réglage : ignoré, et les autres réglages s'écrivent toujours."""
    fichier = cf.config().fichier
    fichier.write_text(cf.set_in_text(text(), "capture", "son", "enceintes"), encoding="utf-8")
    cf._cache.clear()
    assert "son = 'enceintes'" in text() and not hasattr(cf.config().capture, "son")
    settings_view.save(root, {"id": "frame_rate", "value": 30})
    assert "sound" not in valid(settings_view.build(root))["values"] and cf.config().capture.images_par_s == 30
    with pytest.raises(SettingError, match="inconnu"):
        settings_view.save(root, {"id": "sound", "value": "speakers"})


def test_ffmpeg_avec_ffprobe_a_cote(root, tmp_path):
    exe = tmp_path / "ffmpeg.exe"
    exe.write_bytes(b"")
    with pytest.raises(SettingError, match="ffprobe"):
        settings_view.save(root, {"id": "ffmpeg", "value": str(exe)})
    (tmp_path / "ffprobe.exe").write_bytes(b"")
    settings_view.save(root, {"id": "ffmpeg", "value": str(exe)})
    assert cf.config().outils.ffmpeg == str(exe)
    with pytest.raises(SettingError, match="bon programme"):
        settings_view.save(root, {"id": "app", "value": str(exe)})


@pytest.mark.parametrize("body", [
    {"id": "frame_rate", "value": 50}, {"id": "frame_rate", "value": True}, {"id": "sound", "value": "casque"}, {"id": "sound", "value": []},
    {"id": "max_tries", "value": 0}, {"id": "max_tries", "value": 2.5}, {"id": "min_free_gb", "value": "30"}, {"id": "video_lead_s", "value": None},
    {"id": "replays", "value": "/n/existe/pas"}, {"id": "replays", "value": "relatif"}, {"id": "replays", "value": ""},
    {"id": "sorties", "value": "/tmp"}, {"id": "camera_course", "value": "TV1"}, {}])
def test_valeur_refusee_rien_n_est_ecrit(root, body):
    before = text()
    with pytest.raises(SettingError):
        settings_view.save(root, body)
    assert text() == before


def test_pendant_une_analyse_seul_le_delai_de_la_video_change(root):
    with batch_state.Lock(root / "lot"):
        assert settings_view.build(root)["analysis_running"]
        with pytest.raises(SettingError, match="analyse est en cours"):
            settings_view.save(root, {"id": "frame_rate", "value": 30})
        settings_view.save(root, {"id": "video_lead_s", "value": 8})
    assert cf.config().appli.avance_video_s == 8.0 and cf.config().capture.images_par_s == 60


def test_reglage_impose_par_une_variable(root, tmp_path, monkeypatch):
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(tmp_path))
    assert next(p for p in settings_view.build(root)["paths"] if p["id"] == "replays")["locked"]
    with pytest.raises(SettingError, match="variable"):
        settings_view.save(root, {"id": "replays", "value": str(tmp_path)})
    assert settings_view.build(tmp_path)["data"]["locked"]     # serveur lancé sur un autre dossier que celui des réglages


# ---------------------------------------------------------------- les adresses
@pytest.fixture()
def api(root):
    srv = server.make_server(root, 0, list_replays=lambda: [], runnable=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def call(path: str, body: dict | None = None):
        request = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{path}",
                                         data=None if body is None else json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    call.server = srv
    yield call
    srv.shutdown()
    srv.server_close()


def test_adresses(api, root, tmp_path):
    assert valid(api("/api/settings")[1])["values"]["frame_rate"] == 60
    status, view = api("/api/settings", {"id": "frame_rate", "value": 30})
    assert status == 200 and valid(view)["values"]["frame_rate"] == 30
    assert api("/api/settings", {"id": "frame_rate", "value": 25}) == (422, {"error": "Valeur inconnue."})
    status, check = api("/api/settings/move/check", {"folder": str(tmp_path / "reglages")})
    assert status == 200 and check == {"target": str(tmp_path / "reglages" / "iRacingRetro"), "size_gb": 0.0, "same_disk": True}
    assert api("/api/settings/move/check", {"folder": str(tmp_path)})[0] == 422
    assert root.is_dir()


def test_deplacer_le_serveur_et_son_journal_suivent(api, root, tmp_path, monkeypatch):
    (root / "courses").mkdir()
    (root / "courses" / "index.json").write_text(json.dumps({"format": "iretro.index", "version": "1.2", "courses": [{"id": "a"}]}))
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    api.server.journal = server.open_journal(root)
    other = tmp_path / "autre"
    other.mkdir()
    assert api("/api/settings/move", {"folder": str(other)})[0] == 200
    api.server.RequestHandlerClass.mover.wait(20)
    status, view = api("/api/settings")
    assert status == 200 and valid(view)["data"]["path"] == str(other / "iRacingRetro") and view["move"] is None
    assert [c["id"] for c in api("/api/races")[1]["courses"]] == ["a"]
    assert not root.exists()
    assert Path(api.server.journal.name) == other / "iRacingRetro" / "logs" / "serveur.log"
    api.server.journal.close()


def test_pendant_un_deplacement_rien_d_autre_ne_se_lance(api, tmp_path, monkeypatch):
    mover = api.server.RequestHandlerClass.mover
    started, finish = threading.Event(), threading.Event()

    def slow(plan, lock):
        mover._set("copy")
        started.set()
        finish.wait(20)
    monkeypatch.setattr(mover, "_rename", slow)
    other = tmp_path / "autre"
    other.mkdir()
    status, view = api("/api/settings/move", {"folder": str(other)})
    assert status == 200 and started.wait(5)
    assert valid(api("/api/settings")[1])["move"]["target"] == str(other / "iRacingRetro")
    analyses = api("/api/analyses")[1]
    assert analyses["moving"] and analyses["running"] is None and not analyses["can_run"]
    for path, body in (("/api/settings", {"id": "frame_rate", "value": 30}), ("/api/settings/move", {"folder": str(other)}),
                       ("/api/analyses/reset", {"answer": "hamilton"}), ("/api/analyses/run", {})):
        assert api(path, body)[0] == 409
    assert api("/api/settings/move/cancel", {})[1]["move"]["can_cancel"] is False
    finish.set()
    mover.wait(20)
    assert api("/api/settings")[1]["move"] is None


def test_config_mal_ecrit_a_la_main_se_dit_en_clair(api):
    cf.config().fichier.write_text("[capture\n", encoding="utf-8")
    cf._cache.clear()
    status, body = api("/api/settings")
    assert status == 503 and "Réglages illisibles" in body["error"]
    assert api("/api/settings", {"id": "frame_rate", "value": 30})[0] == 422
