# Trace d'un replay (`trace.jsonl.gz`)

`"format": "iretro.trace"`, version courante **1.1**. Schéma : [schemas/trace.schema.json](schemas/trace.schema.json) (une ligne = un objet). Contrat : `iretro/formats/trace.py`.

La trace est la donnée brute lue dans le replay, gardée pour toujours dans `iRacingRetro/courses/<course>/` : c'est la source de tout le reste (moments forts, `course.json`, positions, analyse). Une ligne JSON par enregistrement, chacune avec un champ `type`.

## Lignes

Fichier `.jsonl` ou `.jsonl.gz`, écrit par le parcours du replay (`iretro/scan_replay.py`) ; l'enregistreur de secours (`iretro/logger.py`) produit le même format.

- **Ligne d'en-tête** `{"type": "header", ...}` :
  - `format` et `version` (`"iretro.trace"`, `"1.1"`) ; une trace sans `version` est une 1.0, lue de la même façon ;
  - `iracing` (depuis 1.1) : version du simulateur qui a produit la trace, `{"version", "build", "sdk"}` (voir [format-course.md](format-course.md#version-diracing-et-lecture-tolérante)) ;
  - `available_vars` (depuis 1.1) : toutes les variables de télémétrie que ce simulateur donnait, pour voir après coup ce qu'une mise à jour d'iRacing a changé ;
  - `player.car_idx` : ma voiture (sinon `DriverInfo.DriverCarIdx`) ;
  - `session` : `SessionInfo`, `DriverInfo` (noms, numéros, voiture de sécurité exclue), `WeekendInfo` ;
  - `camera_groups` (facultatif) : `[{"num", "name"}]`, pour traduire les caméras suggérées en groupes qui existent vraiment ;
  - `incident_markers` (facultatif) : `[{"SessionTime", "CarIdx"}]`.
- **Lignes d'échantillon** `{"type": "s", ...}` :
  - obligatoires : `SessionTime`, `CarIdxLapDistPct`, `CarIdxTrackSurface`, `CarIdxOnPitRoad`, et `CarIdxLapCompleted` ou `CarIdxLap` ;
  - recommandés : `SessionNum` (seule la session de course est gardée), `SessionState` (départ et damier ; sinon déduits des distances) ;
  - facultatif : `PlayerCarMyIncidentCount` (seulement en direct, pas dans un replay).
- **Ligne de session finale** (facultative) `{"type": "session", "session": {...}}` : infos de session relues à la fin du parcours (résultats officiels `ResultsPositions`). Elles complètent celles de l'en-tête.
- **Variables facultatives** des échantillons, lues si le simulateur les donne : télémétrie de la voiture suivie par la caméra (`CamCarIdx`, `Speed`, `YawNorth`...) et conditions (`AirTemp`, `TrackTempCrew`...). Elles servent à `iretro/course_data.py` (tracé du circuit, conditions), pas à la détection.
- **Lignes d'incident** `{"type": "incident", "SessionTime": 130.8, "CarIdx": 9}` : marqueurs obtenus avec `replay_search(next_incident)`. `CarIdx` = `CamCarIdx` juste après le saut, ou `null` s'il n'est pas connu.

**Lecture tolérante** (`iretro.formats.read_raw`, aussi accessible par `trace.read_raw`) : une ligne illisible est sautée, une trace coupée net (PC éteint pendant l'écriture) est lue jusqu'à la coupure, un type de ligne ou un champ inconnu est ignoré, une valeur d'un type inattendu devient inconnue. Ce qui a été sauté est noté dans `header["read_issues"]` (`bad_lines`, `truncated`) puis dans `course.json` (`extraction.lecture_trace`).

Le pas d'échantillonnage n'a pas besoin d'être régulier (environ 0,27 s en lecture x16).

## Versions

- **1.0** : en-tête sans `format` ni `version`. Se lit comme une 1.1 : à la lecture, `iretro.formats.TRACE` complète le bloc `iracing` depuis les infos de session (`null` si inconnu), sans réécrire le fichier.
- **1.1** : `format`, `version`, bloc `iracing` et `available_vars` dans l'en-tête.

Une trace d'une version majeure plus récente que l'outil est refusée avec un message clair. Règles communes à tous les formats : [formats.md](formats.md).
