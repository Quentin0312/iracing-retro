# Trace d'un replay (`trace.jsonl.gz`)

`"format": "iretro.trace"`, version courante **1.1**. Schéma : [schemas/trace.schema.json](schemas/trace.schema.json) (une ligne = un objet). Contrat : `iretro/formats/trace.py`.

La trace est la donnée brute lue dans le replay, gardée pour toujours dans `iRacingRetro/courses/<course>/` : c'est la source de tout le reste (moments forts, `course.json`, positions, analyse). Une ligne JSON par enregistrement, chacune avec un champ `type`.

## Lignes

Fichier `.jsonl` ou `.jsonl.gz`, écrit par le parcours du replay (`iretro/scan_replay.py`) ; l'enregistreur de secours (`iretro/logger.py`) produit le même format.

- **Ligne d'en-tête** `{"type": "header", ...}` :
  - `format` et `version` (`"iretro.trace"`, `"1.1"`) ; une trace sans `version` est une 1.0, lue de la même façon ;
  - `iracing` (depuis 1.1) : version du simulateur qui a produit la trace, `{"version", "build", "sdk"}` (voir [format-course.md](format-course.md#version-diracing-et-lecture-tolérante)) ;
  - `available_vars` (depuis 1.1) : toutes les variables de télémétrie que ce simulateur donnait, pour voir après coup ce qu'une mise à jour d'iRacing a changé ;
  - `player.car_idx` : ma voiture (sinon `DriverInfo.DriverCarIdx`) ; un autre pilote dans une trace récrite par `iretro/spectator.py`, où `DriverCarIdx` reste celui qui a enregistré le replay. Quand il n'y roule pas (spectateur, ou revenu dans sa course seulement pour la regarder), la trace se lit, mais ses lecteurs demandent quel pilote suivre (`trace.SpectatorReplay`) ;
  - `session` : `SessionInfo`, `DriverInfo` (noms, numéros, voiture de sécurité exclue), `WeekendInfo` ;
  - `camera_groups` (facultatif) : `[{"num", "name"}]`, pour traduire les caméras suggérées en groupes qui existent vraiment ;
  - `incident_markers` (facultatif) : `[{"SessionTime", "CarIdx"}]`.
- **Lignes d'échantillon** `{"type": "s", ...}` :
  - obligatoires : `SessionTime`, `CarIdxLapDistPct`, `CarIdxTrackSurface`, `CarIdxOnPitRoad`, et `CarIdxLapCompleted` ou `CarIdxLap` ;
  - recommandés : `SessionNum` (seule la session de course est gardée), `SessionState` (départ et damier ; sinon déduits des distances) ;
  - facultatif : `PlayerCarMyIncidentCount` (seulement en direct, pas dans un replay).
- **Ligne de session finale** (facultative) `{"type": "session", "session": {...}}` : infos de session relues à la fin du parcours (résultats officiels `ResultsPositions`). Elles complètent celles de l'en-tête.
- **Variables facultatives** des échantillons, lues si le simulateur les donne : mouvements de ma voiture (`Speed`, `YawNorth`..., les miens même quand la caméra suit un autre pilote), voiture suivie par la caméra (`CamCarIdx`) et conditions (`AirTemp`, `TrackTempCrew`...). Elles servent à `iretro/course_data.py` (tracé du circuit, conditions), pas à la détection.
- **Lignes d'incident** `{"type": "incident", "SessionTime": 130.8, "CarIdx": 9}` : marqueurs obtenus avec `replay_search(next_incident)`. `SessionTime` est l'instant de l'incident : celui où iRacing pose le replay, plus 5 s. Une même perte de contrôle peut en donner plusieurs, à 5 s d'écart. Vu sur dix courses le 22/12/2026 : surtout des contacts et des pertes de contrôle des autres voitures (environ 6 tours concernés sur 10), rarement une simple roue dehors, presque jamais les miens (1 tour sur 11) ; une trace lue avant cette date n'en a aucun (lecture défaillante). `CarIdx` = `CamCarIdx` juste après le saut, ou `null` s'il n'est pas connu. Au bout du replay, la recherche se pose sur la dernière image, la caméra encore sur la voiture d'avant : ce dernier marqueur (5 courses sur 5) est ignoré à la lecture.

**Lecture tolérante** (`iretro.formats.read_raw`, aussi accessible par `trace.read_raw`) : une ligne illisible est sautée, une trace coupée net (PC éteint pendant l'écriture) est lue jusqu'à la coupure, un type de ligne ou un champ inconnu est ignoré, une valeur d'un type inattendu devient inconnue. Ce qui a été sauté est noté dans `header["read_issues"]` (`bad_lines`, `truncated`) puis dans `course.json` (`extraction.lecture_trace`).

Le pas d'échantillonnage n'a pas besoin d'être régulier (environ 0,27 s en lecture x16).

## Ce qu'un replay donne (mesuré le 22/12/2026)

Lu dans iRacing sur 115 s de la course 9, caméra sur moi puis sur un autre pilote. La trace n'en garde aujourd'hui qu'une partie.

| | Autre voiture | Ma voiture |
|---|---|---|
| Position sur le tour | `CarIdxLapDistPct`, change à chaque image (60 par seconde), sans palier | pareil |
| Volant | `CarIdxSteer`, pas de 0,47° au centre, plus gros quand le volant tourne, environ 28 changements par seconde | `SteeringWheelAngle`, comme le `.ibt` |
| Rapport | `CarIdxGear` | `Gear`, comme le `.ibt` |
| Régime | `CarIdxRPM` est figé : inutilisable | `RPM`, comme le `.ibt` |
| Pédales | absentes | `Throttle` et `Brake`, comme le `.ibt` (pas de 1/255) |
| Vitesse, cap, glisse latérale | absents ; la vitesse se déduit de la position | `Speed`, `Yaw`, `VelocityX`, `VelocityY` |

- Caméra sur un autre pilote : `Speed`, `Throttle`, `Yaw` et les autres variables sans `CarIdx` restent celles de ma voiture.
- `LatAccel` et `LongAccel` sont fausses quand la lecture est accélérée.
- La lecture en x16 ne voit qu'une image sur 16 ; à 60 valeurs par seconde, il faut lire en x1 : c'est ce que fait le relevé pris pendant le filmage ([format-car-frames.md](format-car-frames.md)).
- `SessionTime` se décale par moments d'une à trois images (environ 3 % du temps en x1) : pour dater à l'image près, lire aussi `ReplayFrameNum`.
- Le jeu peut se figer pendant la course : le replay n'a pas ces secondes, et `SessionTime` saute alors que `ReplayFrameNum` avance d'une image. `Trace.time_jumps` donne ces trous (`trace.find_time_jumps`) : trois au Nordschleife le 30/12/2026 (1,96, 1,55 et 2,03 s), aucun dans les quinze courses d'avant, où l'écart entre les deux ne dépasse pas 0,08 s. Une vidéo ne les montre pas : [les trous du replay](format-course-entiere.md#les-trous-du-replay).
- En x1, aucune image n'a manqué sur 120 000 sans filmer. Pendant un filmage, 90 sur 59 000, par trous de 1 à 4 images, toutes dans la première seconde et demie d'une prise.

## Versions

- **1.0** : en-tête sans `format` ni `version`. Se lit comme une 1.1 : à la lecture, `iretro.formats.TRACE` complète le bloc `iracing` depuis les infos de session (`null` si inconnu), sans réécrire le fichier.
- **1.1** : `format`, `version`, bloc `iracing` et `available_vars` dans l'en-tête.

Une trace d'une version majeure plus récente que l'outil est refusée avec un message clair. Règles communes à tous les formats : [formats.md](formats.md).
