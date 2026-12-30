"""Le jeu à l'écran et non dans le casque VR, essayé sous Windows avec de vrais programmes : une fausse application
iRacing et un faux jeu, copies de Python sous les noms d'iRacing. La lecture de la fenêtre, les clics, la ligne de commande,
la fermeture du jeu et le gardien d'un programme tué sont les vrais. L'application est aussi imitée par une page web, ce
qu'elle est, ouverte dans le navigateur de la machine de CI (ailleurs, sa fenêtre prendrait le clavier).

Rien n'est lancé si le vrai iRacing est ouvert : ces essais cliquent dans son application et ferment le jeu."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from iretro.filet import lire_runonce
from iretro.iracing import app_ui, display_mode as dm, mode_selector as ms, running

pytestmark = pytest.mark.windows
FAKE_APP = Path(__file__).with_name("fake_iracing_app.py")
FAKE_PAGE = Path(__file__).with_name("fake_iracing_page.html")
BROWSERS = (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe")
SLEEP = "import time; time.sleep(120)"


@pytest.fixture
def python_as(tmp_path):
    """Lance Python sous un autre nom de programme ; tout est refermé à la fin."""
    if running.process_names() & {dm.SIM_EXE.lower(), dm.UI_EXE.lower()} or lire_runonce(dm.RUNONCE_NAME):
        pytest.skip("iRacing est ouvert, ou son choix d'écran reste à remettre : on n'y touche pas")
    base, started = Path(sys.base_prefix), []
    env = {**os.environ, "PYTHONHOME": str(base), "PATH": f"{base};{os.environ['PATH']}", "PYTHONUTF8": "1"}

    def start(exe, *args, **k):
        copy = tmp_path / exe
        if not copy.exists():
            shutil.copy(base / "python.exe", copy)
        p = subprocess.Popen([str(copy), *map(str, args)], env=env, **k)
        started.append(p)
        return p
    yield start
    for p in started:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        p.wait(10)


def choice(app):
    """Le choix que redit une ligne de la fausse application, son menu fermé."""
    return next((name[6:].lower() for name, _type in app.read() or [] if name.startswith("choix ")), None)


@pytest.fixture
def app(python_as):
    p = python_as(dm.UI_EXE, FAKE_APP, stdout=subprocess.PIPE, encoding="utf-8")
    assert p.stdout.readline().strip() == "prête"
    app = app_ui.App()
    end = time.monotonic() + 15
    while choice(app) != "openxr" and time.monotonic() < end:
        time.sleep(0.2)
    assert choice(app) == "openxr", app.describe()
    return app


def test_essai_du_pc_aller_retour_puis_programme_tue(app, tmp_path):
    """La commande à lancer sur le PC de Quentin, telle quelle : l'écran puis OpenXR, et OpenXR remis par le gardien
    quand le programme est tué juste après être passé sur l'écran."""
    r = subprocess.run([sys.executable, "-m", "iretro.iracing.display_mode", "--essai"], capture_output=True, encoding="utf-8",
                       timeout=200, cwd=FAKE_APP.parent.parent,
                       env={**os.environ, "IRETRO_DIR": str(tmp_path / "sorties"), "PYTHONUTF8": "1"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Lecture de l'application : " in r.stdout
    assert "Aller-retour : openxr, monitor, openxr." in r.stdout and "openxr, monitor, openxr (remis" in r.stdout
    assert choice(app) == "openxr"
    assert not (tmp_path / "sorties" / "etat" / "mode-affichage.json").exists() and lire_runonce(dm.RUNONCE_NAME) is None


def test_lire_ecrire_et_cliquer_dans_une_vraie_fenetre(app):
    nodes = app.read()
    types = {name: ctype for name, ctype in nodes}
    assert types["Display"] == "Button" and types["course 3"] == "Text" and len(nodes) > app_ui.MIN_NODES
    edit = next(i for i, (_n, t) in enumerate(nodes) if t == "Edit")
    assert app.look(edit) == "Edit" and app.enabled(edit) and app.set_value(edit, "oulton") and not app.invoke(edit)
    assert app.invoke(next(i for i, (n, _t) in enumerate(app.read()) if n == "Display"))
    end = time.monotonic() + 5
    while set(ms.shown(app.read())) != {"openxr", "monitor", "openvr"} and time.monotonic() < end:
        time.sleep(0.1)
    details = {d["name"]: d for d in app.describe()}
    assert details["OpenXR"]["picked"] and not details["Monitor"]["picked"] and "Invoke" in details["Display"]["patterns"]
    assert details["Monitor"]["rect"][2] > details["Monitor"]["rect"][0]


@pytest.fixture
def web_app(tmp_path, monkeypatch):
    """La fausse page dans une vraie fenêtre de navigateur, comme l'application iRacing."""
    folders = [Path(os.environ[name]) for name in ("ProgramFiles(x86)", "ProgramFiles") if name in os.environ]
    browser = next((folder / tail for tail in BROWSERS for folder in folders if (folder / tail).exists()), None)
    if not os.environ.get("IRETRO_CI") or browser is None:
        pytest.skip("ouvre une fenêtre de navigateur : seulement en CI")
    monkeypatch.setattr(app_ui, "UI_EXE", browser.name)
    p = subprocess.Popen([str(browser), f"--app={FAKE_PAGE.as_uri()}", f"--user-data-dir={tmp_path / 'profil'}", "--no-first-run",
                          "--no-default-browser-check", "--force-renderer-accessibility", "--window-size=1000,900"])
    app = app_ui.App()
    try:
        ready = ms.wait(lambda: choice(app) == "openxr", 60)
        assert ready, [app_ui.exe_of(w.CurrentProcessId) + " : " + (w.CurrentName or "") for w in top_windows(app)]
        yield app
    finally:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        p.wait(10)


def top_windows(app):
    found = app._uia.GetRootElement().FindAll(app_ui.SCOPE_CHILDREN, app._uia.CreateTrueCondition())
    return [found.GetElement(i) for i in range(found.Length)]


def test_vraie_page_lue_d_un_coup_et_reglee(web_app):
    """Près de 600 éléments : demandés un par un, le choix changeait trop lentement pour être vérifié (30/12)."""
    begun = time.perf_counter()
    nodes = web_app.read()
    seconds = time.perf_counter() - begun
    assert len(nodes) > 500 and ("Display", "Button") in nodes and seconds < 2, (len(nodes), seconds)
    selector = ms.Selector(web_app)
    for mode in ("openxr", "monitor", "openvr", "openxr"):
        assert selector.choose(mode) is True and choice(web_app) == mode and selector.read() == mode
    link = next(i for i, (n, t) in enumerate(web_app.read()) if (n, t) == ("course 7", "Hyperlink"))
    assert web_app.value(link) == "https://exemple.invalid/course/7"


def test_mesure(web_app):
    """Combien coûte une lecture, d'un coup ou élément par élément ; mesure à retirer."""
    import warnings
    def cost(what):
        begun = time.perf_counter()
        out = what()
        return time.perf_counter() - begun, out

    def one_by_one():
        found = web_app._window().FindAll(app_ui.SCOPE_DESCENDANTS, web_app._uia.CreateTrueCondition())
        els = [found.GetElement(i) for i in range(found.Length)]
        return [(e.CurrentName, e.CurrentControlType, e.CurrentControlType) for e in els]
    said = [f"fenêtre {cost(web_app._window)[0]:.3f} s"]
    for _ in range(3):
        t, nodes = cost(web_app.read)
        said.append(f"d'un coup {t:.3f} s pour {len(nodes)}")
    t, nodes = cost(one_by_one)
    said.append(f"un par un {t:.3f} s pour {len(nodes)}")
    t, nodes = cost(lambda: web_app._window().FindAll(app_ui.SCOPE_DESCENDANTS, web_app._uia.CreateTrueCondition()).Length)
    said.append(f"FindAll seul {t:.3f} s pour {nodes}")
    t, nodes = cost(web_app.describe)
    said.append(f"describe {t:.3f} s pour {len(nodes)}")
    said.append(f"read du choix {cost(ms.Selector(web_app).read)[0]:.3f} s, choose {cost(lambda: ms.Selector(web_app).choose('monitor'))[0]:.3f} s")
    entry = next(d for d in web_app.describe() if d["name"] == "Display")
    warnings.warn(" ; ".join([*said, str(entry), str(sorted({t for _n, t in web_app.read()}))]), stacklevel=1)


def test_vrai_jeu_ouvert_dans_le_casque_referme_avec_son_lanceur(python_as, tmp_path):
    """Le lanceur d'anti-triche démarre le jeu avec les mêmes arguments, comme sur le PC."""
    already = dm.game_pids()
    python_as(dm.SIM_EXE, "-c", "pass").wait(20)                      # copie du jeu prête pour le lanceur
    game = str(tmp_path / dm.SIM_EXE)
    script = f"import subprocess, sys; subprocess.run([{game!r}, '-c', {SLEEP!r}, *sys.argv[1:]])"
    launcher = python_as(dm.LAUNCHER_EXE, "-c", script, "-ui_port=1", "-display_mode=openxr")
    with pytest.raises(dm.NotOnMonitor, match="openxr"):
        dm.check_launch(dm.MONITOR, already)
    assert launcher.wait(10) is not None and dm.game_pids() <= already


def test_vrai_jeu_ouvert_a_l_ecran_laisse_ouvert(python_as):
    already, said = dm.game_pids(), []
    game = python_as(dm.SIM_EXE, "-c", SLEEP, "-ui_port=1", "-display_mode=monitor")
    assert dm.check_launch(None, already, say=said.append) and "ligne de commande" in said[0]
    assert game.poll() is None and game.pid in {pid for _name, pid in running.processes()}
    assert running.command_line(0) is None
