"""Mes moments préférés (`favorites.json`, à la racine de iRacingRetro/) : docs/format-favoris.md.

Écrit par le serveur local quand je pose ou retire une étoile sur la page « Mes moments »
(`iretro.moments_view`). C'est un choix de l'utilisateur, que rien ne sait recalculer : il ne vit pas
dans le dossier d'une course, refait à chaque analyse.
"""
from __future__ import annotations

from .core import Format

FAVORITES = Format(name="iretro.favorites", version="1.0", filename="favorites.json", page="format-favoris.md")
