"""Verdict d'iRacing tour par tour : docs/format-iracing-laps.md.

Écrit par `iretro.iracing_laps` à partir des résultats officiels d'iRacing
(service de données du site, `results/lap_data`), lu par l'extraction
(`iretro.course_data`) :
  courses/<course>/iracing_laps.json   IRACING_LAPS

Versions : 1.0 = première version (clés en anglais).
"""
from __future__ import annotations

from .core import Format

IRACING_LAPS = Format(name="iretro.iracing-laps", version="1.0", filename="iracing_laps.json",
                      page="format-iracing-laps.md")
