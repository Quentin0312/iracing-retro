"""Construction de l'appli installée (installer/, docs/installation.md) : ce qui se teste sans Windows.
La construction complète et son essai tournent dans la CI sous Windows (job « Appli installable »)."""
import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest

from iretro import config as cf
from iretro import version

INSTALLER = Path(__file__).resolve().parent.parent / "installer"


def _module(name: str):
    spec = importlib.util.spec_from_file_location(f"installer_{name}", INSTALLER / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # les dataclasses retrouvent leur module
    spec.loader.exec_module(mod)
    return mod


build_runtime = _module("build_runtime")


def test_pth_isole_le_python_embarque():
    assert build_runtime.python_tag("3.14.11") == "314"
    lignes = build_runtime.pth_text("3.14.11").splitlines()
    assert lignes == ["python314.zip", ".", r"Lib\site-packages", r"..\code", "import site"]


def test_empreintes_notees_pour_chaque_telechargement():
    for item in (build_runtime.PYTHON, build_runtime.FFMPEG):
        assert item.url.startswith("https://")
        assert item.sha256 == "" or len(item.sha256) == 64
    assert build_runtime.PYTHON_VERSION in build_runtime.PYTHON.url


def test_fichiers_gardes_de_ffmpeg():
    m = build_runtime.ffmpeg_member
    assert m("ffmpeg-9.0.2-full_build-shared/bin/ffmpeg.exe") == "ffmpeg.exe"
    assert m("ffmpeg-9.0.2-full_build-shared/bin/avcodec-62.dll") == "avcodec-62.dll"
    assert m("ffmpeg-9.0.2-full_build-shared/LICENSE") == "LICENSE"
    assert m("ffmpeg-9.0.2-full_build-shared/bin/ffplay.exe") is None
    assert m("ffmpeg-9.0.2-full_build-shared/doc/ffmpeg.html") is None
    assert m("ffmpeg-9.0.2-full_build-shared/bin/") is None


def test_code_copie_avec_ce_qu_il_lit(tmp_path):
    build_runtime.build_code(tmp_path, "0.1.42", "0123456789abcdef")
    code = tmp_path / "code"
    assert (code / "iretro" / "server.py").is_file()
    assert (code / "config.exemple.toml").is_file()
    assert list((code / "docs" / "schemas").glob("*.schema.json"))
    assert not list(code.rglob("__pycache__"))
    assert json.loads((code / "build.json").read_text(encoding="utf-8")) == {"version": "0.1.42", "commit": "0123456789abcdef"}


def test_construction_refusee_hors_windows_ou_mauvais_python(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(build_runtime.BuildError):
        build_runtime.check_builder()


def test_sitecustomize_applique_les_variables_ignorees_par_le_python_isole():
    site = _module("sitecustomize")
    flux = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    site.apply({"PYTHONIOENCODING": "utf-8:replace", "PYTHONUNBUFFERED": "1"}, [flux])
    assert flux.encoding == "utf-8" and flux.errors == "replace" and flux.line_buffering
    autre = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    site.apply({}, [autre])
    assert autre.encoding == "cp1252" and not autre.line_buffering


def test_version_de_l_appli_installee(tmp_path, monkeypatch):
    fichier = tmp_path / "build.json"
    monkeypatch.setattr(version, "BUILD_FILE", fichier)
    version.build_info.cache_clear()
    try:
        assert version.app_version() is None          # depuis le dépôt
        fichier.write_text(json.dumps({"version": "0.1.42", "commit": "0123456789abcdef"}), encoding="utf-8")
        version.build_info.cache_clear()
        assert version.app_version() == "0.1.42"
        assert version.code_version() == "0123456"
    finally:
        version.build_info.cache_clear()


def test_ffmpeg_livre_avec_l_appli_installee(tmp_path, monkeypatch):
    ffmpeg = tmp_path / "ffmpeg.exe"
    monkeypatch.setattr(cf, "BUNDLED_FFMPEG", ffmpeg)
    monkeypatch.setattr(cf, "INSTALLED", True)
    assert cf.bundled_ffmpeg() is None                # pas encore là
    ffmpeg.write_bytes(b"")
    assert cf.bundled_ffmpeg() == str(ffmpeg)
    assert cf.resoudre({}, tmp_path).outils.ffmpeg == str(ffmpeg)
    monkeypatch.setattr(cf, "INSTALLED", False)       # depuis le dépôt : jamais
    assert cf.bundled_ffmpeg() is None


def test_le_depot_n_est_pas_une_appli_installee():
    assert not version.BUILD_FILE.exists()
    assert cf.INSTALLED is False


def test_la_desinstallation_retire_la_tache_de_nuit():
    """app/installer.nsh nomme la même tâche que planification.py, et se lit en UTF-8 dans NSIS."""
    from iretro.planification import NOM_TACHE
    script = (Path(__file__).resolve().parent.parent / "app" / "installer.nsh").read_bytes()
    assert script.startswith(b"\xef\xbb\xbf") and f'/TN "{NOM_TACHE}"' in script.decode("utf-8-sig")
