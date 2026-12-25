"""Moments forts de ma voiture à partir d'une trace de course : ce qu'on filme et comment.

Les événements de la course (dépassements, batailles, incidents…) viennent de la brique
`iretro.events`, seule à les détecter : ce module lit son document events.json et ne détecte rien
(étape 4 de la centralisation, conception du 20/12/2026). Il en fait des moments forts : il choisit
ceux qu'on filme, leur caméra et leurs ralentis, les regroupe en clips avec leur overlay, puis écrit
le fichier moments.json lu par la capture. Chaque moment renvoie à son événement (`event_id`).

Entrée : une trace (.jsonl ou .jsonl.gz, voir docs/format-trace.md) et ses événements (events.json,
docs/format-events.md) ; en ligne de commande, les événements sont calculés depuis la trace seule.
Sortie : un fichier JSON avec
  - « moments » : chaque événement détecté, horodaté en temps de session
    (SessionTime, celui que replay_search_session_time attend), avec un
    score de 0 à 100, une caméra suggérée et une phrase de description ;
  - « clips » : les moments regroupés en extraits, chacun avec son plan de caméras et ses
    ralentis éventuels ;
  - « race_camera_plan » : le plan de caméras de toute la course, filmée une seule fois (prise
    unique) ; les clips y sont découpés.

Modules : `document` (assemble moments.json), `moment` (d'un événement à un moment), `names` (noms
français de moments.json), `clips`, `gap_cameras` (caméra selon l'écart), `chain` (choc en chaîne), `overlays`, `pace` (l'approche avant une
bataille), `texts`, `settings`.

En ligne de commande : python -m iretro.highlights --help
"""
from __future__ import annotations

from .document import detect, filter_score
from .gap_cameras import GapCameras, race_camera_plan, smooth_plan
from .moment import AUTO_ROLE, CAMERA_BY_SITUATION, battle_role, event_of, moment_of
from .names import FILMED_KINDS, LABELS, MOMENT_DETAILS, MOMENT_TAGS, MOMENT_TYPES, MOMENT_VALUES
from .overlays import overlay
from .pace import closing_pace
from .settings import Settings
from .texts import summary

__all__ = ["AUTO_ROLE", "CAMERA_BY_SITUATION", "FILMED_KINDS", "GapCameras", "LABELS", "MOMENT_DETAILS",
           "MOMENT_TAGS", "MOMENT_TYPES", "MOMENT_VALUES", "Settings", "battle_role", "closing_pace", "detect", "event_of",
           "filter_score", "moment_of", "overlay", "race_camera_plan", "smooth_plan", "summary"]
