"""Configuration commune des tests.

Deux marqueurs isolent ce qui ne peut pas tourner partout :

- ``@pytest.mark.windows`` : a besoin de Windows (UI Automation, processus, écrans...). Sauté ailleurs.
- ``@pytest.mark.iracing`` : a besoin d'iRacing lancé. Sauté sauf si ``IRETRO_IRACING=1``.

Tout le reste (analyse, détection, montage, données) doit passer sous Windows et Linux :
l'intégration continue (.github/workflows/tests.yml) le vérifie à chaque PR.

En intégration continue (``IRETRO_CI=1``), ffmpeg est obligatoire : un test de rendu ne doit
pas être sauté en silence parce que l'outil manque sur la machine.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Réglages de l'utilisateur (iretro/config.py) dans un dossier jetable : config() n'y crée ni n'y
# lit le vrai fichier de la machine (%APPDATA%\iRacingRetro, ~/.config/iRacingRetro).
_REGLAGES = tempfile.mkdtemp(prefix="iretro-reglages-")
os.environ["IRETRO_CONFIG_DIR"] = _REGLAGES
# Et ses données : à côté du dossier du code, celles de Quentin seraient à portée d'un test qui oublie de choisir les siennes.
os.environ["IRETRO_DIR"] = str(Path(_REGLAGES) / "iRacingRetro")

# Tests lancés à plusieurs (`-n auto`) : un dossier temporaire par processus, sinon ils se disputent les
# verrous que l'outil y pose (iretro/file_lock.py, batch_state.py).
if "PYTEST_XDIST_WORKER" in os.environ:
    for _nom in ("TMPDIR", "TEMP", "TMP"):
        os.environ[_nom] = _REGLAGES
    tempfile.tempdir = None


def pytest_sessionstart(session):
    if os.environ.get("IRETRO_CI") == "1":
        manquants = [o for o in ("ffmpeg", "ffprobe") if not shutil.which(o)]
        if manquants:
            raise pytest.UsageError(f"IRETRO_CI=1 mais introuvable dans le PATH : {', '.join(manquants)}")


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_REGLAGES, ignore_errors=True)


def pytest_collection_modifyitems(config, items):
    sauter_windows = pytest.mark.skip(reason="Windows uniquement")
    sauter_iracing = pytest.mark.skip(reason="iRacing nécessaire (IRETRO_IRACING=1 pour lancer)")
    for item in items:
        if "windows" in item.keywords and sys.platform != "win32":
            item.add_marker(sauter_windows)
        if "iracing" in item.keywords and os.environ.get("IRETRO_IRACING") != "1":
            item.add_marker(sauter_iracing)
