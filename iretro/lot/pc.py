"""Le PC autour du lot : simulateur ouvert (course en cours), extinction à la fin."""
from __future__ import annotations

import subprocess
import sys
import time

from .. import batch_state
from . import paths, process, stop
from .journal import log

DELAI_EXTINCTION_S = 300


def sim_ouvert() -> bool:
    from ..fermeture import sim_ouvert as ouvert
    return ouvert()


def attendre_sim_ferme(max_s: float) -> bool:
    if not sim_ouvert():
        return True
    log("Le simulateur est ouvert (course en cours ?) : le lot attend qu'il soit fermé.")
    fin = time.time() + max_s
    while time.time() < fin:
        for _ in range(60):              # 5 min, en restant à l'écoute du bouton Arrêter
            if stop.arret_demande():
                return False
            time.sleep(5)
        batch_state.touch_lock(paths.dossier_lot())
        if not sim_ouvert():
            log("Simulateur fermé, on commence dans 1 minute.")
            time.sleep(60)
            return True
    return False


def eteindre() -> None:
    msg = "Lot du soir iRacing terminé : extinction dans 5 minutes. Pour annuler : shutdown /a"
    log(msg)
    if sys.platform == "win32":
        subprocess.run(["shutdown", "/s", "/t", str(DELAI_EXTINCTION_S), "/c", msg], creationflags=process.sans_fenetre())
