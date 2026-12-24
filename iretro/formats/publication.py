"""Ce que le PC publie sur la page web privée (`publication.json`, sur le VPS) : docs/acces-distance.md.

La liste des réponses et des fichiers servis, par leur empreinte, et des copies légères de Mes moments rangées
dans le stockage en ligne. Écrite par `iretro.remote.store`, préparée par `iretro.remote.publication`.
"""
from __future__ import annotations

from .core import Format

PUBLICATION = Format(name="iretro.publication", version="1.0", filename="publication.json", page="acces-distance.md")
