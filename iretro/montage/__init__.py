"""Montage : assemble les clips capturés en une vidéo de rétrospective.

Entrée : un plan de montage JSON (format décrit dans docs/format-montage.md)
qui liste les moments forts, le clip capturé pour chacun et les données de
course (position, tour, écarts) à afficher en overlay.

Étapes :
1. Pour chaque moment : découpe du clip, mise au format de sortie (par
   défaut la taille native des captures, sans recadrage ; 16:9 en option),
   images par seconde fixes, overlay incrusté, ralentis.
2. Assemblage des segments avec un fondu court entre chaque moment, et un
   chapitre par moment dans le fichier final.

Son : celui du clip (bruit moteur, spotter s'il est capturé). Pas de musique,
conformément à la spécification.

Prérequis : ffmpeg et ffprobe dans le PATH (ou --ffmpeg / IRETRO_FFMPEG).

Modules : `plan` (lecture et contrôle du plan), `overlay_ass`, `rendu` (segments, assemblage) ; ffmpeg
lui-même est dans `iretro.ffmpeg`.

En ligne de commande : python -m iretro.montage --help
"""
from __future__ import annotations

from .overlay_ass import generer_ass
from .plan import ErreurPlan, Moment, Plan, Ralenti, bornes_session, charger_plan, morceaux
from .rendu import atempo_chaine, monter

__all__ = ["ErreurPlan", "Moment", "Plan", "Ralenti", "atempo_chaine", "bornes_session", "charger_plan", "generer_ass",
           "monter", "morceaux"]
