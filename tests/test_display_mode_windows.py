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
FROZEN = ("import ctypes, time; ctypes.WinDLL('user32').CreateWindowExW(0x08000080, 'STATIC', 'programme en panne', 0x10C00000, "
          "30, 700, 200, 60, None, None, None, None); print('figee', flush=True); time.sleep(120)")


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
def frozen():
    """Un programme figé : sa fenêtre, dans un coin de l'écran, ne répond plus à rien."""
    p = subprocess.Popen([sys.executable, "-c", FROZEN], stdout=subprocess.PIPE, encoding="utf-8")
    assert p.stdout.readline().strip() == "figee"
    yield
    p.kill()
    p.wait(10)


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
        assert ms.wait(lambda: choice(app) == "openxr", 60), [app_ui.title_of(h) for h in app_ui.windows_of({browser.name})]
        yield app
    finally:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        p.wait(10)


def seconds(what):
    begun = time.perf_counter()
    out = what()
    return time.perf_counter() - begun, out


def test_vraie_page_lue_vite_et_reglee(web_app, frozen):
    """30/12 : une lecture prenait plus de 3 s, le temps d'interroger toutes les fenêtres du PC, et le choix changé n'était
    jamais relu. Près de 600 éléments ici, comme la page des replays, à côté d'un programme figé."""
    took, nodes = seconds(web_app.read)
    assert len(nodes) > 500 and ("Display", "Button") in nodes and took < 2, (len(nodes), took)
    selector = ms.Selector(web_app)
    for mode in ("openxr", "monitor", "openvr", "openxr"):
        assert selector.choose(mode) is True and choice(web_app) == mode and selector.read() == mode
    link = next(i for i, node in enumerate(web_app.read()) if node == ("course 7", "Hyperlink"))
    assert web_app.value(link) == "https://exemple.invalid/course/7"


def test_mesure(web_app, request):
    """Ce que coûte une lecture, avant et après, avec ou sans programme figé ; mesure à retirer."""
    import warnings
    uia = web_app._uia

    def old_window():
        found = uia.GetRootElement().FindAll(2, uia.CreateTrueCondition())
        names = [(e.CurrentName, app_ui.exe_of(e.CurrentProcessId)) for e in (found.GetElement(i) for i in range(found.Length))]
        return next(n for n in names if n[0] == "iRacing"), len(names)

    def one_by_one():
        found = web_app._window().FindAll(app_ui.SCOPE_DESCENDANTS, uia.CreateTrueCondition())
        els = [found.GetElement(i) for i in range(found.Length)]
        return [(e.CurrentName, e.CurrentControlType, e.CurrentControlType) for e in els]
    said = []
    for state in ("sans figé", "avec figé", "figé depuis 8 s"):
        if state == "avec figé":
            request.getfixturevalue("frozen")
        if state == "figé depuis 8 s":
            time.sleep(8)
        for name, what in (("ancienne fenêtre", old_window), ("nouvelle fenêtre", web_app._window), ("d'un coup", web_app.read),
                           ("un par un", one_by_one)):
            took, out = seconds(what)
            said.append(f"{state}, {name} {took:.3f} s {len(out) if isinstance(out, list) else out if isinstance(out, tuple) else ''}")
    said.append(f"read {seconds(ms.Selector(web_app).read)[0]:.2f} s, choose {seconds(lambda: ms.Selector(web_app).choose('monitor'))[0]:.2f} s")
    warnings.warn(" ; ".join(said), stacklevel=1)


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
