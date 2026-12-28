"""Essai provisoire : ouvrir un replay dans une fausse application iRacing faite comme la vraie (Electron, React, Chakra UI),
selon plusieurs formes de son sélecteur d'écran ou de casque VR, et quand sa page n'est pas dessinée (fenêtre couverte, écran
éteint, session verrouillée). Seule la connexion au jeu est remplacée.

  python essai-ui/essai.py <dossier dist d'electron> <dossier de sortie> <formes | invites | cachee>
"""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
DIST, OUT, PART = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3]
OUT.mkdir(parents=True, exist_ok=True)
os.environ.update(IRETRO_DIR=str(OUT / "sorties"), IRETRO_CONFIG_DIR=str(OUT / "reglages"), PYTHONUTF8="1")

from iretro import awake, fenetres_ui, fermeture, launch_replay as lr   # noqa: E402
from iretro.ecran_capture import lister_ecrans, rallumer                # noqa: E402
from iretro.iracing import app_ui, display_mode as dm, mode_selector as ms   # noqa: E402

UI = DIST / dm.UI_EXE
APP = DIST / "resources" / "app"
LOG = OUT / "lancements.txt"
SEEN = OUT / "lancements.txt.vue"
if not UI.exists():
    shutil.copy(DIST / "electron.exe", UI)
base = Path(sys.base_prefix)
for name in (dm.SIM_EXE, dm.LAUNCHER_EXE):
    shutil.copy(base / "python.exe", OUT / name)
GAME = f"import subprocess, sys; subprocess.run([{str(OUT / dm.SIM_EXE)!r}, '-c', 'import time; time.sleep(120)', *sys.argv[1:]])"
# Une fenêtre ordinaire en plein écran : le jeu, ou le navigateur de Quentin.
COVER = "import tkinter as t; w = t.Tk(); w.title('devant'); w.attributes('-fullscreen', True); w.after(150000, w.destroy); w.mainloop()"
lr.find_iracing_ui = lambda: UI
lr.resolve_replay = lambda r: "a.rpy"
lr.wait_for_replay = lambda **k: "connexion"
dm.START_S = 45.0
user32 = ctypes.windll.user32
covers, results = [], []


def install(page, query, tray=False):
    shutil.rmtree(APP, ignore_errors=True)
    shutil.copytree(HERE / "app", APP)
    user = OUT / "profils" / f"{time.time():.0f}"
    LOG.write_text("")
    SEEN.write_text("")
    (APP / "essai.json").write_text(json.dumps({
        "page": page, "query": query, "tray": tray, "userData": str(user), "launcher": str(OUT / dm.LAUNCHER_EXE), "launcherScript": GAME,
        "log": str(LOG), "env": {"PYTHONHOME": str(base), "PATH": f"{base};{os.environ['PATH']}"}}), encoding="utf-8")


def close():
    uncover()
    for exe in (dm.LAUNCHER_EXE, dm.SIM_EXE, dm.UI_EXE):
        subprocess.run(["taskkill", "/IM", exe, "/T", "/F"], capture_output=True)
    time.sleep(1)


def cover():
    covers.append(subprocess.Popen([sys.executable, "-c", COVER]))


def uncover():
    while covers:
        subprocess.run(["taskkill", "/PID", str(covers.pop().pid), "/T", "/F"], capture_output=True)


def seen():
    return SEEN.read_text().split("\n")[-2:][0].split()[-1:] or ["?"]


def until(condition, delay_s):
    end = time.time() + delay_s
    while not (value := condition()) and time.time() < end:
        time.sleep(0.3)
    return value


def start_app():
    """L'application déjà ouverte par Quentin."""
    subprocess.Popen(["explorer.exe", str(UI)])
    app = app_ui.App()
    until(lambda: len(app.read() or []) > app_ui.MIN_NODES, 60)
    time.sleep(1)
    return app


def screen_off():
    user32.SendMessageTimeoutW(0xFFFF, 0x0112, 0xF170, 2, 2, 1000, ctypes.byref(ctypes.c_ulong()))   # SC_MONITORPOWER : éteint


