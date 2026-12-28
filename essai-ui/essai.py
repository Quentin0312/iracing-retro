"""Essai provisoire : ouvrir un replay dans une fausse application iRacing faite comme la vraie (Electron, React, Chakra UI),
selon plusieurs formes de son sélecteur d'écran ou de casque VR. Seule la connexion au jeu est remplacée.

  python essai-ui/essai.py <dossier dist d'electron> <dossier de sortie>
"""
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
DIST, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
os.environ.update(IRETRO_DIR=str(OUT / "sorties"), IRETRO_CONFIG_DIR=str(OUT / "reglages"), PYTHONUTF8="1")

from iretro import fenetres_ui, fermeture, launch_replay as lr          # noqa: E402
from iretro.ecran_capture import lister_ecrans                          # noqa: E402
from iretro.iracing import app_ui, display_mode as dm, mode_selector as ms   # noqa: E402

UI = DIST / dm.UI_EXE
APP = DIST / "resources" / "app"
LOG = OUT / "lancements.txt"
if not UI.exists():
    shutil.copy(DIST / "electron.exe", UI)
base = Path(sys.base_prefix)
for name in (dm.SIM_EXE, dm.LAUNCHER_EXE):
    shutil.copy(base / "python.exe", OUT / name)
GAME = f"import subprocess, sys; subprocess.run([{str(OUT / dm.SIM_EXE)!r}, '-c', 'import time; time.sleep(120)', *sys.argv[1:]])"
COVER = ("import tkinter as t; w = t.Tk(); w.overrideredirect(True); w.attributes('-topmost', True); "
         "w.geometry(f'{w.winfo_screenwidth()}x{w.winfo_screenheight()}+0+0'); w.after(60000, w.destroy); w.mainloop()")
lr.find_iracing_ui = lambda: UI
lr.resolve_replay = lambda r: "a.rpy"
lr.wait_for_replay = lambda **k: "connexion"


def install(page, query):
    shutil.rmtree(APP, ignore_errors=True)
    shutil.copytree(HERE / "app", APP)
    user = OUT / "profils" / f"{time.time():.0f}"
    LOG.write_text("")
    (APP / "essai.json").write_text(json.dumps({
        "page": page, "query": query, "userData": str(user), "launcher": str(OUT / dm.LAUNCHER_EXE), "launcherScript": GAME,
        "log": str(LOG), "env": {"PYTHONHOME": str(base), "PATH": f"{base};{os.environ['PATH']}"}}), encoding="utf-8")


def close():
    for exe in (dm.LAUNCHER_EXE, dm.SIM_EXE, dm.UI_EXE):
        subprocess.run(["taskkill", "/IM", exe, "/T", "/F"], capture_output=True)
    time.sleep(1)


def show(title, app, keep):
    """Ce que Windows voit des éléments utiles : c'est ce que montrera le fichier du vrai essai."""
    print(f"  -- {title}")
    for d in app.describe():
        if keep(d):
            print("    ", json.dumps({k: v for k, v in d.items() if k not in ("help", "id", "hidden", "enabled")}, ensure_ascii=True))


def run(page, query, ecran=None, cover=False, tree=False):
    title = " ".join(f"{k}={v}" for k, v in query.items()) + (" écran tenu" if ecran else "") + (" couverte" if cover else "")
    print(f"\n=== {page} {title}", flush=True)
    close()
    install(page, query)
    begun, said, covers = time.time(), [], []

    def say(m):
        said.append(m)
        print(f"  [{time.time() - begun:5.1f}] {m}", flush=True)
    real = dm.try_restore

    def covered(app=None, say=print):
        covers.append(subprocess.Popen([sys.executable, "-c", COVER]))
        time.sleep(4)
        return real(app, say)
    if cover:
        dm.try_restore = covered
    try:
        result = lr.open_replay(say=say, ecran=ecran)
    except dm.NotOnMonitor as e:
        result = f"refusé ({e})"
    except Exception:
        result = traceback.format_exc()
    dm.try_restore = real
    app = app_ui.App()
    line = {"forme": title, "resultat": result, "lancements": LOG.read_text().split(), "note": dm.read_note(),
            "duree_s": round(time.time() - begun, 1), "affiche": ms.read_mode(app)}
    if tree:
        show("fermé", app, lambda d: d["rect"][1] < 130 and (d["opened"] is not None or not app_ui.letters(d["name"])))
        shut = ms._open_menu(app)
        show("ouvert", app, lambda d: ms.mode_of(d["name"]) or "display" in app_ui.letters(d["name"]))
        if shut:
            shut()
    for c in covers:
        subprocess.run(["taskkill", "/PID", str(c.pid), "/T", "/F"], capture_output=True)
    if ecran is not None:                          # la fin du filmage : appli réduite, jeu fermé, puis choix rendu
        fenetres_ui.reduire()
        time.sleep(1)
        line["elements_reduite"] = len(app.read() or [])
        fermeture.fermer_iracing({dm.UI_EXE}, None, say=say)
        if dm.pending():
            fenetres_ui.rouvrir()
            line["rendu_a_la_fin"] = dm.try_restore(say=say)
        line["affiche_a_la_fin"], line["note"] = ms.read_mode(app), dm.read_note()
        fenetres_ui.liberer()
    print("  =>", json.dumps(line, ensure_ascii=False), flush=True)
    dm._clear_note()
    return line


primary = next(e for e in lister_ecrans() if e.principal)
results = []
C = "chakra.html"
for i, query in enumerate((
        {"name": "none", "icon": "font", "entries": "option"}, {"name": "none", "icon": "svg", "entries": "option"},
        {"name": "button", "icon": "font", "entries": "item"}, {"name": "static", "icon": "font", "entries": "option"},
        {"name": "mode", "icon": "svg", "entries": "option"}, {"name": "none", "icon": "svg", "entries": "item"})):
    results.append(run(C, query, tree=i in (0, 1, 2)))
results.append(run(C, {"prompt": "chakra"}))
results.append(run(C, {"prompt": "legacy"}))
results.append(run(C, {"prompt": "chakra", "icon": "svg", "entries": "item"}))
results.append(run(C, {"name": "none"}, ecran=primary, cover=True))
for shape in ("bootstrap3", "divs", "nested", "select"):
    results.append(run("formes.html", {"shape": shape, "lock": "false"}, tree=shape == "select"))
results.append(run("formes.html", {"shape": "bootstrap3", "lock": "true"}, ecran=primary))

print("\n=== essai du PC", flush=True)
close()
install(C, {"name": "none"})
subprocess.Popen(["explorer.exe", str(UI)])
time.sleep(8)
r = subprocess.run([sys.executable, "-m", "iretro.iracing.display_mode", "--essai"], cwd=HERE.parent)
results.append({"forme": "--essai", "code": r.returncode})
subprocess.run([sys.executable, "-m", "iretro.iracing.display_mode"], cwd=HERE.parent)
close()
print("\nRÉSUMÉ")
for r in results:
    print(json.dumps(r, ensure_ascii=False))
