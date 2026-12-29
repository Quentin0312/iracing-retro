# Moments forts : ce que le montage filme

Module : `iretro/highlights/`. Il lit une **trace** de course (les données du replay parcouru en accéléré) et les événements de ma course, `events.json`, écrits juste avant par la brique `iretro/events/` (seul endroit qui les détecte, voir `docs/format-events.md` ; étape 4 de la centralisation, 21/12/2026). Il ne détecte rien : il choisit parmi les événements les moments forts à filmer (tous sauf l'incident d'une voiture proche sans réaction de ma part, l'attaque et la défense probables d'un virage et le côte à côte), en fait la liste horodatée, puis les regroupe en **clips** : des passages découpés dans la course entière, filmée une seule fois avec un plan de caméras calculé ici pour toute la course (prise unique).

```
python -m iretro.highlights trace.jsonl.gz -o moments.json [--score-min 25]
python -m iretro.simulate course-simulee.jsonl.gz     # course simulée pour essayer sans iRacing
python -m pytest tests                                # tests sur courses simulées
```

## Trace en entrée

Fichier `.jsonl` ou `.jsonl.gz` écrit par le parcours du replay : format décrit dans [format-trace.md](format-trace.md) (lu par `iretro.formats.trace`). Le pas d'échantillonnage n'a pas besoin d'être régulier. Les tests passent avec un échantillon toutes les 0,1 à 1 s de course ; la lecture en x16 à 60 Hz donne environ 0,27 s.

Le spotter (`CarLeftRight`) n'est pas utilisé : il vaut toujours 0 dans un replay.

## Ce qui est filmé

