"""Lancer une étape dans son processus, la surveiller (chien de garde), l'arrêter proprement ou net."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Collection
from pathlib import Path

from .. import batch_state
from ..common import REPO_DIR
from ..config import config
from . import paths, stop
from .journal import log

CODE_ARRETE = -2                  # code d'une étape interrompue à la demande
CODE_FIGEE = -3                   # code d'une étape arrêtée net parce qu'elle ne donnait plus signe de vie
DELAI_ARRET_PROPRE_S = 120        # temps laissé à l'étape pour refermer iRacing et tout remettre
VERIF_SILENCE_S = 30.0            # le chien de garde regarde les fichiers surveillés à ce rythme
IGNORES_PAR_LE_CHIEN = (".wav",)  # le son s'enregistre tout seul, même si la capture est bloquée
NEW_GROUP = 0x00000200       # CREATE_NEW_PROCESS_GROUP : l'étape reçoit CTRL+BREAK sans le lot
NO_WINDOW = 0x08000000       # CREATE_NO_WINDOW : console cachée, aucune fenêtre sur l'écran de Quentin


def sans_fenetre() -> int:
    """Drapeaux d'une commande courte (taskkill, shutdown) : jamais de fenêtre."""
    return NO_WINDOW if sys.platform == "win32" else 0


def a_une_console() -> bool:
    """Le lot est-il rattaché à une console (terminal, ou console cachée de la tâche du soir et du
    bouton Analyser) ? Hors Windows, la question ne se pose pas."""
    if sys.platform != "win32":
        return True
    import ctypes
    liste = (ctypes.c_uint32 * 1)()
    return ctypes.windll.kernel32.GetConsoleProcessList(liste, 1) > 0


def drapeaux_etape(windows: bool, console: bool) -> int:
    """Drapeaux de lancement d'une étape. Avec une console, l'étape la partage (visible ou cachée,
    elle n'ouvre rien) et reçoit CTRL+BREAK par son groupe. Sans console (lot lancé par pythonw,
    ou par une session sans terminal), Windows ouvrirait une nouvelle fenêtre pour chaque étape :
    elle reçoit une console cachée à elle (CREATE_NO_WINDOW), que `ctrl_break` rejoint le temps
    de l'arrêt propre."""
    if not windows:
        return 0
    return NEW_GROUP if console else NEW_GROUP | NO_WINDOW


def ctrl_break(p: subprocess.Popen) -> None:
    """Envoie CTRL+BREAK au groupe de l'étape. Si le lot n'a pas de console, il rejoint un instant
    la console cachée de l'étape pour le faire (Windows ne l'envoie qu'aux processus de la même
    console), sans se l'envoyer à lui-même. OSError si c'est impossible."""
    if sys.platform != "win32":
        p.send_signal(signal.SIGINT)
        return
    if a_une_console():
        p.send_signal(signal.CTRL_BREAK_EVENT)
        return
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    if not k.AttachConsole(p.pid):
        raise OSError(ctypes.get_last_error(), "console de l'étape inaccessible")
    try:
        k.SetConsoleCtrlHandler(None, True)
        if not k.GenerateConsoleCtrlEvent(signal.CTRL_BREAK_EVENT, p.pid):
            raise OSError(ctypes.get_last_error(), "CTRL+BREAK refusé")
    finally:
        k.FreeConsole()
        k.SetConsoleCtrlHandler(None, False)


def signe_de_vie(chemins: Collection[Path]) -> tuple[int, int, float]:
    """(nombre, taille totale, dernière modification) des fichiers sous ces dossiers (sous-dossiers
    compris), hors .wav : elle change dès qu'un fichier apparaît, grossit ou est réécrit. La taille
    compte aussi : sous Windows, la date d'un fichier encore ouvert en écriture peut tarder."""
    n, taille, modif = 0, 0, 0.0
    for racine in chemins:
        for dossier, _, fichiers in os.walk(racine):
            for f in fichiers:
                if f.lower().endswith(IGNORES_PAR_LE_CHIEN):
                    continue
                try:
                    st = os.stat(os.path.join(dossier, f))
                except OSError:
                    continue
                n, taille, modif = n + 1, taille + st.st_size, max(modif, st.st_mtime)
    return n, taille, modif


def silence_s(maintenant: float, derniere_ligne: float, dernier_changement: float) -> float:
    """Depuis combien de secondes l'étape ne donne plus signe de vie : ni ligne écrite au journal,
    ni changement des fichiers surveillés (`signe_de_vie` : la compression fait grossir sa vidéo,
    iRacing la sienne)."""
    return maintenant - max(derniere_ligne, dernier_changement)


