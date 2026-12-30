"""Bilan de la semaine (`semaines/<clé>/semaine.json`) : docs/format-semaine.md.

Écrit et relu par `iretro.semaine`.

Versions : 1.1 = mes erreurs, sorties de piste et incidents placés sur la carte (`mistakes`), étiquettes
de la détection et esquive sur chaque dépassement (`tags`, `avoided_incident`). 2.0 = dépassements et
fautes lus dans events.json : types et étiquettes d'events.json (`kind` à la place de `type` dans
`mistakes`), `part_of`, `counted`, `my_reaction` ; `kind` sur les moments du montage. 2.1 = numéro et vidéos
de mon meilleur tour de chaque course (`best_lap_n`, `best_lap_videos`), durée entière d'un moment
(`full_duration_s`), qui départage le moment de la semaine. 2.2 = instant fort d'un
moment dans son fichier (`peak_video_s`). 2.3 = un passage par les stands n'est plus dans `passages`, et la
température de piste est la seule moyenne mesurée (mêmes champs ; la version fait recalculer les anciens
fichiers). 3.0 = les moments sont mes belles actions (`iretro.actions`), classées
par les places gagnées côte à côte et gardées (`places_won`), puis le temps côte à côte (`side_by_side_s`) ; plus de
`score`, `label`, `description` ni `full_duration_s`. 3.1 = un duel qui tourne mal juste après l'extrait n'est plus un moment, une
place prise en moins d'une seconde côte à côte ne compte plus (mêmes champs). 3.2 = une course gardée dans deux replays
n'est comptée qu'une fois (mêmes champs). Le fichier n'est qu'un cache : une 2.x n'est plus lue, elle se
recalcule (`semaine.a_jour`)."""
from __future__ import annotations

from .core import Format

SEMAINE = Format(name="iretro.semaine", version="3.2", filename="semaine.json", page="format-semaine.md",
                 compact=True, oldest_major=3)
