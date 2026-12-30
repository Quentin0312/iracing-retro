"""Lance l'agent (`iretro.remote_pc.agent`) à l'allumage du PC, avant toute ouverture de session Windows.

    python -m iretro.remote_pc.boot installer     crée ou remplace la tâche (invite de commandes « administrateur »)
    python -m iretro.remote_pc.boot etat | lancer | arreter | retirer

Une tâche du Planificateur, déclenchée au démarrage, sous le compte de l'utilisateur sans son mot de passe
(« S4U », « Exécuter même si l'utilisateur n'est pas connecté »). Windows n'accepte ce déclencheur que d'un
administrateur ; l'agent, lui, tourne sans droits particuliers. Pas un service : rien à installer en plus, et
l'agent lit les réglages et les vidéos de l'utilisateur comme l'appli.

Rien ne crée cette tâche tout seul : c'est une commande à lancer, avec l'accord de Quentin.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from ..config import config
from ..planification import TASK_NS, PlanificationError, code_dir, console_python, current_user, register, run_schtasks
from .agent import configured, link_address

TASK_NAME = r"iRacingRetro\Allumage distant"      # aussi dans app/installer.nsh


def task_xml(user: str, sid: str, *, executable: str | None = None, workdir: Path | None = None) -> str:
    """ExecutionTimeLimit PT0S : sans limite (72 h par défaut). RestartOnFailure : relancé s'il plante.
    SecurityDescriptor : créée par un administrateur, la tâche resterait fermée à l'installateur de l'appli, qui
    n'en est pas un et doit l'arrêter le temps d'une mise à jour. Elle ne donne à l'utilisateur aucun droit de plus :
    elle tourne sous son compte, sans privilège."""
    return f"""<Task version="1.2" xmlns="{TASK_NS}">
  <RegistrationInfo>
    <Description>Accès à distance aux courses iRacing : relie ce PC au VPS.</Description>
    <SecurityDescriptor>D:(A;;FA;;;SY)(A;;FA;;;BA)(A;;FA;;;{escape(sid)})</SecurityDescriptor>
  </RegistrationInfo>
  <Triggers><BootTrigger><Enabled>true</Enabled></BootTrigger></Triggers>
  <Principals><Principal id="Author">
    <UserId>{escape(user)}</UserId><LogonType>S4U</LogonType><RunLevel>LeastPrivilege</RunLevel>
  </Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
    <RestartOnFailure><Interval>PT1M</Interval><Count>60</Count></RestartOnFailure>
  </Settings>
  <Actions Context="Author"><Exec>
    <Command>{escape(console_python(executable))}</Command>
    <Arguments>-m iretro.remote_pc.agent</Arguments>
    <WorkingDirectory>{escape(str(workdir or code_dir()))}</WorkingDirectory>
  </Exec></Actions>
</Task>"""


def parse_sid(csv_line: str) -> str:
    """« "PC\\nom","S-1-5-21-…" » (whoami /user /fo csv /nh) -> l'identifiant du compte."""
    found = re.search(r"S-1-[0-9-]+", csv_line)
    if not found:
        raise PlanificationError("Compte Windows inconnu.")
    return found[0]


def current_sid() -> str:
    return parse_sid(subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace").stdout)


def install() -> int:
    settings = config().reveil
    if not configured(settings):
        raise PlanificationError("Remplir d'abord [reveil] adresse et jeton dans config.toml.")
    link_address(settings.adresse)
    user = current_user()
    if not user:
        raise PlanificationError("Compte Windows inconnu.")
    return register(TASK_NAME, task_xml(user, current_sid()))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Lance l'accès à distance à l'allumage du PC.")
    p.add_argument("action", choices=["installer", "etat", "lancer", "arreter", "retirer"])
    action = p.parse_args(argv).action
    if sys.platform != "win32":
        raise SystemExit("Le Planificateur de tâches n'existe que sous Windows.")
    if action == "installer":
        try:
            code = install()
        except ValueError as e:                 # ErreurConfig
            raise SystemExit(str(e)) from e
        except PlanificationError as e:
            raise SystemExit(str(e)) from e
        if code != 0:
            print("Refusé par Windows : ouvrir l'invite de commandes en tant qu'administrateur.")
        return code
    options = {"etat": ["/Query", "/V", "/FO", "LIST"], "lancer": ["/Run"], "arreter": ["/End"], "retirer": ["/Delete", "/F"]}
    first, *rest = options[action]
    return run_schtasks(["schtasks", first, "/TN", TASK_NAME, *rest])


if __name__ == "__main__":
    raise SystemExit(main())