def environnement_etape() -> dict[str, str]:
    """Ce que reçoit chaque étape : son journal en UTF-8, écrit au fil de l'eau."""
    return {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}


def lancer(cmd: list[str], delai_s: float, surveiller: Collection[Path] = (), silence_max_s: float | None = None) -> int:
    """Lance une commande et recopie sa sortie (écran et journal, via sys.stdout).
    Renvoie son code de sortie (-1 si arrêtée pour dépassement du temps).
    Chien de garde (étapes longues, qui donnent `surveiller`) : si l'étape n'écrit plus rien au
    journal et ne modifie plus aucun fichier sous `surveiller` pendant `silence_max_s` (défaut :
    `[lot] silence_max_min`), elle est figée : arrêtée net, code CODE_FIGEE, la cause au journal.
    Les étapes courtes (extraction, analyse) n'ont que leur temps limite."""
    flags = drapeaux_etape(sys.platform == "win32", a_une_console())
    if not surveiller:
        silence_max_s = None
    elif silence_max_s is None:
        silence_max_s = config().lot.silence_max_min * 60
    p = subprocess.Popen(cmd, cwd=REPO_DIR, env=environnement_etape(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace", creationflags=flags)
    vie = {"t": time.time(), "ligne": "", "fichiers": signe_de_vie(surveiller), "t_fichiers": time.time()}

    def recopier():
        for ligne in p.stdout:
            vie["t"], vie["ligne"] = time.time(), ligne.strip() or vie["ligne"]
            try:
                sys.stdout.write("    " + ligne)
                sys.stdout.flush()
            except (OSError, ValueError):
                pass      # continuer à lire quoi qu'il arrive : un tuyau plein bloquerait l'étape

    t = threading.Thread(target=recopier, daemon=True)
    t.start()
    fin = time.monotonic() + delai_s
    prochaine_verif = time.monotonic() + VERIF_SILENCE_S
    while True:
        try:
            code = p.wait(timeout=1)
            break
        except subprocess.TimeoutExpired:
            pass
        if stop.arret_demande():
            interrompre(p)
            code = CODE_ARRETE
            break
        if time.monotonic() >= fin:
            log(f"Temps limite dépassé ({delai_s / 3600:.1f} h) : arrêt de la course.")
            tuer(p)
            code = -1
            break
        if time.monotonic() >= prochaine_verif:
            prochaine_verif = time.monotonic() + VERIF_SILENCE_S
            batch_state.touch_lock(paths.dossier_lot())     # le lot vit (verrou jamais pris pour abandonné)
            signe = signe_de_vie(surveiller)
            if signe != vie["fichiers"]:
                vie["fichiers"], vie["t_fichiers"] = signe, time.time()
            muet = silence_s(time.time(), vie["t"], vie["t_fichiers"])
            if silence_max_s and muet >= silence_max_s:
                log(f"Étape figée : rien écrit au journal ni aucun fichier modifié depuis {muet / 60:.0f} min "
                    f"(dernière ligne : « {vie['ligne'][:160]} »). Arrêt net.")
                tuer(p)
                code = CODE_FIGEE
                break
    t.join(timeout=10)
    return code


def tuer(p: subprocess.Popen) -> None:
    """Arrêt net d'une étape et de ce qu'elle a lancé (les gardiens d'iretro.filet remettent le son)."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=sans_fenetre())
    else:
        p.kill()
    p.wait()


def interrompre(p: subprocess.Popen, delai_s: float | None = None) -> None:
    """Arrêt propre d'une étape : CTRL+BREAK à son groupe de processus (KeyboardInterrupt dans la
    chaîne, voir common.arret_propre : iRacing refermé, son et écran remis), arrêt net au-delà du délai."""
    log("Arrêt demandé : l'étape en cours se termine proprement…")
    delai_s = DELAI_ARRET_PROPRE_S if delai_s is None else delai_s
    try:
        ctrl_break(p)
    except OSError as err:           # console injoignable : on ne peut pas le prévenir
        log(f"Arrêt propre impossible ({err}) : arrêt net.")
        tuer(p)
        return
    try:
        p.wait(timeout=delai_s)
    except subprocess.TimeoutExpired:
        log(f"L'étape ne s'est pas arrêtée en {delai_s:.0f} s : arrêt net.")
        tuer(p)
