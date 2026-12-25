"""Ce que le PC publie sur la page web privée (`publication.json`, sur le VPS) : docs/acces-distance.md.

La liste des réponses, des images et des fichiers servis, par leur empreinte. Écrite par `iretro.remote.store`,
préparée par `iretro.remote.publication`.
"""
from __future__ import annotations

from .core import Format

PUBLICATION = Format(name="iretro.publication", version="1.0", filename="publication.json", page="acces-distance.md")
