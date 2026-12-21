"""Filets de sécurité pour les réglages que l'outil change le temps d'un traitement.

Quand la chaîne modifie un réglage de Quentin (son d'iRacing, position de l'appli iRacing),
elle doit le remettre même si elle plante ou si le PC est coupé net :
- un gardien, processus détaché, attend la fin de la chaîne puis remet le réglage ;
- une entrée « RunOnce » de Windows le remet à la prochaine ouverture de session.

Chaque brique fournit un `main(argv)` qui comprend les arguments qu'elle donne ici.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

RUNONCE = r"Software\Microsoft\Windows\CurrentVersion\RunOnce"


def commande_python(module: str, args: list[str]) -> list[str]:
    """Commande qui lance `iretro.<module>.main(args)` sans fenêtre de console."""
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    racine = str(Path(__file__).resolve().parent.parent)
    code = (f"import sys; sys.path.insert(0, {racine!r}); "
            f"from iretro.{module} import main; main({args!r})")
    return [str(pythonw if pythonw.exists() else exe), "-c", code]


def _lanceur(nom: str) -> Path:
    from .common import DATA_DIR
    return DATA_DIR / "etat" / f"lanceur-{nom}.py"


def texte_lanceur(module: str, args: list[str]) -> str:
    racine = str(Path(__file__).resolve().parent.parent)
    return ("# Écrit par iretro.filet : relance la remise d'un réglage à l'ouverture de session.\n"
            f"import sys\nsys.path.insert(0, {racine!r})\n"
            f"from iretro.{module} import main\nmain({args!r})\n")


def runonce(nom: str, module: str, args: list[str], actif: bool) -> None:
    """Pose (actif) ou retire l'entrée RunOnce `nom`. Windows l'oublie après l'avoir lancée.
    Windows ignore sans rien dire une entrée de plus de 260 caractères : la commande ne
    porte donc que pythonw et un petit script lanceur rangé dans iRacingRetro/etat."""
    if sys.platform != "win32":
        return
    import winreg
    lanceur = _lanceur(nom)
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUNONCE) as k:
            if actif:
                lanceur.parent.mkdir(parents=True, exist_ok=True)
                lanceur.write_text(texte_lanceur(module, args), encoding="utf-8")
                exe = Path(sys.executable)
                pythonw = exe.with_name("pythonw.exe")
                winreg.SetValueEx(k, nom, 0, winreg.REG_SZ, subprocess.list2cmdline(
                    [str(pythonw if pythonw.exists() else exe), str(lanceur)]))
            else:
                try:
                    winreg.DeleteValue(k, nom)
                except FileNotFoundError:
                    pass
                lanceur.unlink(missing_ok=True)
    except OSError:
        pass


def lancer_gardien(module: str, args: list[str], say=print) -> None:
    """Lance `iretro.<module>.main(args + [pid de la chaîne])`, détaché."""
    if sys.platform != "win32":
        return
    flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
    try:
        subprocess.Popen(commande_python(module, [*args, str(os.getpid())]),
                         creationflags=flags, close_fds=True)
    except OSError as e:
        say(f"Gardien non lancé ({e}).")


def pid_vivant(pid: int) -> bool:
    """Le processus `pid` tourne-t-il encore ? Sous Windows on le demande au système (os.kill le
    tuerait) ; ailleurs, le signal 0 (utile au verrou du lot, lu aussi sous Linux)."""
    if pid <= 0:
        return False
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True
    import ctypes
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not h:
        return False
    try:
        return k32.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT
    finally:
        k32.CloseHandle(h)
