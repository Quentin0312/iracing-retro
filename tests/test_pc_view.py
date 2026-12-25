"""« Ce PC » (iretro.pc_view) : ce qu'il faut pour analyser, et l'activation de la télémétrie d'iRacing."""
import json
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from iretro import batch_state, pc_view
from iretro import config as cf
from iretro.settings_view import SettingError

SCHEMA = json.loads((Path(__file__).resolve().parent.parent / "docs" / "schemas" / "pc-view.schema.json").read_text(encoding="utf-8"))
INI = b"[Video]\r\nvidCaptureEnable=1\r\n\r\n[Misc]\r\nirsdkEnableMem=1     \t; memoire\r\nirsdkEnableDisk=0    \t; \xe9criture\r\nautre=2\r\n"


def closed() -> bool:
    return False


@pytest.fixture()
def ini(tmp_path, monkeypatch) -> Path:
    for var in cf.VARIABLES:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("IRETRO_IRACING_DIR", str(tmp_path))
    (tmp_path / "app.ini").write_bytes(INI)
    return tmp_path / "app.ini"


def test_vue_une_verification_en_panne_ne_dit_pas_manquant():
    def ko(cfg):
        raise OSError("pilote")
    view = pc_view.build({"iracing": lambda c: True, "sound": lambda c: False, "screen": ko}, supported=True)
    assert [i["ok"] for i in view["items"]] == [True, False, None]
    assert Draft202012Validator(SCHEMA).is_valid(view)
    assert pc_view.build(supported=False)["items"] == []


def test_les_verifications_et_le_schema_disent_les_memes():
    assert list(pc_view.CHECKS) == SCHEMA["properties"]["items"]["items"]["properties"]["id"]["enum"]


def test_activer_la_telemetrie_ne_change_qu_un_chiffre(ini, tmp_path):
    assert not pc_view.has_telemetry(cf.config())
    pc_view.enable_telemetry(tmp_path, closed)
    assert ini.read_bytes() == INI.replace(b"irsdkEnableDisk=0", b"irsdkEnableDisk=1")
    assert pc_view.has_telemetry(cf.config())


def test_activer_refuse_pendant_iracing_ou_une_analyse(ini, tmp_path):
    with pytest.raises(SettingError, match="iRacing est ouvert"):
        pc_view.enable_telemetry(tmp_path, lambda: True)
    with batch_state.Lock(tmp_path / "lot"), pytest.raises(SettingError, match="analyse"):
        pc_view.enable_telemetry(tmp_path, closed)
    assert ini.read_bytes() == INI


def test_reglage_ou_fichier_absent(ini, tmp_path):
    ini.write_bytes(b"[Misc]\r\n")
    assert not pc_view.has_telemetry(cf.config())
    with pytest.raises(SettingError, match="pas encore"):
        pc_view.enable_telemetry(tmp_path, closed)
    ini.unlink()
    assert not pc_view.has_telemetry(cf.config())
    with pytest.raises(SettingError, match="ne s'ouvre pas"):
        pc_view.enable_telemetry(tmp_path, closed)


def test_son_dans_les_enceintes_ne_demande_rien():
    from dataclasses import replace
    cfg = cf.config()
    assert pc_view.has_sound(replace(cfg, capture=replace(cfg.capture, son="enceintes")))


def test_cable_audio_installe_mais_par_defaut(monkeypatch):
    from iretro import son_capture
    outputs = [son_capture.Sortie("a", "Enceintes"), son_capture.Sortie("b", "CABLE Input (VB-Audio Virtual Cable)")]
    cfg = cf.config()
    for listed, sound, free in [((outputs, "a"), True, True), ((outputs, "b"), True, False), ((outputs[:1], "a"), False, True)]:
        monkeypatch.setattr(son_capture, "lister_sorties", lambda listed=listed: listed)
        assert (pc_view.has_sound(cfg), pc_view.has_sound_free(cfg)) == (sound, free)


@pytest.mark.skipif(sys.platform != "win32", reason="interroge Windows")
@pytest.mark.windows
def test_chaque_verification_repond_sous_windows():
    for item in pc_view.build()["items"]:
        assert item["ok"] is not None or item["id"].startswith("sound"), item      # sans service audio (CI), le son reste inconnu
