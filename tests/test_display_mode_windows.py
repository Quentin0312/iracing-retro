"""Le jeu à l'écran et non dans le casque VR, essayé sous Windows avec de vrais programmes : une fausse application
iRacing et un faux jeu, copies de Python sous les noms d'iRacing. La lecture de la fenêtre, les clics, la ligne de commande,
la fermeture du jeu et le gardien d'un programme tué sont les vrais. L'application est aussi imitée par une page web, ce
qu'elle est, ouverte dans le navigateur de la machine de CI (ailleurs, sa fenêtre prendrait le clavier) : la chaîne qui filme
une course y passe en entier, jusqu'au jeu ouvert.

Rien n'est lancé si le vrai iRacing est ouvert : ces essais cliquent dans son application et ferment le jeu."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from iretro import ecran_capture, simulate
from iretro.filet import lire_runonce
from iretro.formats import TRACE, read_file
from iretro.iracing import app_ui, display_mode as dm, mode_selector as ms, running
from iretro.launch_replay import find_launch_index
from iretro.lot.process import environnement_etape
from tests import essai_capture

pytestmark = pytest.mark.windows
ROOT = Path(__file__).resolve().parent.parent
FAKE_APP = Path(__file__).with_name("fake_iracing_app.py")
FAKE_PAGE = Path(__file__).with_name("fake_iracing_page.html")
BROWSERS = (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe")
REPLAY = "course_7.rpy"
BROWSER_S = 180.0         # sur une machine de CI chargée, il lui a fallu de 5 à 37 s, et une fois plus de 60 (31/12)
INI = b"[Video]\r\nvidCaptureEnable=0   \t; Set to 0 to disable\r\nvideoFramerate=1\r\n"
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
                       timeout=200, cwd=ROOT,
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
def web_app(python_as, tmp_path):
    """La fausse page dans une vraie fenêtre de navigateur, sous le nom de l'application iRacing."""
    folders = [Path(os.environ[name]) for name in ("ProgramFiles(x86)", "ProgramFiles") if name in os.environ]
    browser = next((folder / tail for tail in BROWSERS for folder in folders if (folder / tail).exists()), None)
    if not os.environ.get("IRETRO_CI") or browser is None:
        pytest.skip("ouvre une fenêtre de navigateur : seulement en CI")
    exe = tmp_path / "ui" / dm.UI_EXE
    exe.parent.mkdir()
    shutil.copy(browser, exe)
    for folder in browser.parent.iterdir():
        if folder.name[0].isdigit():                       # sa version, en liens : 700 Mo qui ne sont pas copiés
            shutil.copytree(folder, exe.parent / folder.name, copy_function=os.link)
    p = subprocess.Popen([str(exe), f"--app={FAKE_PAGE.as_uri()}", f"--user-data-dir={tmp_path / 'profil'}", "--no-first-run",
                          "--no-default-browser-check", "--force-renderer-accessibility", "--window-size=1000,900"])
    app = app_ui.App()
    try:
        assert ms.wait(lambda: choice(app) == "openxr", BROWSER_S), (p.poll(), app_ui.windows_of({dm.UI_EXE.lower()}), app.describe())
        yield app
    finally:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        p.wait(10)


def test_vraie_page_lue_vite_et_reglee(web_app, frozen):
    """30/12 : une lecture prenait plus de 3 s sur le PC, et le choix changé n'était jamais relu. Près de 600 éléments ici,
    comme la page des replays, à côté d'un programme figé, qui coûtait 10 s à chaque lecture."""
    begun = time.perf_counter()
    nodes = web_app.read()
    took = time.perf_counter() - begun
    assert len(nodes) > 500 and ("Display", "Button") in nodes and took < 2, (len(nodes), took)
    assert Path(sys.executable).name.lower() in essai_capture.silent_programs()      # l'essai sur le PC le nomme
    selector = ms.Selector(web_app)
    for mode in ("openvr", "openxr"):
        assert selector.choose(mode) is True and choice(web_app) == mode and selector.read() == mode
    link = find_launch_index(web_app.read(), REPLAY)
    assert web_app.value(link).endswith(f"#{REPLAY}")


class Chain:
    """La chaîne qui filme une course, lancée comme la nuit, sur des réglages d'iRacing et des dossiers à elle."""

    def __init__(self, tmp_path):
        self.ini, replays = tmp_path / "iRacing" / ecran_capture.APP_INI, tmp_path / "replays"
        self.out, self.log = tmp_path / "sorties", tmp_path / "journal.txt"
        race = self.out / "courses" / "essai"
        for folder in (self.ini.parent, replays, race):
            folder.mkdir(parents=True)
        self.ini.write_bytes(INI)
        (replays / REPLAY).touch()
        simulate.write(str(TRACE.path(race)), *simulate.generate(simulate.demo_scenario()))
        env = {**environnement_etape(), "IRETRO_DIR": str(self.out), "IRETRO_IRACING_DIR": str(self.ini.parent),
               "IRETRO_REPLAY_DIR": str(replays)}
        with self.log.open("w", encoding="utf-8") as out:
            self.process = subprocess.Popen([sys.executable, "-m", "iretro.retro", REPLAY, "--course", "essai", "--sans-scan",
                                             "--sans-montage"], cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT)

    @property
    def said(self) -> str:
        return self.log.read_text(encoding="utf-8")

    def left(self) -> list[str]:
        """Ce qui reste à remettre."""
        runonce = [name for name in (dm.RUNONCE_NAME, ecran_capture.RUNONCE_ECRAN) if lire_runonce(name)]
        return [p.name for p in (self.out / "etat").rglob("*") if p.is_file()] + runonce + [
            self.ini.name] * (read_file(self.ini) != INI)

    def launches(self, app) -> bool:
        """Elle a mis l'application sur l'écran, puis demandé le replay."""
        def asked():
            return any(name == f"lancé {REPLAY} en Monitor" for name, _type in app.read() or [])
        return ms.wait(lambda: self.process.poll() is not None or asked(), 120) and self.process.poll() is None


@pytest.fixture
def chain(web_app, tmp_path):
    chain = Chain(tmp_path)
    yield chain
    chain.process.kill()
    chain.process.wait(10)


def test_vraie_chaine_refuse_le_casque_et_remet_tout(chain, web_app, python_as):
    """Le défaut signalé le 25/12 : iRacing réglé sur le casque. Le jeu s'y ouvre quand même : refermé, rien de filmé."""
    assert chain.launches(web_app) and chain.ini.name in chain.left(), chain.said
    game = python_as(dm.SIM_EXE, "-c", SLEEP, "-display_mode=openxr")
    assert chain.process.wait(120) == dm.CODE_NOT_ON_MONITOR and game.poll() is not None, chain.said
    assert choice(web_app) == "openxr" and chain.left() == [], chain.said


def test_vraie_chaine_tuee_ses_gardiens_remettent_tout(chain, web_app, python_as):
    assert chain.launches(web_app), chain.said
    game = python_as(dm.SIM_EXE, "-c", SLEEP, "-display_mode=monitor")
    assert ms.wait(lambda: "choix openxr retrouvé" in chain.said, 60) and choice(web_app) == "openxr", chain.said
    chain.process.kill()
    chain.process.wait(10)
    time.sleep(6)                                          # le gardien passe : le jeu ouvert, il attend
    assert game.poll() is None and chain.ini.name in chain.left()
    game.kill()
    assert ms.wait(lambda: not chain.left(), 90), chain.left()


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
