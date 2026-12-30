"""Télémétrie de ma voiture : docs/format-telemetrie.md.

Écrits et relus par `iretro.telemetrie` (première version : clés en anglais,
règle des nouveaux formats) :
  courses/<course>/telemetrie.json.gz   TELEMETRY  voies tirées des .ibt (session de course)
  courses/<course>/pilotage.json        DRIVING    passages par virage, techniques

Versions : 1.0 = première version ; 1.1 = voies de mouvement et de roues (télémétrie), techniques
détectées (pilotage) ; pilotage 1.2 = une perte de contrôle restée sur la piste n'est plus un passage
propre ; télémétrie 1.2 = compteur de points d'incident (`incident_count`), absent d'un fichier plus ancien ; pilotage 1.3 = même contenu,
pour que le lot relise les .ibt des courses déjà analysées et y prenne ce compteur ;
télémétrie 1.3 = charge verticale, inclinaison, revêtement, et de quelle voiture il s'agit (`vehicle`) ; pilotage 1.4 = équilibre jugé par la
dérive de chaque essieu, repères de la voiture (`car`), budget d'adhérence (`grip`) ;
pilotage 1.5 = mes gestes habituels par virage (`corners[].usual`) ;
télémétrie 1.4 = hauteur de caisse aux quatre roues ; pilotage 1.6 = appui de chaque essieu, et si la course a montré sa limite ;
pilotage 1.7 = quand la piste change en pleine course, équilibre et freinages jugés à part dans chaque état (`car.source` : « part of the race ») ;
pilotage 1.8 = une course mouillée se juge sur elle-même seule et ne prête rien aux autres (`car.source` : « wet race ») ;
pilotage 1.9 = un passage où iRacing m'a compté un incident n'est plus propre ;
pilotage 1.10 = trail braking jugé depuis la pression la plus forte, et un vibreur ne recule plus le début du virage ;
télémétrie 1.5 = `throttle` est ma pédale, sans le coup de gaz que la voiture donne seule quand je rétrograde ; pilotage 1.11 = mêmes règles,
jugées sur elle.
"""
from __future__ import annotations

from .core import Format

# Les techniques de pilotage.json, par famille (`track`) : une famille = une ligne à l'écran.
BRAKE, THROTTLE, BALANCE = "brake", "throttle", "balance"

# Chaque type : sa famille et son nom affiché, seule source des noms.
TECHNIQUES = {
    "straight_braking": (BRAKE, "Freinage en ligne"),
    "trail_braking": (BRAKE, "Trail braking"),
    "corner_braking": (BRAKE, "Freinage en virage"),
    "light_braking": (BRAKE, "Petit freinage"),
    "clean_throttle": (THROTTLE, "Reprise franche"),
    "hesitant_throttle": (THROTTLE, "Reprise hésitante"),
    "lift": (THROTTLE, "Lever de pied"),
    "coasting": (THROTTLE, "Roue libre"),
    "understeer": (BALANCE, "Sous-virage"),
    "oversteer": (BALANCE, "Survirage"),
    "four_wheel_drift": (BALANCE, "Glisse des quatre roues"),
    "brake_release_rotation": (BALANCE, "Rotation au lâcher de frein"),
    "spin": (BALANCE, "Tête-à-queue"),
    "wheel_lock": (BALANCE, "Blocage de roue"),
    "partial_wheel_lock": (BALANCE, "Début de blocage"),
}


def _upgrade_driving(doc: dict) -> dict:
    doc.setdefault("techniques", None)      # 1.0 : pas encore détectées (à recalculer), pas « aucune »
    doc.setdefault("car", None)             # 1.4
    doc.setdefault("grip", None)
    for corner in doc.get("corners") or []:
        corner.setdefault("usual", None)    # 1.5
    measured = (doc["car"] or {}).get("measured") or {}
    if measured:
        measured.setdefault("aero_source", "grip")
    for axle in ("front", "rear"):          # 1.6 : jusque-là, le même appui pour les deux essieux, et la limite toujours en vue
        if axle in measured:
            measured[axle].setdefault("aero_per_ms2", measured["aero_per_ms2"])
            measured[axle].setdefault("limit_seen", True)
    return doc


TELEMETRY = Format(name="iretro.telemetrie", version="1.5", filename="telemetrie.json.gz",
                   page="format-telemetrie.md#telemetriejsongz--les-voies-de-la-session-de-course", compact=True)
DRIVING = Format(name="iretro.pilotage", version="1.11", filename="pilotage.json",
                 page="format-telemetrie.md#pilotagejson--virage-par-virage", compact=True, upgrade=_upgrade_driving)
