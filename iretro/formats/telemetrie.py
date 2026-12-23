"""Télémétrie de ma voiture : docs/format-telemetrie.md.

Écrits et relus par `iretro.telemetrie` (première version : clés en anglais,
règle des nouveaux formats) :
  courses/<course>/telemetrie.json.gz   TELEMETRY  voies tirées des .ibt (session de course)
  courses/<course>/pilotage.json        DRIVING    passages par virage, techniques

Versions : 1.0 = première version ; 1.1 = voies de mouvement et de roues (télémétrie), techniques
détectées (pilotage) ; pilotage 1.2 = une perte de contrôle restée sur la piste n'est plus un passage
propre ; télémétrie 1.2 = compteur de points d'incident (`incident_count`), absent d'un fichier plus ancien ; pilotage 1.3 = même contenu,
pour que le lot relise les .ibt des courses déjà analysées et y prenne ce compteur.
"""
from __future__ import annotations

from .core import Format


def _upgrade_driving(doc: dict) -> dict:
    doc.setdefault("techniques", None)      # 1.0 : pas encore détectées (à recalculer), pas « aucune »
    return doc


TELEMETRY = Format(name="iretro.telemetrie", version="1.2", filename="telemetrie.json.gz",
                   page="format-telemetrie.md#telemetriejsongz--les-voies-de-la-session-de-course", compact=True)
DRIVING = Format(name="iretro.pilotage", version="1.3", filename="pilotage.json",
                 page="format-telemetrie.md#pilotagejson--virage-par-virage", compact=True, upgrade=_upgrade_driving)
