"""Installer et gérer la page web, sur le VPS (docs/acces-distance.md, installer/vps/install.sh).

    python -m iretro.remote.admin mot-de-passe       choisir le mot de passe (chaque appareil le retape une fois)
    python -m iretro.remote.admin jeton pc           le jeton du PC (à mettre dans ses réglages) ; relay : celui de l'ESP32
    python -m iretro.remote.admin appareils          qui est connecté
    python -m iretro.remote.admin retirer <id>       déconnecter un appareil (téléphone perdu)
    python -m iretro.remote.admin manque             ce qui n'est pas encore fait : mot-de-passe, jeton (pour l'installation)

Sur le VPS : « sudo iretro-web … » (installer/vps/iretro-web), sous l'utilisateur du service.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
import time
from pathlib import Path

from .access import MACHINES, Access, random_password


def _ask_password(access: Access) -> int:
    try:
        first = getpass.getpass("Mot de passe de la page (Entrée : en tirer un au hasard) : ")
        drawn = random_password() if not first else None
        if not drawn and first != getpass.getpass("Encore une fois : "):
            raise ValueError("Les deux ne sont pas pareils.")
        access.set_password(drawn or first)
    except (ValueError, EOFError) as e:
        print(str(e) or "Aucun mot de passe donné.", file=sys.stderr)
        return 1
    print(f"Mot de passe, montré une seule fois : {drawn}" if drawn else "Mot de passe enregistré.")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Gérer la page web privée, sur le VPS.")
    p.add_argument("--dossier", type=Path, default=Path("/var/lib/iretro"))
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("mot-de-passe")
    sub.add_parser("jeton").add_argument("role", choices=MACHINES)
    sub.add_parser("appareils")
    sub.add_parser("retirer").add_argument("id")
    sub.add_parser("manque")
    a = p.parse_args(argv)
    os.umask(0o077)
    a.dossier.mkdir(parents=True, exist_ok=True)
    access = Access(a.dossier)
    if a.action == "mot-de-passe":
        return _ask_password(access)
    if a.action == "jeton":
        print(access.add(a.role, {"pc": "PC fixe", "relay": "ESP32"}[a.role]))
        return 0
    if a.action == "retirer":
        print("Appareil déconnecté." if access.revoke(a.id) else "Aucun appareil avec cet identifiant.")
        return 0
    if a.action == "manque":
        print(*access.missing(), sep="\n")
        return 0
    for d in access.devices():
        print(f"{d['id']}  {d['name']:<28} vu le {time.strftime('%d/%m/%Y %H:%M', time.localtime(d['seen']))}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:          # Ctrl+C à la question : rien n'est changé
        print(file=sys.stderr)
        raise SystemExit(130) from None
