"""Fonctions partagées : connexion au SDK iRacing, dossiers, priorité du processus."""
import sys
import time
from pathlib import Path

from .config import REPO_DIR, config  # noqa: F401  (REPO_DIR réexporté)

# Tout ce que l'outil produit va dans un seul dossier, iRacingRetro, posé à
# côté du dossier du code :
#   workspace/iRacing/
#     iracing-retrospectives/   le code (ce dépôt)
#     iRacingRetro/
#       videos/              les rétrospectives finales, <nom du replay>.mp4
#       courses/<replay>/    données de travail d'une course (trace, moments, clips)
#       etat/                copie des ini d'iRacing pendant un traitement
#       diagnostics/         rapports des scripts de test (probe, arbre de l'appli)
#       demo/                démo du montage sans iRacing
#       logs/                enregistreur de secours
# Emplacement réglable : [dossiers] sorties dans config.toml (voir iretro/config.py).
DATA_DIR = config().sorties

# Dossier où la capture native d'iRacing dépose ses fichiers : l'outil les en
# retire aussitôt pour les ranger dans DATA_DIR. Réglable : [dossiers] videos_iracing.
IRACING_VIDEOS = config().videos_iracing


def data_dir(sub: str) -> Path:
    d = DATA_DIR / sub
    d.mkdir(parents=True, exist_ok=True)
    return d


def videos_dir() -> Path:
    """Le dossier des rétrospectives finales."""
    return data_dir("videos")


def arret_propre() -> None:
    """Le lot arrête une étape en cours (bouton Arrêter de la page Analyses) par CTRL+BREAK sous
    Windows : on en fait un KeyboardInterrupt, pour que les `finally` referment iRacing et remettent
    le son et l'écran de Quentin, au lieu d'une fin brutale (réaction par défaut de Windows)."""
    import signal
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, signal.default_int_handler)


def lower_priority() -> None:
    """Passe le processus en priorité « inférieure à la normale » sous Windows,
    pour ne jamais prendre de temps CPU au simulateur."""
    if sys.platform != "win32":
        return
    import ctypes
    BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
    handle = ctypes.windll.kernel32.GetCurrentProcess()
    ctypes.windll.kernel32.SetPriorityClass(handle, BELOW_NORMAL_PRIORITY_CLASS)


def connect(timeout_s: float = 0.0):
    """Ouvre la connexion au SDK. timeout_s=0 : un seul essai."""
    import irsdk
    ir = irsdk.IRSDK()
    deadline = time.time() + timeout_s
    while True:
        if ir.startup() and ir.is_connected:
            return ir
        if time.time() >= deadline:
            return None
        time.sleep(2)


def player_car(ir) -> dict:
    """Infos de ma voiture : index, numéro, nom."""
    from .compat import as_dict, as_list
    drv = as_dict(ir["DriverInfo"])
    idx = drv.get("DriverCarIdx")
    for d in as_list(drv.get("Drivers")):
        if isinstance(d, dict) and d.get("CarIdx") == idx:
            return {"car_idx": idx, "car_number": d.get("CarNumber"),
                    "car_number_raw": d.get("CarNumberRaw"), "name": d.get("UserName")}
    return {"car_idx": idx}


def camera_groups(ir) -> list:
    from .compat import as_dict, as_list
    cams = as_dict(ir["CameraInfo"])
    return [{"num": g.get("GroupNum"), "name": g.get("GroupName")}
            for g in as_list(cams.get("Groups")) if isinstance(g, dict)]


def camera_group_nums(ir) -> dict[str, int]:
    """Numéro de chaque groupe de caméras du replay, par nom en minuscules : ce qu'attend
    `cam_switch_num`. Les groupes permis se choisissent par `iretro.cameras`."""
    return {str(g["name"] or "").lower(): g["num"] for g in camera_groups(ir)}
