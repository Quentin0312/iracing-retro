"""Réglages de l'analyse automatique : docs/format-analyses.md.

Écrit par le serveur local quand Quentin règle la page « Analyses » de l'appli, lu par lui et par
`iretro.planification` (qui programme la tâche Windows) :
  lot/analysis_settings.json   ANALYSIS_SETTINGS

Versions : 1.0 = première version (clés en anglais).
"""
from __future__ import annotations

from .core import Format

ANALYSIS_SETTINGS = Format(name="iretro.analysis-settings", version="1.1", filename="analysis_settings.json",
                           page="format-analyses.md")
