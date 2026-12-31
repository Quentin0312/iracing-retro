# Vidéo de la course entière (`course_entiere.json`)

`"format": "iretro.full-race"`, version courante **1.3**. Schéma : [schemas/full-race.schema.json](schemas/full-race.schema.json). Contrat : `iretro/formats/full_race.py`.

Écrit par la capture de la course entière (`iretro.course_entiere`, appelée par `retro`) dans `iRacingRetro/courses/<course>/`, et mis à jour par la compression (`iretro.compression`, qui fait pointer chaque morceau vers sa version HEVC). Lu par la reprise du lot (`lot`, `retro --reprendre`), le plan de montage (`plan_montage`) et l'extraction (`course_data`, qui le recopie dans `videos.course_entiere` de `course.json`).

**Prise unique** (décision du 20/12/2026) : la course est filmée une seule fois, avec le plan de caméras de toute la course (`race_camera_plan` de [moments.json](format-moments.md)), et les moments sont des passages de cette vidéo. Le montage et l'appli y découpent chaque clip (un ancien clip filmé à part ne sert que si la course entière n'a pas tout le passage) : `iretro.formats.passage(doc, début, fin)` donne le morceau qui contient le passage et le temps de session de sa première image (un passage à cheval sur deux morceaux est coupé à la fin du premier, ou pris dans le suivant s'il ne reste presque rien dans le premier) ; `segment_at(doc, instant)` donne le morceau d'un instant.

## Contenu

```json
{
  "format": "iretro.full-race", "version": "1.3",
  "fichier": "courses/rf_1600_oulton_park8/course_entiere-hevc.mp4",
  "debut_s": 2.871, "fin_s": 806.4,
  "camera": "Far Chase", "car_number": "10", "session_num": 2, "complete": true,
  "segments": [
    {"fichier": "courses/rf_1600_oulton_park8/course_entiere-hevc.mp4", "debut_s": 2.871, "fin_s": 806.4,
     "synchro": "coupe", "compresse": true}
  ],
  "camera_changes": [{"t": 4.49, "group": "Far Chase"}, {"t": 101.35, "group": "Chase"}],
  "sync_check": {"checked": 8, "found": 6, "median_offset_s": 0.004, "max_offset_s": -0.021},
  "time_jumps": [{"from_s": 332.305, "to_s": 334.268}]
}
```

- Chemins relatifs à la racine `iRacingRetro/`, avec des `/`.
- `debut_s` / `fin_s` : temps de session (horloge des données) de la première image et de la dernière (`debut_s` plus la durée de la vidéo ; à défaut, l'arrêt de la capture). La capture s'arrête 5 s après mon passage sous le damier (`[capture] marge_apres_damier_s`), ou 1,5 s après la fin du dernier moment fort s'il se termine plus tard, plus tôt si ma voiture quitte la piste entre-temps, et si j'abandonne, 5 s après son dernier arrêt au stand ou dès qu'elle disparaît pour de bon.
- `segments` : iRacing coupe parfois la capture en plusieurs fichiers (`course_entiere-02.mp4`…), qui se suivent sans trou. Le premier est daté par la synchro, les suivants par la durée de ceux d'avant (`null` si une durée est inconnue). `synchro` (premier morceau) : `coupe` (coupes de repère retrouvées : des allers-retours entre Chase et Chase reculée, faits pendant que ma voiture attend sur la grille), `changements` (pas de repère, daté par les changements de caméra du plan), `estimee` (aucune coupe retrouvée : ± 0,6 s). Jusqu'au 21/12/2026 le repère était cherché dès l'ouverture de la session, quand ma voiture n'est pas encore là et que toutes les caméras montrent la même vue : il n'était jamais trouvé, et la marge annoncée (± 0,3 s) était trop courte.
- `original_to_delete` (sur un morceau) : la compression fait d'abord pointer le morceau vers la version HEVC, puis supprime l'originale. Entre les deux, son chemin est noté ici ; coupée là, la compression suivante relit la copie en entier et finit la suppression (copie incomplète : le morceau pointe de nouveau vers l'originale). Avec `--garder-original`, l'originale est notée dans `original` et reste.
- `complete` : `false` si la capture a été coupée (essai court, simulateur perdu) : la course est à refilmer, et en prise unique aucun moment n'est monté.
- `camera_changes` : caméras réellement filmées, avec le temps de session de chaque changement (le premier : la caméra du début ; ceux d'avant le départ sont les coupes de repère). `null` quand une seule caméra a filmé toute la course (`camera`).
- `sync_check` : chaque changement de caméra est une coupe franche à un instant connu ; jusqu'à 8, répartis sur la course, sont cherchés dans la vidéo. `median_offset_s` et `max_offset_s` : écart entre l'instant où la coupe est vue et celui où on l'attendait (positif : l'image est en retard sur les données). Au-delà de 0,1 s, la capture le signale dans son journal.
- `time_jumps` : les trous du replay, `[]` presque toujours. Voir ci-dessous.

## Les trous du replay

Quand le jeu se fige pendant la course (1,5 à 2 s à chaque fois, trois fois dans la course du 30/12/2026 au Nordschleife), le replay n'a pas ces secondes. D'une image à la suivante, l'heure de session passe de `from_s` à `to_s`, et la vidéo continue. Après le premier trou, un instant de la course n'est donc plus à `t - debut_s` dans la vidéo, et l'écart grandit à chacun (5,5 s à la fin de cette course).

Une seule conversion, dans `iretro/formats/full_race.py`, que tout le monde emploie (montage, moments, bilan de la semaine, contrôle du son ; l'appli a la même dans `app/src/lib/player/playlist.ts`) :

- `video_time(t, debut_s, time_jumps)` : où est l'instant `t` dans un fichier dont la première image est à `debut_s`. Sans trou, `t - debut_s`.
- `tape_time(t, time_jumps)` et `session_time(…)` : l'horloge de la vidéo, sans les secondes qui manquent, et retour.

Les trous viennent de la [trace](format-trace.md) (`Trace.time_jumps`) : `ReplayFrameNum` avance d'une image tous les 1/60 s, l'heure de session aussi, sauf là. Leur durée est connue à l'image près, leur place à 0,13 s près (un relevé de la trace). La vidéo n'est datée qu'avec les trous de son manifeste : une course filmée avant la version 1.3 n'en a pas, et rien n'y change tant qu'elle n'est pas datée de nouveau.

## Versions

- **1.0** : `"version": 1`, sans champ `format`. Une seule caméra du début à la fin, seul le premier morceau daté. Se lit comme une 1.1 (`camera_changes` et `sync_check` à `null`).
- **1.1** : champ `format`, `camera_changes`, `sync_check`, début et fin de chaque morceau, `synchro` peut valoir `changements`.
- **1.2** : `original_to_delete` sur un morceau. Absent d'un fichier plus ancien : rien à supprimer.
- **1.3** : `time_jumps`. Un fichier plus ancien se lit avec `[]`.

Les clés d'origine restent en français jusqu'à la version 2.0 ; les nouvelles sont en anglais. Règles communes à tous les formats : [formats.md](formats.md).
