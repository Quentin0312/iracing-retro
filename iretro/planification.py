"""Déclenche le lot du soir chaque jour, avec le Planificateur de tâches de Windows.

La tâche lance `python -m iretro.lot` avec le Python qui programme la tâche (celui du serveur de
l'appli, ou de la commande ci-dessous), depuis le dossier qui contient le paquet `iretro` : rien ne
suppose un dépôt avec son `.venv` ou un script à lui, pour qu'une appli installée puisse programmer
la tâche elle-même. Elle tourne seulement quand ta session Windows est ouverte (et pas verrouillée) :
le lot a besoin de l'écran pour piloter l'application iRacing. Une fenêtre de console s'ouvre pendant le traitement ;
la fermer arrête le lot.

La tâche est décrite en XML (`schtasks /Create /XML`) : c'est la seule façon de lui donner son
dossier de travail, et sa commande n'est plus limitée à 261 caractères.

Usage :
  python -m iretro.planification installer --heure 23:30 --eteindre
  python -m iretro.planification etat
  python -m iretro.planification retirer
  python -m iretro.planification lancer      lance la tâche tout de suite (essai)
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

NOM_TACHE = r"iRacingRetro\Lot du soir"
TITRE_CONSOLE = "Lot du soir iRacing - ne pas fermer"
TASK_NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"


# ---------- fonctions pures (testées sans Windows) ----------
def verifier_heure(h: str) -> str:
    m = re.fullmatch(r"(\d{1,2})[:h](\d{2})", h.strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise ValueError(f"heure invalide : {h} (attendu HH:MM, ex. 23:30)")
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def console_python(executable: str | None = None) -> str:
    """Le Python qui lancera le lot : celui qui tourne, en version console. pythonw.exe n'a pas de
    console : le bouton Arrêter (CTRL+BREAK) ne l'atteindrait pas et chaque sous-processus en
    ouvrirait une ; on prend python.exe à côté."""
    exe = Path(executable or sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        return str(exe.parent / "python.exe")
    return str(exe)


def code_dir() -> Path:
    """Le dossier qui contient le paquet `iretro` : `python -m iretro.lot` doit partir de là."""
    return Path(__file__).resolve().parent.parent


def lot_command(options: list[str], executable: str | None = None) -> list[str]:
    """La commande du lot, la même pour la tâche de nuit et le bouton de la page Analyses."""
    return [console_python(executable), "-m", "iretro.lot", *options]


def _cmd_quote(arg: str) -> str:
    return f'"{arg}"' if (not arg or any(c in arg for c in ' \t&()^|<>"')) else arg


def task_action(options: list[str], executable: str | None = None) -> tuple[str, str]:
    """Programme et arguments de la tâche : cmd.exe donne son titre à la console (on voit ce qui
    tourne et qu'il ne faut pas la fermer), puis lance le lot."""
    lot = " ".join(_cmd_quote(a) for a in lot_command(options, executable))
    return "cmd.exe", f"/c title {TITRE_CONSOLE} & {lot}"


def task_xml(heure: str, options: list[str], *, user: str | None = None, workdir: Path | None = None,
             executable: str | None = None, today: date | None = None) -> str:
    """La définition de la tâche quotidienne, comme `schtasks /SC DAILY /IT /RL LIMITED` la faisait,
    avec en plus le dossier de travail."""
    def sub(parent, tag, text=None, **attrs):
        el = ET.SubElement(parent, f"{{{TASK_NS}}}{tag}", attrs)
        if text is not None:
            el.text = text
        return el

    ET.register_namespace("", TASK_NS)
    task = ET.Element(f"{{{TASK_NS}}}Task", {"version": "1.2"})
    sub(sub(task, "RegistrationInfo"), "Description",
        "Analyse de chaque nuit des courses iRacing (réglée dans la page Analyses de l'appli).")
    trig = sub(sub(task, "Triggers"), "CalendarTrigger")
    sub(trig, "StartBoundary", f"{(today or date.today()).isoformat()}T{verifier_heure(heure)}:00")
    sub(trig, "Enabled", "true")
    sub(sub(trig, "ScheduleByDay"), "DaysInterval", "1")
    principal = sub(sub(task, "Principals"), "Principal", id="Author")
    if user:
        sub(principal, "UserId", user)
    sub(principal, "LogonType", "InteractiveToken")   # seulement session ouverte : l'appli iRacing a besoin de l'écran
    sub(principal, "RunLevel", "LeastPrivilege")
    settings = sub(task, "Settings")
    # StartWhenAvailable reste à false : la tâche manquée partirait dès le réveil du PC, donc quand
    # Quentin s'installe pour courir (iRacing s'ouvrirait, puis le PC s'éteindrait). La nuit sautée est
    # dite dans l'historique (analyses_view.missed_nights) et la course reste dans « À analyser ».
    for tag, value in (("MultipleInstancesPolicy", "IgnoreNew"), ("DisallowStartIfOnBatteries", "true"),
                       ("StopIfGoingOnBatteries", "true"), ("AllowHardTerminate", "true"),
                       ("StartWhenAvailable", "false"), ("AllowStartOnDemand", "true"), ("Enabled", "true"),
                       ("ExecutionTimeLimit", "PT72H"), ("Priority", "7")):
        sub(settings, tag, value)
    exe = sub(sub(task, "Actions", Context="Author"), "Exec")
    command, arguments = task_action(options, executable)
    sub(exe, "Command", command)
    sub(exe, "Arguments", arguments)
    sub(exe, "WorkingDirectory", str(workdir or code_dir()))
    return ET.tostring(task, encoding="unicode", xml_declaration=False)


def commande_installer(xml_file: Path, nom: str = NOM_TACHE) -> list[str]:
    return ["schtasks", "/Create", "/TN", nom, "/XML", str(xml_file), "/F"]


def options_du_lot(reglages: dict) -> list[str]:
    """Options de `python -m iretro.lot` d'après les réglages de la page Analyses (shutdown : éteindre à la fin)."""
    return ["--eteindre"] if reglages.get("shutdown") else []


class PlanificationError(RuntimeError):
    """Le Planificateur de tâches a refusé la programmation."""


# ---------- Windows ----------
def current_user() -> str | None:
    user = os.environ.get("USERNAME")
    domain = os.environ.get("USERDOMAIN")
    return f"{domain}\\{user}" if user and domain else user


# Ce que le lot et ses étapes importent d'emblée : un Python sans eux échouerait chaque nuit.
MODULES_DU_LOT = ("irsdk", "yaml", "iretro.lot.main")


def verifier_python(executable: str | None = None) -> None:
    """Vérifie, avant de programmer la tâche, que son Python lance bien le lot (pas un Python du
    système sans les dépendances, par exemple). Lève PlanificationError sinon."""
    python = console_python(executable)
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        r = subprocess.run([python, "-c", "import " + ", ".join(MODULES_DU_LOT)], cwd=code_dir(),
                           capture_output=True, text=True, errors="replace", timeout=120, creationflags=flags)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise PlanificationError(f"Impossible de lancer {python} : {e}") from e
    if r.returncode != 0:
        derniere = (r.stderr.strip().splitlines() or ["erreur inconnue"])[-1]
        raise PlanificationError(f"Ce Python ne peut pas lancer l'analyse ({python}) : {derniere}. "
                                 f"Lancer l'appli ou la commande avec le Python du .venv (README, Installation).")


def installer(heure: str, options: list[str]) -> int:
    """Crée ou remplace la tâche quotidienne, après avoir vérifié son Python."""
    verifier_python()
    return register(NOM_TACHE, task_xml(heure, options, user=current_user()))


def register(nom: str, xml: str) -> int:
    """Crée ou remplace la tâche `nom`. Le XML passe par un fichier temporaire, en UTF-16 comme le
    Planificateur l'attend, supprimé aussitôt."""
    fd, chemin = tempfile.mkstemp(prefix="iretro-tache-", suffix=".xml")
    try:
        with os.fdopen(fd, "w", encoding="utf-16") as f:
            f.write('<?xml version="1.0" encoding="UTF-16"?>\n' + xml)
        return run_schtasks(commande_installer(Path(chemin), nom))
    finally:
        Path(chemin).unlink(missing_ok=True)


def appliquer(reglages: dict) -> None:
    """Programme ou retire la tâche de chaque nuit selon les réglages {nightly, time, shutdown}."""
    if sys.platform != "win32":
        raise PlanificationError("Le Planificateur de tâches n'existe que sous Windows.")
    if reglages["nightly"]:
        code = installer(reglages["time"], options_du_lot(reglages))
    else:
        code = run_schtasks(["schtasks", "/Delete", "/TN", NOM_TACHE, "/F"])
        code = 0 if code in (0, 1) else code   # 1 : la tâche n'existait pas, rien à retirer
    if code != 0:
        raise PlanificationError("Le Planificateur de tâches de Windows a refusé le réglage.")


def run_schtasks(args) -> int:
    r = subprocess.run(args, capture_output=True, text=True, errors="replace")
    out = (r.stdout + r.stderr).strip()
    if out:
        print(out)
    return r.returncode


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="action", required=True)
    i = sub.add_parser("installer", help="créer ou remplacer la tâche quotidienne")
    i.add_argument("--heure", default="23:30", help="HH:MM (défaut 23:30)")
    i.add_argument("--eteindre", action="store_true", help="éteindre le PC après le lot")
    i.add_argument("--sans-course-entiere", action="store_true")
    sub.add_parser("etat")
    sub.add_parser("retirer")
    sub.add_parser("lancer")
    a = p.parse_args(argv)
    if sys.platform != "win32":
        raise SystemExit("Le Planificateur de tâches n'existe que sous Windows.")
    if a.action == "installer":
        opts = (["--eteindre"] if a.eteindre else []) + (["--sans-course-entiere"] if a.sans_course_entiere else [])
        try:
            code = installer(a.heure, opts)
        except PlanificationError as e:
            raise SystemExit(str(e)) from e
        if code == 0:
            print(f"Lot du soir programmé chaque jour à {verifier_heure(a.heure)}"
                  + (", puis extinction du PC." if a.eteindre else "."))
        return code
    if a.action == "etat":
        return run_schtasks(["schtasks", "/Query", "/TN", NOM_TACHE, "/V", "/FO", "LIST"])
    if a.action == "retirer":
        return run_schtasks(["schtasks", "/Delete", "/TN", NOM_TACHE, "/F"])
    if a.action == "lancer":
        return run_schtasks(["schtasks", "/Run", "/TN", NOM_TACHE])


if __name__ == "__main__":
    sys.exit(main())
