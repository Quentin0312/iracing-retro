"""Télémétrie de ma voiture : docs/format-telemetrie.md.

Écrits et relus par `iretro.telemetrie` (première version : clés en anglais,
règle des nouveaux formats) :
  courses/<course>/telemetrie.json.gz   TELEMETRY  voies tirées des .ibt (session de course)
  courses/<course>/pilotage.json        DRIVING    passages par virage, meilleur contre pire

Versions : 1.0 = première version.
"""
from __future__ import annotations

from .core import Format

TELEMETRY = Format(name="iretro.telemetrie", version="1.0", filename="telemetrie.json.gz",
                   page="format-telemetrie.md#telemetriejsongz--les-voies-de-la-session-de-course", compact=True)
DRIVING = Format(name="iretro.pilotage", version="1.0", filename="pilotage.json",
                 page="format-telemetrie.md#pilotagejson--virage-par-virage", compact=True)
