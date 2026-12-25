"""Installer et gérer la page web, sur le VPS (docs/acces-distance.md, installer/vps/install.sh).

    python -m iretro.remote.admin mot-de-passe       choisir le mot de passe (chaque appareil le retape une fois)
    python -m iretro.remote.admin jeton pc           le jeton du PC (à mettre dans ses réglages) ; relay : celui de l'ESP32
    python -m iretro.remote.admin appareils          qui est connecté
    python -m iretro.remote.admin retirer <id>       déconnecter un appareil (téléphone perdu)
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
import time
from pathlib import Path

from .access import MACHINES, Access


def _ask_password(access: Access) -> int:
    first = getpass.getpass("Mot de passe de la page : ")
    if first != getpass.getpass("Encore une fois : "):
        print("Les deux ne sont pas pareils.", file=sys.stderr)
        return 1
    try:
        access.set_password(first)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    print("Mot de passe enregistré.")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Gérer la page web privée, sur le VPS.")
    p.add_argument("--dossier", type=Path, default=Path("/var/lib/iretro"))
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("mot-de-passe")
    sub.add_parser("jeton").add_argument("role", choices=MACHINES)
    sub.add_parser("appareils")
    sub.add_parser("retirer").add_argument("id")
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
    for d in access.devices():
        print(f"{d['id']}  {d['name']:<28} vu le {time.strftime('%d/%m/%Y %H:%M', time.localtime(d['seen']))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
