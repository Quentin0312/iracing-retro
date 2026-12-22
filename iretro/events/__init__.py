"""Événements de ma course : la seule brique qui les détecte, pour toute l'appli.

Dépassements faits et subis, batailles, erreurs, sorties de piste, incidents, incidents évités,
départ, arrivée serrée, sortie des stands ; et, à partir de positions.json, l'écart au chrono, la
pression et l'attaque ou défense probable de chaque tour. Les pages de l'appli et le montage
(`highlights`) lisent ces événements ; ils choisissent quoi montrer et comment le dire, ils ne
détectent rien eux-mêmes.

Sortie : `events.json` dans le dossier de la course (format iretro.events, docs/format-events.md).

Conception (20/12/2026) : https://claude.ai/artifact/UbvuokvqX7QCkfACwhi6RM. Étape 1 : les
détecteurs sont déplacés tels quels, sans changer le résultat. Étape 2, règle par règle : ma réaction
à l'incident d'un autre et l'événement cause (`reaction.py`, `detection.link_causes`), le verdict
d'iRacing qui qualifie mes fautes (`verdict.py`), l'attaque et la défense virage par virage et le
côte à côte, regroupés dans les batailles (`detection.detect_contested`), mes tours à l'air libre
(`laps.py`) ; les moments
forts filmés ne changent pas, seul events.json s'enrichit.

Usage : python -m iretro.events DOSSIER_DE_LA_COURSE

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

from .detection import (Detection, Event, Race, Settings, detect_events, find_race, gap_s, lap_of, neighbour_gaps,
                        physical_gap_s)
from .output import build, compute, document, for_moments, is_up_to_date

__all__ = ["Detection", "Event", "Race", "Settings", "build", "compute", "detect_events", "document", "find_race", "for_moments", "gap_s",
           "is_up_to_date", "lap_of", "neighbour_gaps", "physical_gap_s"]
