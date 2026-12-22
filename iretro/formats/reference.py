"""Temps perdu par virage face à un pilote de référence : docs/format-reference.md.

Écrit par `iretro.reference`, pas encore affiché par l'appli :
  courses/<course>/reference_gap.json   REFERENCE_GAP
"""
from __future__ import annotations

from .core import Format

REFERENCE_GAP = Format(name="iretro.reference-gap", version="1.0", filename="reference_gap.json",
                       page="format-reference.md")
