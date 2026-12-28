"""Essai provisoire : ouvrir un replay dans une fausse application iRacing faite comme la vraie (Electron), selon plusieurs
formes plausibles de son sélecteur d'écran ou de casque VR. Seule la connexion au jeu est remplacée.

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
from iretro.iracing import app_ui, display_mode as dm                   # noqa: E402

UI = DIST / dm.UI_EXE
APP = DIST / "resources" / "app"
if not UI.exists():
    shutil.copy(DIST / "electron.exe", UI)
base = Path(sys.base_prefix)
for name in (dm.SIM_EXE, dm.LAUNCHER_EXE):
    shutil.copy(base / "python.exe", OUT / name)
GAME = f"import subprocess, sys; subprocess.run([{str(OUT / dm.SIM_EXE)!r}, '-c', 'import time; time.sleep(120)', *sys.argv[1:]])"
lr.find_iracing_ui = lambda: UI
lr.resolve_replay = lambda r: "a.rpy"
lr.wait_for_replay = lambda **k: "connexion"


def install(shape, lock=False):
    shutil.rmtree(APP, ignore_errors=True)
    shutil.copytree(HERE / "app", APP)
    user = OUT / "profils" / f"{shape}-{lock}"
    shutil.rmtree(user, ignore_errors=True)
    (APP / "essai.json").write_text(json.dumps({
        "shape": shape, "lock": lock, "userData": str(user), "launcher": str(OUT / dm.LAUNCHER_EXE), "launcherScript": GAME,
        "env": {"PYTHONHOME": str(base), "PATH": f"{base};{os.environ['PATH']}"}}), encoding="utf-8")


def close():
    for exe in (dm.LAUNCHER_EXE, dm.SIM_EXE, dm.UI_EXE):
        subprocess.run(["taskkill", "/IM", exe, "/T", "/F"], capture_output=True)
    time.sleep(1)


def run(shape, lock=False, ecran=None):
    print(f"\n=== {shape}{' verrouillé pendant le jeu' if lock else ''}{' avec écran tenu' if ecran else ''}", flush=True)
    close()
    install(shape, lock)
    begun, said = time.time(), []

    def say(m):
        said.append(m)
        print(f"  [{time.time() - begun:5.1f}] {m}", flush=True)
    try:
        result = lr.open_replay(say=say, ecran=ecran)
    except dm.NotOnMonitor as e:
        result = f"refusé ({e})"
    except Exception:
        result = traceback.format_exc()
    app = app_ui.App()
    game = {mode for _pid, mode in dm._game(())[1] if mode}
    tree = app.describe()
    (OUT / f"arbre-{shape}.json").write_text("\n".join(json.dumps(d, ensure_ascii=False) for d in tree), encoding="utf-8")
    line = {"forme": shape, "resultat": result, "jeu": sorted(game), "affiche": dm.current(app.read()), "note": dm.read_note(),
            "duree_s": round(time.time() - begun, 1)}
    if ecran is not None:                          # la fin du filmage : appli réduite, jeu fermé, puis choix rendu
        fenetres_ui.reduire()
        time.sleep(1)
        line["elements_reduite"] = len(app.read() or [])
        fermeture.fermer_iracing({dm.UI_EXE}, None, say=say)
        if dm.pending():
            fenetres_ui.rouvrir()
            line["rendu_a_la_fin"] = dm.try_restore(say=say)
        line["affiche_a_la_fin"], line["note"] = dm.current(app.read()), dm.read_note()
        fenetres_ui.liberer()
    print("  ", [d for d in tree if dm.mode_of(d["name"])], flush=True)
    print("  =>", json.dumps(line, ensure_ascii=False), flush=True)
    dm._clear_note()
    return line


results = []
for shape in ("bootstrap3", "bootstrap5", "divs", "nested", "reactselect", "select", "title", "icon"):
    results.append(run(shape))
primary = next(e for e in lister_ecrans() if e.principal)
results.append(run("bootstrap3", lock=True, ecran=primary))

print("\n=== essai du PC", flush=True)
close()
install("bootstrap3")
subprocess.Popen(["explorer.exe", str(UI)])
time.sleep(8)
r = subprocess.run([sys.executable, "-m", "iretro.iracing.display_mode", "--essai"], cwd=HERE.parent)
results.append({"forme": "--essai", "code": r.returncode})
close()
print("\nRÉSUMÉ")
for r in results:
    print(json.dumps(r, ensure_ascii=False))
