# Détection des moments forts

Module : `iretro/highlights.py`. Il lit une **trace** de course (les données du replay parcouru en accéléré) et les événements de ma course, `events.json`, écrits juste avant par la brique `iretro/events/` (seul endroit qui les détecte, voir `docs/format-events.md` ; étape 4 de la centralisation, 21/12/2026). Il ne détecte rien : il choisit parmi les événements les moments forts à filmer (tous sauf l'incident d'une voiture proche sans réaction de ma part, l'attaque et la défense probables d'un virage et le côte à côte), en fait la liste horodatée, puis les regroupe en **clips** : des passages découpés dans la course entière, filmée une seule fois avec un plan de caméras calculé ici pour toute la course (prise unique).

```
python -m iretro.highlights trace.jsonl.gz -o moments.json [--score-min 25]
python -m iretro.simulate course-simulee.jsonl.gz     # course simulée pour essayer sans iRacing
python -m pytest tests                                # tests sur courses simulées
```

## Trace en entrée

Fichier `.jsonl` ou `.jsonl.gz` écrit par le parcours du replay : format décrit dans [format-trace.md](format-trace.md) (lu par `iretro.formats.trace`). Le pas d'échantillonnage n'a pas besoin d'être régulier. Les tests passent avec un échantillon toutes les 0,1 à 1 s de course ; la lecture en x16 à 60 Hz donne environ 0,27 s.

## Ce qui est détecté

Les règles ci-dessous sont celles de la brique `iretro/events/` ; elle les précise avec ma réaction à l'incident d'un autre, l'événement cause et le verdict d'iRacing (règles 1 à 5 de la conception, détail dans [format-events.md](format-events.md)). Le montage filme chaque événement avec le type qu'elle lui donne : par exemple, un tête-à-queue noté « perte de contrôle » par iRacing est filmé comme un incident.

Toutes les règles portent sur la « distance parcourue » de chaque voiture (en tours depuis le départ), reconstruite à partir de `CarIdxLapDistPct`. Les écarts sont mesurés « au chrono » : le temps écoulé depuis que la voiture de devant est passée au même endroit.

