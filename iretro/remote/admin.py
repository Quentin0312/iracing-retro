"""Installer et gérer la page web, sur le VPS (docs/acces-distance.md, installer/vps/install.sh).

    python -m iretro.remote.admin mot-de-passe       choisir le mot de passe (chaque appareil le retape une fois)
    python -m iretro.remote.admin stockage           donner la clé du stockage en ligne, et l'essayer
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

from ..formats import read_json, write_json
from .access import MACHINES, Access
from .s3 import Bucket, StorageError

STORAGE = "storage.json"
FREE_GB = 9.5          # sous les 10 Go gratuits de Backblaze : l'envoi des copies s'arrête avant de coûter


def load_storage(folder: Path) -> tuple[Bucket | None, int | None]:
    """Le stockage en ligne et la place permise ; (None, None) tant qu'il n'est pas réglé."""
    doc = read_json(Path(folder) / STORAGE)
    if not doc:
        return None, None
    return (Bucket(doc["endpoint"], doc["bucket"], doc["key_id"], doc["key"], doc.get("region") or ""),
            int(float(doc.get("max_gb", FREE_GB)) * 1e9))


def try_storage(bucket: Bucket) -> None:
    """Dépose, relit et efface un petit fichier. StorageError si un des trois gestes est refusé."""
    key, data = "moments/essai.txt", os.urandom(16)
    bucket.put(key, data)
    if bucket.get(key) != data:
        raise StorageError("le fichier d'essai est revenu différent")
    bucket.delete(key)


def _ask_storage(folder: Path) -> int:
    endpoint = input("Endpoint du seau (ex. s3.eu-central-003.backblazeb2.com) : ").strip().rstrip("/")
    doc = {"endpoint": endpoint if "://" in endpoint else f"https://{endpoint}", "bucket": input("Nom du seau : ").strip(),
           "key_id": input("keyID : ").strip(), "key": getpass.getpass("applicationKey (ne s'affiche pas) : ").strip(), "max_gb": FREE_GB}
    try:
        try_storage(Bucket(doc["endpoint"], doc["bucket"], doc["key_id"], doc["key"]))
    except StorageError as e:
        print(f"Refusé, rien n'est enregistré : {e}", file=sys.stderr)
        return 1
    path = write_json(folder / STORAGE, doc)
    path.chmod(0o600)
    print("Stockage réglé et essayé. Il sert après : systemctl restart iretro-web")
    return 0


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
    sub.add_parser("stockage")
    sub.add_parser("jeton").add_argument("role", choices=MACHINES)
    sub.add_parser("appareils")
    sub.add_parser("retirer").add_argument("id")
    a = p.parse_args(argv)
    os.umask(0o077)
    a.dossier.mkdir(parents=True, exist_ok=True)
    access = Access(a.dossier)
    if a.action == "mot-de-passe":
        return _ask_password(access)
    if a.action == "stockage":
        return _ask_storage(a.dossier)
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
