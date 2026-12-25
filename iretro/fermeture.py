"""Fermeture d'iRacing en fin de traitement.

Règle : l'outil ne ferme que ce qu'il a lui-même ouvert.
- On note les programmes iRacing déjà ouverts avant de commencer (`instantane`).
- À la fin, on ne ferme que ceux qui sont apparus depuis (`a_fermer`).
- Le simulateur n'est fermé que s'il est en replay : jamais si une voiture est en
  piste (session en direct), au cas où.

L'application iRacing reçoit d'abord une demande polie (comme un clic sur la croix), puis est
forcée si elle ne s'est pas fermée au bout d'un moment. La demande ne vise que ses processus,
jamais leur arbre : `taskkill /T` sans `/F` échoue sur ses sous-processus sans fenêtre, et ne
demande alors rien à la fenêtre principale (elle « ne répondait » jamais, d'où 30 s d'attente).
Le simulateur est fermé de force tout de suite : en replay il n'a rien à enregistrer, et son son
vient d'être rendu aux enceintes, où il jouerait pendant l'attente.
"""
from __future__ import annotations

import csv
import io
import subprocess
import sys
import time

SIM_EXE = "iRacingSim64DX11.exe"
UI_EXE = "iRacingUI.exe"
# Ordre de fermeture : le simulateur avant l'application qui l'a lancé.
IRACING_EXES = (SIM_EXE, UI_EXE)
NO_WINDOW = 0x08000000
# Délai laissé à la fermeture douce avant de forcer, en secondes.
DELAI_DOUX_S = {SIM_EXE: 0.0, UI_EXE: 10.0}

DELAI_FORCE_S = 10.0        # un simulateur forcé met quelques secondes à libérer sa mémoire


# ---------- fonctions pures (testées sans Windows) ----------
def parse_tasklist(csv_text: str) -> dict:
    """Sortie de `tasklist /FO CSV /NH` -> {nom de l'exe en minuscules: [pid, ...]}."""
    found = {}
    for row in csv.reader(io.StringIO(csv_text)):
        if len(row) >= 2 and row[1].strip().isdigit():
            found.setdefault(row[0].strip().lower(), []).append(int(row[1]))
    return found


def a_fermer(avant, maintenant) -> list:
    """Programmes iRacing ouverts maintenant mais pas avant, dans l'ordre de fermeture."""
    avant = {e.lower() for e in avant}
    maintenant = {e.lower() for e in maintenant}
    return [e for e in IRACING_EXES if e.lower() in maintenant and e.lower() not in avant]


def sim_en_replay(ir) -> bool:
    """True si le simulateur ne fait que lire un replay (aucune voiture en piste).
    Sans connexion au SDK, on ne peut rien affirmer : on considère que oui seulement
    si l'outil a lui-même lancé le simulateur, ce que vérifie l'appelant."""
    if ir is None:
        return True
    try:
        return not ir["IsOnTrack"] and not ir["IsOnTrackCar"]
    except Exception:  # noqa: BLE001  (connexion perdue)
        return True


def mettre_en_pause(ir) -> None:
    """Replay en pause, juste avant de rendre le son du simulateur aux enceintes et de le fermer. Ne lève jamais."""
    if ir is None:
        return
    try:
        ir.replay_set_play_speed(0)
    except Exception:  # noqa: BLE001  (connexion perdue)
        pass


# ---------- Windows ----------
def _run(args):
    return subprocess.run(args, capture_output=True, text=True, creationflags=NO_WINDOW if sys.platform == "win32" else 0)


def processus() -> dict:
    """Programmes iRacing ouverts : {exe en minuscules: [pid, ...]}."""
    if sys.platform != "win32":
        return {}
    out = _run(["tasklist", "/FO", "CSV", "/NH"]).stdout
    names = {e.lower() for e in IRACING_EXES}
    return {k: v for k, v in parse_tasklist(out).items() if k in names}


def sim_ouvert() -> bool:
    """Le simulateur d'iRacing est-il ouvert (une course, ou une capture en cours) ?"""
    return SIM_EXE.lower() in processus()


def instantane() -> set:
    """Programmes iRacing ouverts à cet instant (à appeler avant d'ouvrir quoi que ce soit)."""
    return set(processus())


def _fermer_exe(exe: str, pids, doux_s: float, say) -> bool:
    if doux_s > 0:
        t0 = time.monotonic()
        for pid in pids:
            _run(["taskkill", "/PID", str(pid)])             # demande polie (WM_CLOSE), sans /T
        while time.monotonic() - t0 < doux_s:
            if exe.lower() not in processus():
                say(f"{exe} fermé en {time.monotonic() - t0:.0f} s.")
                return True
            time.sleep(0.5)
        say(f"{exe} n'a pas répondu en {doux_s:.0f} s, fermeture forcée.")
        pids = processus().get(exe.lower(), [])
    for pid in pids:
        _run(["taskkill", "/PID", str(pid), "/T", "/F"])
    fin = time.monotonic() + DELAI_FORCE_S
    while (reste := exe.lower() in processus()) and time.monotonic() < fin:
        time.sleep(0.5)
    return not reste


def fermer_iracing(avant, ir=None, say=print, doux_s: dict = None, avant_appli=None) -> list:
    """Ferme les programmes iRacing ouverts par l'outil depuis `avant`.
    Renvoie la liste des programmes fermés. `avant_appli` : appelé une fois le simulateur
    fermé, juste avant l'application iRacing (même si elle reste ouverte)."""
    fait = []

    def une_fois():
        if avant_appli is not None and not fait:
            fait.append(True)
            avant_appli()
    try:
        return _fermer(avant, ir, say, doux_s, une_fois)
    finally:
        une_fois()


def _fermer(avant, ir, say, doux_s, avant_appli) -> list:
    ouverts = processus()
    cibles = a_fermer(avant, ouverts)
    if not cibles:
        return []
    if SIM_EXE in cibles and not sim_en_replay(ir):
        say("Une voiture est en piste : iRacing reste ouvert.")
        return []
    if ir is not None:
        try:
            ir.shutdown()
        except Exception:  # noqa: BLE001
            pass
    doux_s = {**DELAI_DOUX_S, **(doux_s or {})}
    fermes = []
    for exe in cibles:
        if exe == UI_EXE:
            avant_appli()
        say(f"Fermeture de {exe}…")
        if _fermer_exe(exe, ouverts.get(exe.lower(), []), doux_s[exe], say):
            fermes.append(exe)
        else:
            say(f"Impossible de fermer {exe}.")
    return fermes
