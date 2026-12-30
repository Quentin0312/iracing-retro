"""Un tour vu de près : la trajectoire d'une voiture, ce que son pilote y fait des pédales, ses rapports et ses techniques.

Le même calcul pour tous, d'où que viennent les voies (temps, position, vitesse, pédales, rapport) : ma télémétrie pour moi,
la lecture du replay pour un autre pilote. Deux tours calculés ici se superposent donc sur la carte, point par point. Rien
n'est jugé : on dit ce que le pilote fait, et où.

Le tour est donné tous les `STEP_M` mètres d'avancement (la position qu'iRacing donne sur le tour, la même pour tous), dans
le repère du circuit : x vers l'est et y vers le nord, en mètres depuis le point qu'iRacing donne comme celui du circuit
(`TrackLatitude`, `TrackLongitude`). Format : docs/format-tour.md.
"""
from __future__ import annotations

from .edges import measure_edges
from .lap import STEP_M, driven_lap
from .pedals import OFF_THROTTLE, THROTTLE, gears, phases
from .race import NoTelemetry, analyse_folder, is_up_to_date

__all__ = ["STEP_M", "driven_lap", "measure_edges", "phases", "gears", "THROTTLE", "OFF_THROTTLE", "NoTelemetry", "analyse_folder", "is_up_to_date"]