| Type | Règle | Score de base | Caméra |
|---|---|---|---|
| `depart` | Passage de `SessionState` à « racing ». Toujours gardé. Places gagnées au premier tour en bonus | 90 | Selon l'écart |
| `depassement_gagne` / `depassement_perdu` | Changement d'ordre en piste avec une voiture du même tour, confirmé pendant 2 s. Exclu si l'une des deux voitures est au stand à moins de 5 s, ou si l'écart saute de plus de 3 s (voiture retirée). −20 si c'est sur une erreur adverse ou pendant mon incident | 80 / 70 | Selon l'écart (Chase si dépassé pendant mon incident). Un dépassement subi commence jusqu'à 12 s plus tôt, dès que la voiture revient à moins de 1,5 s, pour la voir arriver |
| `bataille` | Moins de 1 s d'écart avec la voiture juste devant ou juste derrière moi (ma voisine directe dans l'ordre de la course) pendant au moins 10 s (trous de 3 s tolérés) : une voiture deux places plus loin n'est jamais comptée, même à moins de 1 s, donc au plus deux batailles à la fois. Rôle attaque ou défense donné par ses moments (attaque ou défense probables dans un virage, quand l'analyse des virages existe) ; sinon pas de rôle (« Bataille avec »). Bonus durée, écart minimum, changements de position. Au-delà de 30 s, seuls les passages « roue dans roue » (moins de 0,35 s) vont dans les clips | 45 à 90 | Selon l'écart. Une bataille en défense commence, elle aussi, dès l'approche (au plus 12 s plus tôt) |
| `incident` | Ralentissement sous 60 % de ma vitesse habituelle à cet endroit du tour, ou sortie de piste, avec au moins 3 s perdues ou une vitesse tombée sous 25 %, **et un contact probable** (vocabulaire du 20/12 : incident = contact ou dégâts). Le moment commence à la **perte de contrôle** : dès que ma vitesse passe sous 90 % de la normale, jusqu'à 4 s avant le ralentissement franc. « Contact probable » se juge à cet instant (de 1 s avant à 0,3 s après) : une voiture à moins de 0,15 s de moi (presque collée), ou déjà à moins de 0,45 s qui passe à moins de 0,3 s avant mon ralentissement franc et part elle aussi au même moment (ou perd elle-même plus de 2 s). La recherche du début s'arrête à la fin de l'incident précédent et au stand. Une voiture qui me rattrape ou me passe pendant mon tête-à-queue n'est pas un contact : c'en est la conséquence (dépassement étiqueté `pendant_mon_incident`). Ralenti proposé | 75 + temps perdu | Chase |
| `sortie_piste` / `erreur` | Même chose sans contact : sortie de piste = roues dehors, erreur = temps perdu seul sur la piste. Une perte de contrôle seul, même longue (tête-à-queue, vitesse sous 25 %), reste une sortie de piste ou une erreur, avec l'étiquette `perte_de_controle` et le score d'un incident | 40 à 70 (75 + temps perdu si au moins 3 s perdues ou tête-à-queue) | Chase |
| `incident` (choc avec dégâts) | Incident, même court, après lequel la voiture garde moins de 93 % de son rythme habituel pendant 20 s (médiane) : roue tordue dans un pneu, suspension abîmée. Ralenti sur le choc. Un incident qui suit dans le tour et demi est marqué « suite du choc » (et reste un incident, même sans contact : c'est la roue abîmée qui lâche) | 80 + temps perdu, y compris après | Chase |
| `incident_evite` | Une voiture jusqu'à 3 s devant moi a un incident et je n'en ai pas, **et j'ai réagi** (je lève, je freine, je perds du temps à cet endroit). Sans réaction de ma part, ce n'est pas un incident pour moi : il reste dans events.json (`nearby_incident`) et n'est pas filmé. Si je la touche, c'est mon incident (ralenti) | 55 à 79 | Chase |
| `arrivee` | Seulement si une voiture franchit la ligne à moins de 1 s de moi. Ralenti sous 0,3 s | 85 à 100 | Selon l'écart |
| `sortie_stand` | Les arrêts aux stands sont exclus, sauf action à la sortie (spec) : une voiture du même tour reste à moins de 1 s de moi (au moins 1,5 s cumulées) dans les 30 s qui suivent mon retour en piste, ou un adversaire ressort de son arrêt à moins de 1 s de moi. Étiquettes `mon_arret` ou `sortie_adversaire`, `attaque` (il ressort devant) ou `defense` (il ressort derrière). `details.echange` : `gagne`, `perdu` ou rien (bataille sans échange). Places gagnées ou perdues par mon arrêt dans `details.places_arret`. Un dépassement déjà raconté par la sortie n'est pas répété | 50 à 90 | Selon l'écart, jamais la caméra Pit Lane |

Dernier tour : +15 et l'étiquette `dernier_tour` pour une bataille, un dépassement ou une erreur pendant le dernier tour. Les marqueurs d'incident du replay confirment un incident détecté (+5) ou en ajoutent un sur ma voiture. Le compteur d'incidents en direct, s'il existe, en ajoute aussi.

Le spotter (`CarLeftRight`) n'est pas utilisé : il vaut toujours 0 dans un replay.

## Sortie

`moments.json` : format décrit dans [format-moments.md](format-moments.md) (moments, clips, plan de caméras, overlay, arrêts aux stands).

Tous les temps sont en `SessionTime` de la session de course : c'est la valeur qu'attend `replay_search_session_time(session_num, ms)`. La caméra vise toujours ma voiture (`cam_switch_num(car_number, group_num, 0)`). Aucune caméra TV ni vue lointaine (TV, Blimp, Chopper, Scenic, Pit Lane), même en secours, décision du 19/12/2026. Cette règle, les rôles de caméra et leurs groupes iRacing vivent dans `iretro/cameras.py` (`is_forbidden`, `CAMERA_GROUPS`, `camera_group`), lu par la détection comme par la capture.

Caméra selon l'écart réel avec mes voisins, choisie par Quentin le 20/12/2026 après la vidéo d'Oulton Park 5 (`GapCameras` dans `highlights.py`, seuils dans `Settings`). Deux caméras stables d'iRacing qui suivent ma voiture :

| Situation, à chaque instant | Caméra (rôle, groupe iRacing) |
| --- | --- |
| Une voiture à moins de 0,5 s derrière moi (gardée jusqu'à 0,7 s), ou côte à côte (moins de 0,1 s devant) : défense, dépassement fait ou subi | **Chase reculée** (`chase_back`, Far Chase) |
| Tout le reste : attaque devant, personne derrière, voiture trop loin pour être vue | **Chase** (`chase`) |
| Incident, sortie de piste, erreur, incident évité, dépassé pendant mon incident | **Chase**, toujours |

On passe sur la Chase reculée 1 s avant que la voiture arrive. Aucun plan ne dure moins de 3 s : une Chase reculée trop brève est allongée, un autre plan trop court est fondu dans le précédent.

La Far Chase d'origine (15 m derrière, 8 m de haut) regarde vers le bas : la voiture qui suit n'y apparaît qu'à environ 0,1 s. Abaissée dans l'outil caméra d'iRacing (12 m derrière, 3 m de haut), elle la montre dès 0,3 s environ. Ce réglage est un jeu de caméras du circuit : il n'existe pour l'instant que pour Oulton Park (`Documents\iRacing\cameras\tracks\oulton\international\chase_reculee.cam`), rechargé par iRacing à chaque démarrage parce que `camera.ini` y pointe (`LastTrackSet`, chemin relatif obligatoire). Ailleurs, c'est la Far Chase d'origine.

Essayé et abandonné le 20/12 : une caméra lointaine (Gyro 50 m derrière, en téléobjectif) tremble et ne montre la voiture qui suit qu'à moins de 0,6 s ; une caméra qui regarde vers l'avant ne peut pas montrer une voiture à 1 s (40 m derrière moi, donc derrière elle). Jamais de vue tournée vers l'arrière (Rear Chase), qui déplacerait le sujet sur l'adversaire, ni de caméra roue.

Un clip réunit les moments qui se chevauchent ou se suivent à moins de 2 s. Son plan de caméras prend, à chaque instant, la règle du moment le mieux noté (caméra selon l'écart, ou Chase sur un incident) ; une bataille cède la place aux moments plus précis qu'elle contient (dépassement, incident). La caméra d'un moment (`camera` dans `moments.json`) est celle de son clip à son point fort.

**Prise unique** (décision du 20/12/2026) : la course est filmée une seule fois, et les clips sont des passages de cette vidéo. Son plan de caméras (`race_camera_plan`) suit la même règle sur toute la course : caméra selon l'écart hors des clips, plan du clip tel quel dans chaque clip (un moment découpé est donc filmé comme son clip l'aurait été). Un plan de moins de 3 s hors d'un clip est fondu dans son voisin.

`overlay` donne, pour l'habillage, ma position, le tour et les écarts au chrono avec les voitures juste devant et juste derrière (au classement, tours d'avance compris), environ une fois par seconde et à chaque changement de position.

## Réglages

Les seuils de détection sont dans `Settings` de `iretro/events/detection.py`, ceux des caméras et des clips dans `Settings` de `highlights.py` (qui reprend les premiers) (ceux des arrêts aux stands dans `StandSettings`, `iretro/stands.py`, accessibles par `Settings.stands`). Ils sont calés sur des courses simulées et devront être ajustés sur les premiers vrais replays.
