"""Filets de sécurité pour les réglages que l'outil change le temps d'un traitement.

Quand la chaîne modifie un réglage de Quentin (son d'iRacing, position de l'appli iRacing),
elle doit le remettre même si elle plante ou si le PC est coupé net :
- un gardien, processus détaché, attend la fin de la chaîne puis remet le réglage ;
- une entrée « RunOnce » de Windows le remet à la prochaine ouverture de session.

Chaque brique fournit un `main(argv)` qui comprend les arguments qu'elle donne ici.

Un gardien, comme le lot lancé à la main, doit survivre à celui qui le lance : `demarrer_detache`
le fait naître hors de son arbre de processus (WMI), car un outil qui range ses processus dans un
« job » Windows, ou qui tue tout leur arbre en se fermant, tue aussi ceux d'un autre groupe
(lot du 21/12 arrêté net en pleine capture à la fin de la session qui l'avait lancé).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

RUNONCE = r"Software\Microsoft\Windows\CurrentVersion\RunOnce"
DETACHED = 0x00000008        # DETACHED_PROCESS : sans console (pythonw)
NEW_GROUP = 0x00000200       # CREATE_NEW_PROCESS_GROUP
NO_WINDOW = 0x08000000       # CREATE_NO_WINDOW : console cachée
BREAKAWAY = 0x01000000       # CREATE_BREAKAWAY_FROM_JOB : hors du job de l'appelant, s'il le permet
DELAI_WMI_S = 60.0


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


def lire_runonce(nom: str) -> str | None:
    """La commande de l'entrée RunOnce `nom`, None s'il n'y en a pas (ou hors Windows)."""
    if sys.platform != "win32":
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUNONCE) as k:
            return str(winreg.QueryValueEx(k, nom)[0])
    except OSError:
        return None


def script_runonce(commande: str) -> Path | None:
    """Le script lanceur qu'une entrée RunOnce de l'outil exécute (`pythonw "…/lanceur-X.py"`)."""
    import re
    morceaux = [a or b for a, b in re.findall(r'"([^"]*)"|(\S+)', commande or "")]
    return Path(morceaux[-1]) if len(morceaux) >= 2 and morceaux[-1].lower().endswith(".py") else None


def reparer_runonce(nom: str, module: str, args: list[str], besoin: bool, lire=lire_runonce,
                    poser=runonce) -> str | None:
    """Entrée RunOnce laissée par une chaîne tuée net : si son script lanceur a disparu (données
    remises à zéro, autre dossier de sorties), Windows lancerait à l'ouverture de session un
    script absent. Elle est reposée si un réglage reste à remettre (`besoin`), retirée sinon ;
    s'il manque l'entrée alors qu'un réglage reste à remettre, elle est posée (PC coupé net
    ensuite). Renvoie ce qui a été fait (« posée », « réparée », « retirée ») ou None."""
    valeur = lire(nom)
    if valeur is None:
        if besoin:
            poser(nom, module, args, True)
            return "posée"
        return None
    script = script_runonce(valeur)
    if script is not None and script.exists():
        return None
    poser(nom, module, args, besoin)
    return "réparée" if besoin else "retirée"


# PowerShell crée le processus par WMI (Win32_Process.Create) : son parent est le service WMI, il
# n'appartient ni au job ni à l'arbre de l'appelant. Fenêtre cachée (ShowWindow = 0) : une
# console, s'il en faut une, existe mais ne s'affiche pas. WMI ne transmet pas l'environnement de
# l'appelant : il est redonné en entier (EnvironmentVariables), pour que les réglages IRETRO_*
# d'un essai valent aussi pour le processus lancé. Commande, dossier et environnement passés par
# l'environnement de PowerShell : aucun guillemet à échapper.
SCRIPT_WMI = (
    "$e = [string[]](ConvertFrom-Json -InputObject $env:IRETRO_DETACHE_ENV); "
    "$si = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly "
    "-Property @{ShowWindow=[uint16]0; EnvironmentVariables=$e}; "
    "$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments "
    "@{CommandLine=$env:IRETRO_DETACHE_CMD; CurrentDirectory=$env:IRETRO_DETACHE_DIR; "
    "ProcessStartupInformation=$si}; "
    "Write-Output \"$($r.ReturnValue) $($r.ProcessId)\"")
