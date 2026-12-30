"""Données durables d'une course, indépendantes du replay.

Un replay devient illisible dès qu'iRacing met à jour le circuit ou la
voiture. Le soir même, ce module transforme ce que la chaîne a produit dans le
dossier de la course (la trace lue dans le replay, les moments forts, les
clips, la vidéo de la course entière, le replay archivé) en un jeu de données
documenté et versionné, base de la future application : bibliothèque de
clips, carte du circuit, analyse de performance.

Il ne touche ni à iRacing ni aux vidéos : il ne fait que lire et écrire des
fichiers de données, et peut être relancé à volonté (le résultat est le même).
Format : docs/format-course.md.

Fichiers écrits dans iRacingRetro/courses/<course>/ :
  course.json         le manifeste : métadonnées, résultats, tours et
                      secteurs de toutes les voitures, moments, clips, vidéos
  positions.json.gz   la position de toutes les voitures, échantillon par
                      échantillon (pour la carte et l'analyse)
  circuit.json        le tracé reconstitué du circuit, s'il a pu l'être
Et iRacingRetro/courses/index.json, la liste de toutes les courses.

Modules : `extraction` (lit le dossier, écrit les fichiers), `metadata`, `laps` (tours, secteurs, tour
propre), `moments` (moments, clips, vidéos), `index` (liste des courses), `paths` (chemins écrits).

En ligne de commande : python -m iretro.course_data --help
"""
from __future__ import annotations

from .extraction import INPUTS, build, extraire, is_up_to_date, join_parts
from .index import index_entry, load, thumbnail, update_index
from .laps import is_clean_lap
from .moments import clip_entries, merge_moments

__all__ = ["INPUTS", "build", "clip_entries", "extraire", "index_entry", "is_clean_lap", "is_up_to_date", "join_parts",
           "load", "merge_moments", "thumbnail", "update_index"]
