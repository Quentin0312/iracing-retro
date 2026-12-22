"""Lance l'appli en une commande : le serveur des données et l'interface, puis ouvre le navigateur.

    python -m iretro.lancer             démarre (ou rouvre la page si c'est déjà démarré)
    python -m iretro.lancer --arreter   arrête les deux
    python -m iretro.lancer --etat      dit si c'est démarré

Les deux programmes tournent en arrière-plan, sans fenêtre console (la commande rend la main
aussitôt) ; leurs messages vont dans `iRacingRetro/logs/lanceur-*.log`. Les identifiants des
processus sont notés dans `iRacingRetro/etat/lanceur.json` : `--arreter` ne ferme que ce que
le lanceur a démarré. Tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

from .config import REPO_DIR, config

APP_DIR = REPO_DIR / "app"
APP_PORT = 5173            # fixé par app/vite.config.ts (strictPort)
ATTENTE_S = 60.0           # délai laissé aux deux programmes pour répondre
WINDOWS = sys.platform == "win32"
NO_WINDOW = 0x08000000
DETACHED = 0x00000008
NEW_GROUP = 0x00000200


class ErreurLancement(Exception):
    """Un message clair pour Quentin, affiché tel quel."""


def fichier_etat() -> Path:
    return config().sorties / "etat" / "lanceur.json"


def dossier_logs() -> Path:
    return config().sorties / "logs"


def port_pris(port: int) -> bool:
    """Vrai si un programme écoute sur ce port, en IPv4 ou en IPv6 : sous Windows, Vite (Node)
    écoute `localhost` sur ::1 seulement, invisible pour un test sur 127.0.0.1."""
    for famille, adresse in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(famille) as s:
                s.settimeout(0.5)
                if s.connect_ex((adresse, port)) == 0:
                    return True
        except OSError:  # pas d'IPv6 sur la machine
            pass
    return False


def serveur_iretro(port: int) -> bool:
    """Vrai si le programme sur ce port est déjà le serveur des données (lancé à part, à la main)."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/races", timeout=2) as r:
            return r.status == 200
    except (OSError, ValueError):
        return False


def vivant(pid: int) -> bool:
    if WINDOWS:
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True,
                           text=True, creationflags=NO_WINDOW)
        return f'"{pid}"' in r.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:  # un processus terminé mais pas encore récupéré par son parent (zombie) n'est plus vivant
        return Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return True


def lire_etat() -> dict | None:
    """Les processus notés au dernier démarrage, s'ils tournent encore ; sinon None (et le fichier est retiré)."""
    f = fichier_etat()
    try:
        etat = json.loads(f.read_text(encoding="utf-8"))
        pids = [etat["serveur"]["pid"], etat["appli"]["pid"]]
    except (OSError, ValueError, KeyError, TypeError):
        etat, pids = None, []
    if etat and any(vivant(p) for p in pids):
        return etat
    f.unlink(missing_ok=True)
    return None


