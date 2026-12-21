"""Chargé au démarrage du Python embarqué dans l'appli installée (docs/installation.md).

Ce Python est isolé de la machine par son fichier ``python3XX._pth`` : il ignore toutes les
variables ``PYTHON*``. Deux d'entre elles servent pourtant au code, qui les pose pour ses
sous-processus (``iretro.lot`` lit leur sortie ligne à ligne, en UTF-8) :

- ``PYTHONIOENCODING`` : encodage des sorties standard ;
- ``PYTHONUNBUFFERED`` : sorties envoyées sans attendre.

On les applique ici, comme le ferait un Python ordinaire. Rien d'autre.
"""
from __future__ import annotations

import os
import sys


def apply(env, streams) -> None:
    """Applique PYTHONIOENCODING (« encodage[:erreurs] ») et PYTHONUNBUFFERED aux flux donnés."""
    spec = env.get("PYTHONIOENCODING") or ""
    encoding, _, errors = spec.partition(":")
    unbuffered = bool(env.get("PYTHONUNBUFFERED"))
    options = {}
    if encoding:
        options["encoding"] = encoding
    if errors:
        options["errors"] = errors
    if unbuffered:
        options["line_buffering"] = True
        options["write_through"] = True
    if not options:
        return
    for stream in streams:
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(**options)
        except (LookupError, ValueError, OSError):
            pass  # encodage inconnu ou flux fermé : on garde le comportement par défaut


if __name__ == "sitecustomize":  # chargé par le Python embarqué (pas par un test qui l'importe)
    apply(os.environ, [sys.stdout, sys.stderr])