VARIABLES_WMI = ("IRETRO_DETACHE_CMD", "IRETRO_DETACHE_DIR", "IRETRO_DETACHE_ENV")


def environnement_wmi(env: dict[str, str]) -> list[str]:
    """L'environnement à redonner au processus lancé par WMI : « NOM=valeur », sans les variables
    qui ne servent qu'à PowerShell."""
    return [f"{k}={v}" for k, v in env.items() if k.upper() not in VARIABLES_WMI and "=" not in k and k]


def commande_wmi() -> list[str]:
    return ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", SCRIPT_WMI]


def lire_reponse_wmi(texte: str) -> int | None:
    """« 0 1234 » (code de Win32_Process.Create, pid) -> 1234 ; None si la création a échoué."""
    for ligne in reversed((texte or "").strip().splitlines()):
        morceaux = ligne.split()
        if len(morceaux) == 2 and all(m.isdigit() for m in morceaux):
            return int(morceaux[1]) if morceaux[0] == "0" and int(morceaux[1]) > 0 else None
    return None


def demarrer_detache(cmd: list[str], cwd: Path | None = None, console: bool = False, say=print,
                     run=subprocess.run, popen=subprocess.Popen) -> int | None:
    """Démarre `cmd` pour qu'il survive à l'appelant (et à l'outil qui l'a lancé), sans fenêtre.
    console : il lui faut une console (cachée), que ses sous-processus partageront (le lot) ;
    sinon aucune (pythonw, gardien). Renvoie son pid, None s'il n'a pas pu démarrer.
    Windows : par WMI d'abord ; à défaut, détaché du job de l'appelant s'il le permet, puis
    simplement détaché. Ailleurs : nouvelle session (rien n'est piloté hors Windows)."""
    cwd = Path(cwd) if cwd else Path.cwd()
    if sys.platform != "win32":
        p = popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                  stderr=subprocess.DEVNULL, start_new_session=True)
        return p.pid
    env = {**os.environ, "IRETRO_DETACHE_CMD": subprocess.list2cmdline(cmd), "IRETRO_DETACHE_DIR": str(cwd),
           "IRETRO_DETACHE_ENV": json.dumps(environnement_wmi(dict(os.environ)))}
    try:
        r = run(commande_wmi(), env=env, capture_output=True, text=True, errors="replace", timeout=DELAI_WMI_S,
                stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        pid = lire_reponse_wmi(r.stdout)
        if pid is not None:
            return pid
        say(f"Démarrage par WMI refusé ({(r.stdout + r.stderr).strip()[-200:]}), démarrage détaché.")
    except (OSError, subprocess.TimeoutExpired) as e:
        say(f"Démarrage par WMI impossible ({e}), démarrage détaché.")
    base = NEW_GROUP | (NO_WINDOW if console else DETACHED)
    for flags in (base | BREAKAWAY, base):          # le job peut refuser qu'on en sorte
        try:
            return popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=flags, close_fds=True).pid
        except OSError as e:
            erreur = e
    say(f"Démarrage impossible ({erreur}).")
    return None


def lancer_gardien(module: str, args: list[str], say=print) -> None:
    """Lance `iretro.<module>.main(args + [pid de la chaîne])`, détaché : il survit à la chaîne
    même tuée avec tout son arbre de processus (arrêt net du lot, fin de la session qui l'a lancé)."""
    if sys.platform != "win32":
        return
    if demarrer_detache(commande_python(module, [*args, str(os.getpid())]), say=lambda m: None) is None:
        say("Gardien non lancé.")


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