def tuer_arbre(pid: int) -> None:
    """Ferme un processus et ses enfants (npm lance node, qui lance vite)."""
    if not vivant(pid):
        return
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)
        return
    try:
        os.killpg(pid, signal.SIGTERM)  # chaque programme est chef de son groupe (start_new_session)
    except (ProcessLookupError, PermissionError):
        return
    fin = time.monotonic() + 5
    while vivant(pid) and time.monotonic() < fin:
        time.sleep(0.1)
    if vivant(pid):
        try:
            os.killpg(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


def arreter() -> bool:
    """Arrête ce que le lanceur a démarré. Faux s'il n'y avait rien."""
    etat = lire_etat()
    if etat is None:
        return False
    for cle in ("appli", "serveur"):
        tuer_arbre(etat[cle]["pid"])
    fichier_etat().unlink(missing_ok=True)
    return True


def trouver_npm() -> str:
    npm = shutil.which("npm")
    if not npm:
        raise ErreurLancement("Node.js est introuvable (la commande `npm` manque). Installer Node 22 ou plus récent "
                              "depuis https://nodejs.org puis relancer.")
    return npm


def lancer_cache(cmd: list[str], cwd: Path, log: Path, env: dict | None = None) -> int:
    """Démarre un programme détaché, sans fenêtre ; sa sortie va dans `log`. Renvoie son pid."""
    log.parent.mkdir(parents=True, exist_ok=True)
    options: dict = {"creationflags": NO_WINDOW | DETACHED | NEW_GROUP} if WINDOWS else {"start_new_session": True}
    with open(log, "ab") as sortie:
        p = subprocess.Popen(cmd, cwd=cwd, env={**os.environ, **(env or {})}, stdin=subprocess.DEVNULL,
                             stdout=sortie, stderr=subprocess.STDOUT, **options)
    return p.pid


def attendre_ports(ports: list[int], pids: list[int], delai_s: float = ATTENTE_S) -> None:
    fin = time.monotonic() + delai_s
    while time.monotonic() < fin:
        if not all(vivant(p) for p in pids):
            raise ErreurLancement(f"Un des programmes s'est arrêté au démarrage. Voir les messages dans {dossier_logs()}.")
        if all(port_pris(p) for p in ports):
            return
        time.sleep(0.3)
    raise ErreurLancement(f"L'appli ne répond pas après {delai_s:.0f} s. Voir les messages dans {dossier_logs()}.")


def demarrer(ouvrir: bool = True) -> str:
    cfg = config()
    port_serveur = cfg.appli.port
    url = f"http://localhost:{APP_PORT}"
    if lire_etat() is not None:
        if ouvrir:
            webbrowser.open(url)
        return f"L'appli tourne déjà : {url}"
    for port, nom in ((port_serveur, "le serveur des données"), (APP_PORT, "l'interface")):
        if port_pris(port):
            if port == port_serveur and serveur_iretro(port):
                raise ErreurLancement(f"Le serveur des données tourne déjà à part (lancé à la main, port {port}). "
                                      "Fermer sa fenêtre, puis relancer.")
            conseil = ("Le fermer, ou changer le port serveur dans config.toml ([appli] port)." if port == port_serveur
                       else "Le fermer (souvent un ancien « npm run dev » resté ouvert), puis relancer.")
            raise ErreurLancement(f"Le port {port} (pour {nom}) est déjà utilisé par un autre programme. {conseil}")
    npm = trouver_npm()
    if not (APP_DIR / "node_modules").is_dir():
        logs = dossier_logs()
        logs.mkdir(parents=True, exist_ok=True)
        with open(logs / "lanceur-npm.log", "ab") as sortie:
            r = subprocess.run([npm, "ci"], cwd=APP_DIR, stdin=subprocess.DEVNULL, stdout=sortie,
                               stderr=subprocess.STDOUT, creationflags=NO_WINDOW if WINDOWS else 0)
        if r.returncode != 0:
            raise ErreurLancement(f"`npm ci` a échoué. Voir {logs / 'lanceur-npm.log'}.")
    logs = dossier_logs()
    pid_serveur = lancer_cache([sys.executable, "-u", "-m", "iretro.server", "--port", str(port_serveur)], REPO_DIR,
                               logs / "lanceur-serveur.log")
    pid_appli = lancer_cache([npm, "run", "dev"], APP_DIR, logs / "lanceur-appli.log",
                             {"IRETRO_PORT": str(port_serveur)})
    f = fichier_etat()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"serveur": {"pid": pid_serveur, "port": port_serveur},
                             "appli": {"pid": pid_appli, "port": APP_PORT}}), encoding="utf-8")
    try:
        attendre_ports([port_serveur, APP_PORT], [pid_serveur, pid_appli])
    except ErreurLancement:
        arreter()
        raise
    if ouvrir:
        webbrowser.open(url)
    arret = "arreter-appli.bat" if WINDOWS else "./lancer-appli.sh --arreter"
    return f"Appli démarrée : {url}  (pour l'arrêter : {arret})"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Lance le serveur des données et l'appli, puis ouvre le navigateur.")
    p.add_argument("--arreter", action="store_true", help="arrête le serveur et l'appli démarrés par ce lanceur")
    p.add_argument("--etat", action="store_true", help="dit si l'appli tourne")
    p.add_argument("--sans-navigateur", action="store_true", help="ne pas ouvrir le navigateur")
    a = p.parse_args(argv)
    try:
        if a.arreter:
            print("Appli arrêtée." if arreter() else "L'appli ne tournait pas.")
        elif a.etat:
            print("L'appli tourne." if lire_etat() else "L'appli est arrêtée.")
        else:
            print(demarrer(ouvrir=not a.sans_navigateur))
    except ErreurLancement as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
