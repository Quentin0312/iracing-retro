"""Mise en forme des valeurs communes à tous les fichiers de données."""
from __future__ import annotations


def rounded(x, nd: int = 3) -> float | None:
    """Un nombre arrondi à `nd` décimales, None gardé tel quel."""
    return None if x is None else round(float(x), nd)