Les règles de détection (définition de chaque événement, seuils exacts, données sources) ne sont plus décrites ici : elles sont dans le [tableau des événements détectés](https://claude.ai/artifact/Txea6JJMyAhQ2ECirP4KMo), qui fait référence, et dans [format-events.md](format-events.md) ; le code est `iretro/events/`. Le montage filme chaque événement avec le type qu'elle lui donne (un tête-à-queue est un incident, par exemple) et sous son nom français de `moments.json` (`highlights.MOMENT_TYPES`). Une bataille n'a pas de rôle global : ce sont ses moments (attaque, défense, côte à côte) qui le disent, dans events.json.

Ce que le montage ajoute à chaque type :

| Type (`moments.json`) | Score de base (détection) | Caméra | Montage |
|---|---|---|---|
| `depart` | 90, plus les places gagnées au premier tour | Selon l'écart | Toujours gardé |
| `depassement_gagne` / `depassement_perdu` | 80 / 70, −20 sur une voiture en perdition ou pendant mon incident | Selon l'écart (celle de mon incident si dépassé pendant lui) | Un dépassement subi commence jusqu'à 12 s plus tôt, dès que la voiture revient à moins de 1,5 s, pour la voir arriver |
| `bataille` | 45 à 90 (durée, écart minimum, changements de position) | Selon l'écart | Au-delà de 30 s, seuls les passages « roue dans roue » (moins de 0,35 s) vont dans les clips ; une bataille en défense commence dès l'approche |
| `incident` | 75 + temps perdu (80 + temps perdu, y compris après, pour un choc avec dégâts) | Chase ; Chase reculée sur un contact avec une voiture | Ralenti seulement sur un choc avec dégâts contre un mur ou un obstacle ; un contact avec une voiture reste en temps réel |
| `sortie_piste` / `erreur` | 40 à 70 (75 + temps perdu au-delà de 3 s perdues) | Chase | |
| `incident_evite` | 55 à 79 | Chase | Pas filmé sans réaction de ma part (`nearby_incident`) |
| `arrivee` | 85 à 100 | Selon l'écart | Temps réel |
| `sortie_stand` | 50 à 90 | Selon l'écart, jamais la caméra Pit Lane | Un dépassement déjà raconté par la sortie n'est pas répété |

Dernier tour : +15 et l'étiquette `dernier_tour` pour une bataille, un dépassement fait ou subi, une erreur, une sortie de piste ou un incident pendant le dernier tour.

## Sortie

`moments.json` : format décrit dans [format-moments.md](format-moments.md) (moments, clips, plan de caméras, overlay, arrêts aux stands).

Tous les temps sont en `SessionTime` de la session de course : c'est la valeur qu'attend `replay_search_session_time(session_num, ms)`. La caméra vise toujours ma voiture (`cam_switch_num(car_number, group_num, 0)`). Aucune caméra TV ni vue lointaine (TV, Blimp, Chopper, Scenic, Pit Lane), même en secours, décision du 19/12/2026 ; seule exception, la Chopper sur un choc en chaîne (25/12/2026, plus bas). Cette règle, les rôles de caméra et leurs groupes iRacing vivent dans `iretro/cameras.py` (`is_forbidden`, `CAMERA_GROUPS`, `camera_group`), lu par la détection comme par la capture.

Caméra selon l'écart réel avec mes voisins, choisie par Quentin le 20/12/2026 après la vidéo d'Oulton Park 5 (`GapCameras` dans `highlights/`, seuils dans `Settings`). Deux caméras stables d'iRacing qui suivent ma voiture :

| Situation, à chaque instant | Caméra (rôle, groupe iRacing) |
| --- | --- |
| Une voiture à moins de 0,5 s derrière moi (gardée jusqu'à 0,7 s), ou côte à côte (moins de 0,1 s devant) : défense, dépassement fait ou subi | **Chase reculée** (`chase_back`, Far Chase) |
| Tout le reste : attaque devant, personne derrière, voiture trop loin pour être vue | **Chase** (`chase`) |
| Contact avec une autre voiture, et dépassé pendant ce contact | **Chase reculée**, avant, pendant et après le choc |
| Choc en chaîne : une voiture en pousse une autre contre la mienne | **Vue d'hélicoptère** (`above`, Chopper), et nulle part ailleurs |
| Perte de contrôle seul, sortie de piste, erreur, incident évité, dépassé pendant une faute sans contact | **Chase**, toujours |
| Incident noté par iRacing sans que je ralentisse (souvent un contact léger) | Selon l'écart |

Contact (décision de Quentin du 25/12/2026) : dans la course du 24/12, la vidéo passait en Chase 1,3 s avant qu'on le percute par l'arrière, et l'on ne voyait pas qui poussait qui. La Chase reculée tient donc du début du moment (6 s avant que je perde ma vitesse) jusqu'à 3 s après cet instant au moins (`contact_hold_s`), même si une faute mieux notée suit de près ; ensuite, la règle du moment le mieux noté reprend.

Choc en chaîne (décision de Quentin du 25/12/2026, après trois essais filmés sur l'accident du 24/12) : en Chase reculée, on voit la voiture qui me percute, mais pas celle qui la pousse ; en Rear Chase, la première cache la seconde ; en Chopper, on voit les trois du début à la fin, ma voiture restant petite. Un contact est en chaîne quand une troisième voiture arrive à moins de 5 m (`chain_push_m`) derrière celle qui me touche, elle-même derrière moi, entre le début du moment et l'instant où je perds ma vitesse (`highlights/chain.py`). La trace ne dit pas si deux voitures sont l'une derrière l'autre ou côte à côte : une troisième voiture à côté de celle qui me touche compte donc aussi. Le moment commence au plus tard 3 s avant la poussée (`chain_lead_s`). Sans groupe Chopper dans le replay : Chase reculée. Sur les 15 courses gardées, seul l'accident du 24/12 est concerné.

On passe sur la Chase reculée 1 s avant que la voiture arrive. Aucun plan ne dure moins de 3 s : une Chase reculée trop brève est allongée, un autre plan trop court est fondu dans le précédent.

La Far Chase d'origine (15 m derrière, 8 m de haut) regarde vers le bas : la voiture qui suit n'y apparaît qu'à environ 0,1 s. Abaissée dans l'outil caméra d'iRacing (12 m derrière, 3 m de haut), elle la montre dès 0,3 s environ. Ce réglage est un jeu de caméras du circuit : il n'existe pour l'instant que pour Oulton Park (`Documents\iRacing\cameras\tracks\oulton\international\chase_reculee.cam`), rechargé par iRacing à chaque démarrage parce que `camera.ini` y pointe (`LastTrackSet`, chemin relatif obligatoire). Ailleurs, c'est la Far Chase d'origine.

Essayé et abandonné le 20/12 : une caméra lointaine (Gyro 50 m derrière, en téléobjectif) tremble et ne montre la voiture qui suit qu'à moins de 0,6 s ; une caméra qui regarde vers l'avant ne peut pas montrer une voiture à 1 s (40 m derrière moi, donc derrière elle). Jamais de vue tournée vers l'arrière (Rear Chase), qui déplacerait le sujet sur l'adversaire, ni de caméra roue.

Un clip réunit les moments qui se chevauchent ou se suivent à moins de 2 s. Son plan de caméras prend, à chaque instant, la règle du moment le mieux noté (tableau ci-dessus ; un contact passe avant tous) ; une bataille cède la place aux moments plus précis qu'elle contient (dépassement, incident). La caméra d'un moment (`camera` dans `moments.json`) est celle de son clip à son point fort.

**Prise unique** (décision du 20/12/2026) : la course est filmée une seule fois, et les clips sont des passages de cette vidéo. Son plan de caméras (`race_camera_plan`) suit la même règle sur toute la course : caméra selon l'écart hors des clips, plan du clip tel quel dans chaque clip (un moment découpé est donc filmé comme son clip l'aurait été). Un plan de moins de 3 s hors d'un clip est fondu dans son voisin.

`overlay` donne, pour l'habillage, ma position, le tour et les écarts au chrono avec les voitures juste devant et juste derrière (au classement, tours d'avance compris), environ une fois par seconde et à chaque changement de position. Jusqu'au feu vert, la place est celle de la grille. Une place perdue puis reprise en moins de 3 s (ou gagnée puis reperdue) ne se montre pas : deux voitures collées se l'échangent d'une image à l'autre, et l'habillage clignotait. Mes voisins et leurs écarts attendent alors avec elle. Une place qui continue de descendre, dans un accident, se montre aussitôt.

## Réglages

Les seuils de détection sont dans `Settings` de `iretro/events/settings.py` (ceux des arrêts aux stands dans `StandSettings`, `iretro/stands.py`, accessibles par `Settings.stands`), décrits dans le tableau des événements détectés et écrits dans l'objet `settings` d'events.json. Ceux des caméras et des clips sont dans `Settings` de `iretro/highlights/settings.py`, qui reprend les premiers.