def minimised():
    for hwnd in fenetres_ui._fenetres_ui():
        user32.ShowWindow(hwnd, 6)


def show(title, app, keep):
    """Ce que Windows voit des éléments utiles : c'est ce que montrera le fichier du vrai essai."""
    print(f"  -- {title}")
    for d in app.describe():
        if keep(d):
            print("    ", json.dumps({k: v for k, v in d.items() if k not in ("id", "hidden", "enabled")}, ensure_ascii=True))


def tray():
    """Déjà ouverte, sans fenêtre."""


def run(page, query, ecran=None, hide=None, game_in_front=False, tree=False, wake=False):
    title = " ".join([f"{k}={v}" for k, v in query.items()] + ["écran tenu"] * bool(ecran) + [hide.__name__ if hide else ""]
                     + ["jeu devant"] * game_in_front)
    print(f"\n=== {page} {title}", flush=True)
    close()
    install(page, query, hide is tray)
    line = {"forme": title + " rallumé" * wake}
    if hide is tray:
        subprocess.Popen(["explorer.exe", str(UI)])
        time.sleep(6)
        line["elements avant"] = app_ui.App().read()
    elif hide:
        start_app()
        hide()
        until(lambda: seen() == ["hidden"], 15)
        line["page avant"] = seen()[0]
    if wake:
        t, before = time.time(), lister_ecrans()
        line["sans saisie depuis s"] = round(awake.idle_s())
        rallumer()
        line["rallumé en s"], line["écrans inchangés"], line["page rallumée"] = round(time.time() - t, 1), lister_ecrans() == before, seen()[0]
    begun = time.time()

    def say(m):
        print(f"  [{time.time() - begun:5.1f}] {m}", flush=True)
    real = dm.try_restore

    def covered(app=None, say=print):
        cover()
        until(lambda: seen() == ["hidden"], 15)
        line["page pendant"] = seen()[0]
        return real(app, say)
    if game_in_front:
        dm.try_restore = covered
    try:
        result = lr.open_replay(say=say, ecran=ecran)
    except dm.NotOnMonitor as e:
        result = f"refusé ({e})"
    except Exception:
        result = traceback.format_exc()[-300:]
    dm.try_restore = real
    app = app_ui.App()
    if hide:
        line["verrouillée"] = awake.session_locked()
    line.update({"resultat": result, "lancements": LOG.read_text().split(), "note": (dm.read_note() or {}).get("mode"),
                 "duree_s": round(time.time() - begun, 1)})
    if result is None:
        show("échec", app, lambda d: d["rect"][3] > 0 and (d["name"] or d["type"] != "Pane"))
    uncover()
    t = time.time()
    selector = ms.Selector(app)
    line["affiche"], line["lecture_s"] = selector.read(), round(time.time() - t, 1)
    if tree:
        show("fermé", app, lambda d: d["rect"][1] < 130 and (d["opened"] is not None or not app_ui.letters(d["name"])))
        opened = selector._open()
        show("ouvert", app, lambda d: ms.mode_of(d["name"]) or "display" in app_ui.letters(d["name"]))
        print("  -- essayés :", json.dumps(selector.tried, ensure_ascii=True))
        if opened:
            opened[1]()
    if ecran is not None:                          # la fin du filmage : appli réduite, jeu fermé, puis choix rendu
        fenetres_ui.reduire()
        time.sleep(1)
        line["elements_reduite"] = len(app.read() or [])
        fermeture.fermer_iracing({dm.UI_EXE}, None, say=say)
        if dm.pending():
            fenetres_ui.rouvrir()
            line["rendu_a_la_fin"] = dm.try_restore(say=say)
        line["affiche_a_la_fin"], line["note"] = ms.Selector(app).read(), (dm.read_note() or {}).get("mode")
        fenetres_ui.liberer()
    line["page"] = " ".join(SEEN.read_text().split())
    print("  =>", json.dumps(line, ensure_ascii=False), flush=True)
    dm._clear_note()
    results.append(line)


def guardian():
    """Chaîne tuée : OpenXR à remettre. L'application est couverte (rien ne bouge), puis Quentin la met devant lui."""
    print("\n=== gardien", flush=True)
    close()
    install(C, {"name": "none", "mode": "Monitor"})
    app = start_app()
    dm._write_note("openxr")
    dm._note_path().write_text(json.dumps({"mode": "openxr", "pid": 2 ** 22 + 4}))
    cover()
    until(lambda: seen() == ["hidden"], 15)
    line = {"forme": "gardien", "page avant": seen()[0]}
    p = subprocess.Popen([sys.executable, "-m", "iretro.iracing.display_mode", "--gardien", str(2 ** 22 + 4)], cwd=HERE.parent)
    time.sleep(15)
    line["note couverte"], line["regardée couverte"] = (dm.read_note() or {}).get("mode"), fenetres_ui.regardee()
    uncover()
    fenetres_ui.montrer()
    line["regardée devant"], t = fenetres_ui.regardee(), time.time()
    until(lambda: not dm.pending(), 40)
    line["remis en s"], line["note"], line["affiche"] = round(time.time() - t, 1), dm.read_note(), ms.Selector(app).read()
    until(lambda: p.poll() is not None, 10)
    line["gardien fini"], line["page"] = p.poll(), " ".join(SEEN.read_text().split())
    print("  =>", json.dumps(line, ensure_ascii=False), flush=True)
    results.append(line)


primary = next(e for e in lister_ecrans() if e.principal)
C, F = "chakra.html", "formes.html"
if PART == "formes":
    for i, query in enumerate((
            {"name": "none", "icon": "font", "entries": "option"}, {"name": "none", "icon": "svg", "entries": "option"},
            {"name": "button", "icon": "font", "entries": "item"}, {"name": "static", "icon": "font", "entries": "option"},
            {"name": "mode", "icon": "svg", "entries": "option"}, {"name": "none", "icon": "svg", "entries": "item"},
            {"name": "device", "icon": "svg", "entries": "option"}, {"name": "none", "icon": "svg", "entries": "item", "tip": "true"})):
        run(C, query, tree=i in (0, 1))
    for shape in ("bootstrap3", "nested", "select", "icon"):
        run(F, {"shape": shape, "lock": "false"}, tree=shape == "select")
    run(F, {"shape": "bootstrap3", "lock": "true"}, ecran=primary)
elif PART == "invites":
    run(C, {"prompt": "chakra"})
    run(C, {"prompt": "legacy"})
    run(C, {"prompt": "chakra", "icon": "svg", "entries": "item"})
    print("\n=== essai du PC", flush=True)
    close()
    install(C, {"name": "none"})
    start_app()
    r = subprocess.run([sys.executable, "-m", "iretro.iracing.display_mode", "--essai"], cwd=HERE.parent)
    results.append({"forme": "--essai", "code": r.returncode})
    subprocess.run([sys.executable, "-m", "iretro.iracing.display_mode"], cwd=HERE.parent)
else:
    run(C, {"name": "none"}, hide=cover)
    run(C, {"name": "none"}, hide=minimised)
    run(C, {"name": "none"}, hide=tray)
    run(C, {"name": "none"}, hide=screen_off, tree=True)
    time.sleep(61)
    run(C, {"name": "none"}, hide=screen_off, wake=True)
    run(C, {"name": "mode"}, hide=screen_off)
    run(C, {"prompt": "chakra"}, hide=screen_off)
    run(C, {"name": "none"}, ecran=primary, game_in_front=True)
    run(C, {"name": "none"}, ecran=primary)
    guardian()
    run(C, {"name": "none"}, hide=user32.LockWorkStation)      # en dernier : la session ne se rouvre pas
    run(C, {"name": "mode", "mode": "Monitor"}, hide=user32.LockWorkStation)
close()
print("\nRÉSUMÉ")
for r in results:
    print(json.dumps(r, ensure_ascii=False))
