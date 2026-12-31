# Données d'une course (`course.json`)

Module : `iretro/course_data/`. Le soir même, il transforme ce que la chaîne a produit dans le dossier de la course en un jeu de données **durable** : une fois écrit, plus rien ne dépend du replay, qui devient illisible quand iRacing met à jour le circuit ou la voiture. C'est la base de la future application (bibliothèque de clips, carte du circuit, analyse de performance).

```
python -m iretro.course_data iRacingRetro\courses\<course>     une course
python -m iretro.course_data --tout                            toutes les courses (après une mise à jour du format)
```

Code de retour 0 si tout va bien, 1 en cas d'échec. Le module ne lance pas iRacing, ne touche à aucune vidéo, et peut être relancé à volonté : le résultat est le même (seule la date d'extraction change). La commande garde aussi ma télémétrie si ce n'est pas fait (`telemetrie.json.gz`, tiré des `.ibt`) : elle juge mes tours propres. Un `.ibt` retrouvé après coup, une fois l'extraction à jour, les juge la nuit suivante. Le lot du soir l'appelle après la chaîne vidéo ; `course.json` est à jour s'il est plus récent que tous les fichiers d'entrée (`course_data.is_up_to_date`).

## Fichiers

Dans `iRacingRetro/courses/<course>/` (`<course>` = nom du replay sans extension) :

| Fichier | Écrit par | Contenu |
|---|---|---|
| `trace.jsonl.gz` | parcours du replay | Données brutes lues dans le replay (voir `docs/moments-forts.md`). Gardée : c'est la source de tout le reste. |
| `moments.json` | détection | Moments forts et clips retenus pour la vidéo. |
| `clips/` , `clips/captures.json` | capture des clips (courses filmées avant la prise unique) | Clips bruts (sans overlay) et temps de session de leur première image. |
| `course_entiere.json` , `course_entiere.mp4` | capture de la course entière (lot du soir) | Vidéo brute de toute la course et temps de session de sa première image ([format-course-entiere.md](format-course-entiere.md)). Prise unique : les clips y sont découpés. |
| `car_frames.jsonl.gz` | capture de la course entière | Avancement, volant et rapport de toutes les voitures, 60 fois par seconde ([format-car-frames.md](format-car-frames.md)). Absent d'une course filmée avant lui, ou quand il a raté. |
| `replay.json` | archivage (lot du soir) | Nom, empreinte et emplacement du replay archivé (`iRacingRetro/replays/`). |
| `iracing_laps.json` | `iretro.iracing_laps` (résultats officiels d'iRacing, s'ils ont été récupérés) | Verdict d'iRacing tour par tour pour tous les pilotes : [format-iracing-laps.md](format-iracing-laps.md). |
| **`course.json`** | **extraction** | Le manifeste, décrit ci-dessous. |
| **`positions.json.gz`** | **extraction** | Position de toutes les voitures, échantillon par échantillon. |
| **`circuit.json`** | **extraction** | Tracé reconstitué du circuit, s'il a pu l'être. |
| `analyse.json` | analyse de performance (`iretro.perf`) | Virages, temps par virage, tour théorique, comparaison aux autres : voir [format-analyse.md](format-analyse.md). |
| `telemetrie.json.gz`, `pilotage.json` | télémétrie (`iretro.telemetrie`), le premier dès l'extraction | Voies de ma voiture tirées des `.ibt` (pédales, volant, rapport, vitesse, points d'incident) et indicateurs de pilotage par virage : voir [format-telemetrie.md](format-telemetrie.md). |

Et `iRacingRetro/courses/index.json` : une ligne par course (date, circuit, voiture, résultat, vidéos), pour lister l'historique sans tout ouvrir. Il est reconstruit à chaque extraction.

**Données et présentation sont séparées** : les vidéos restent brutes, et tout ce qu'un overlay ou une carte affichera se trouve dans ces fichiers, avec la même horloge que les vidéos.

## Conventions

- **Temps** : secondes de session iRacing (`SessionTime`) de la session de course, partout. Chaque vidéo donne le temps de session de sa première image (`video_debut_s`) : l'instant `t` se trouve à `t - video_debut_s` secondes dans la vidéo, moins celles où le jeu s'était figé pendant la course (`videos.course_entiere.time_jumps`, rare : [les trous du replay](format-course-entiere.md#les-trous-du-replay)). `iretro.formats.video_time` fait le calcul. C'est ce qui synchronise vidéo, carte et overlay.
- **Chemins** : relatifs à la racine `iRacingRetro/`, avec des `/` (ex. `courses/spa/clips/c01.mp4`). Le dossier peut ainsi être déplacé ou copié sur un autre disque.
- **Distance** : en tours depuis le départ (2,25 = quart du troisième tour). L'avancement sur le tour est sa partie décimale.
- **Valeur inconnue** : `null`. Un champ peut être `null` parce que le replay ne le donne pas, ou parce qu'il viendra de l'API iRacing (split, nombre de splits).

## Versions du format

`"format": "iretro.course"`, `"version": "majeur.mineur"`. Noms, versions et lecture de tous ces fichiers : `iretro/formats/course.py` ; règles communes (mineure, majeure, langue des clés) : [formats.md](formats.md). Schémas : [course](schemas/course.schema.json), [positions](schemas/positions.schema.json), [circuit](schemas/circuit.schema.json), [index](schemas/index.schema.json).

- `extraction.outil` donne la version du code (commit) qui a écrit le fichier.
- Une version majeure plus récente que l'outil est refusée (`course_data.load()` lève `FormatError`) ; `python -m iretro.course_data --tout` réécrit toutes les courses à partir des traces, qui sont gardées.

Historique : **1.1** ajoute le bloc `iracing` (dans `course.json`, `positions.json.gz`, `circuit.json` et `index.json`) et `extraction.lecture_trace`. Un fichier 1.0 se lit tel quel : `iretro.formats` lui ajoute le bloc `iracing` en mémoire (pour `course.json`, à partir de `session.version_simulateur` qu'il contenait déjà), sans réécrire le fichier. `circuit.json` notait `"version": 1` (nombre) jusque-là ; il passe à `"1.1"` comme les autres. **1.2** (`course.json` seulement) ajoute `unfinished_lap` à chaque voiture ; un fichier 1.1 relu reçoit `null` en mémoire. **Index 1.2** ajoute `ecart_meilleur_tour_s`, `categorie` et `vignette` (voir plus bas). **1.3** (`course.json` seulement) : `propre` suit le jugement d'iRacing (verdict tour par tour d'`iracing_laps.json` s'il a été récupéré, sinon ce qu'en dit son meilleur tour, sinon le relevé hors piste du replay) ; chaque tour ajoute `incident_events` et `clean_source`, `fichiers` ajoute `iracing_laps`, et `incidents` (par voiture, et `resultat.incidents`) vient des résultats officiels quand ils sont là. Un fichier 1.2 relu reçoit `null` pour ces champs en mémoire ; la prochaine extraction le réécrit. **1.4** (`course.json` seulement) : chaque moment renvoie à son événement d'`events.json` (`event_id`, comme `moments.json` 1.3) ; les moments viennent des événements calculés une seule fois par l'extraction, qui ne relance plus de détection à part. Un fichier 1.3 relu reçoit `null` en mémoire. **1.5** (`course.json` seulement) : mêmes champs, valeurs corrigées. La place (`position` d'un tour, `arrivee`) suit le classement de `iretro.trace.Standing` : une voiture arrivée garde sa place, une voiture qui quitte la course garde la sienne jusqu'à ce qu'on la dépasse. `incidents` est `null` quand ni les résultats officiels ni le replay ne le donnent (un replay coupé trop tôt note 0 à tous les pilotes) ; un 0 affiché est un vrai 0. Un fichier plus ancien se réécrit à l'extraction suivante. **1.6** (`course.json` seulement) : mêmes champs, valeurs corrigées. Avec un départ lancé, le tour de formation ne compte plus comme un tour : numéros de tour, nombre de tours, `arrivee`, et `distance` dans `positions.json.gz`, réécrit en même temps. Un fichier plus ancien se réécrit à l'extraction suivante. **1.7** (`course.json` seulement) : mêmes champs, valeurs corrigées. Une voiture qui disparaît moins de 5 s en roulant garde ses tours, son heure de damier (interpolée) et sa place. Un fichier plus ancien se réécrit à l'extraction suivante. **course.json 1.8** (24/12/2026) ajoute le ciel pendant la course (`conditions.sky`) ; il vaut `null` dans un fichier plus ancien, réécrit depuis la trace. **course.json 1.9** (28/12/2026) : mêmes champs, valeurs corrigées pour une course que je quitte avant la fin. Sans drapeau à damier dans le replay, ni arrivée ni nombre de tours de la course (`null`) : le dernier passage du premier sur la ligne en tenait lieu. `arrivee` suit la règle d'iRacing (voir plus bas), abandons compris, et `arrivee_officielle` vaut `null` quand le replay n'a gardé qu'un classement provisoire. Un fichier plus ancien se réécrit à l'extraction suivante. **course.json 1.10** (28/12/2026) ajoute à `conditions` le vent, la pluie et l'état de la piste mesurés pendant ma course (`measured_wind_ms`, `measured_wind_from_deg`, `measured_rain_pct`, `wet_track_pct`) ; `null` dans un fichier plus ancien, réécrit depuis la trace. `air_moyen_c`, `piste_moyenne_c` et `sky` ne comptent plus que ma course, du départ à mon arrivée ou à mon abandon, et non tout le replay. **course.json 1.11** (28/12/2026) : mêmes champs, valeurs corrigées. Sans le verdict d'iRacing, mes tours propres se jugent au compteur d'incidents de ma télémétrie (`clean_source` : `telemetry`) avant le relevé du replay ; `plateau.partants` compte toutes les classes, comme les places. **course.json 1.12** (29/12/2026) : mêmes champs, valeurs corrigées. Un moment filmé (`retenu`, avec son `id` et son `clip`) retrouve la même scène de la course, et non plus celle qui a pris son `event_id` depuis : une règle de détection changée décale ces numéros, et 42 des 361 moments filmés des 15 premières courses portaient le nom du moment d'à côté (37) ou manquaient (5). Un fichier plus ancien se réécrit à l'extraction suivante. **course.json 1.13** (31/12/2026) ajoute les trous du replay (`videos.course_entiere.time_jumps`) ; `[]` dans un fichier plus ancien.

Toute modification du format met à jour ce document, son schéma et la version dans `iretro/formats/course.py`.

## Version d'iRacing et lecture tolérante

Chaque fichier écrit à partir d'un replay (la trace, `moments.json`, `course.json`, `positions.json.gz`, `circuit.json`, `analyse.json`) porte le même bloc :

```json
"iracing": {"version": "2026.12.16.02", "source": "installation", "build": "Release", "sdk": 2}
```

- `version` : version du simulateur. `WeekendInfo.BuildVersion` quand il est renseigné ; dans un replay il vaut `null` (vérifié sur le PC le 19/12), alors c'est la version du simulateur installé au moment du parcours du replay, lue dans `version_system.txt` à la racine de l'installation d'iRacing (`C:\Program Files (x86)\iRacing\` par défaut, réglage `outils.simulateur` de `config.toml` ou `IRETRO_SIM_DIR` pour un autre dossier). C'est bien ce simulateur qui a lu le replay et produit les données ;
- `source` : d'où vient `version` (`"WeekendInfo"` ou `"installation"`) ;
- `build` : type de version (`WeekendInfo.BuildType`) ;
- `sdk` : version de l'interface de télémétrie (en-tête du SDK), connue seulement pour les traces lues depuis cette version de l'outil.

Les clés sont toujours là ; `null` quand ce n'est pas connu (traces lues avant cette version de l'outil, données simulées). Si une mise à jour d'iRacing change la forme des données, on sait ainsi quels fichiers viennent d'avant et d'après.

La lecture des données d'iRacing passe par `iretro/compat.py`, le seul endroit qui connaît leurs variations :

- **champ manquant** : la valeur devient `null`, rien ne plante ; une variable absente n'est pas lue ;
- **champ nouveau** : ignoré par ce qui ne le connaît pas (les infos de session sont gardées entières dans la trace, il pourra servir plus tard) ;
- **champ renommé** : `compat.ALIASES` donne les noms qu'une variable a pu porter ; elle est lue sous l'un ou l'autre et rangée sous son nom habituel. Après une mise à jour qui en renomme une, c'est la seule ligne à ajouter ;
- **type inattendu** (texte à la place d'un nombre, NaN, liste cassée) : la valeur devient `null` ;
- **NaN et infinis** sont écrits `null`, pour que le JSON reste lisible par l'appli (JavaScript).

Les variables indispensables (`SessionTime`, `CarIdxLapDistPct`) sont signalées pendant le parcours du replay si elles manquent.

## `course.json`

```json
{
  "format": "iretro.course", "version": "1.1", "id": "spa_course",
  "iracing": {"version": "2026.12.16.02", "source": "installation", "build": "Release", "sdk": 2},
  "extraction": {"le": "2026-12-19T23:10:02+0100", "outil": "963f7c5", "detection_version": "1.1", "lecture_trace": null},
  "date": "2026-12-19T21:43:00",
  "circuit": {"id": 341, "nom": "spa 2024 up", "nom_affiche": "Circuit de Spa-Francorchamps",
              "configuration": "Grand Prix Pits", "longueur_m": 7000.0, "ville": "Stavelot", "pays": "Belgium", "virages": 20},
  "voiture": {"id": 132, "nom": "BMW M4 GT3", "nom_court": "M4 GT3", "chemin": "bmwm4gt3", "classe_id": 2708, "classe": "GT3"},
  "serie": {"id": 260, "saison_id": 5012, "semaine": 3, "ligue_id": null, "officielle": 1, "categorie": "Road", "type_evenement": "Race"},
  "session": {"session_id": 111, "subsession_id": 222, "num_session_course": 2, "tours_prevus": 12,
              "duree_prevue": "unlimited", "depart": "arrêté", "version_simulateur": "2026.12.10.01"},
  "en_jeu": {"date": "2026-07-14", "heure": "2:00 pm"},
  "conditions": {"air_c": 21.3, "piste_c": 33.0, "ciel": "Partly Cloudy", "meteo": "Constant", "vent_ms": 2.1,
                 "vent_direction": "N", "humidite_pct": 55, "brouillard_pct": 0, "pluie_pct": 0,
                 "air_moyen_c": 21.5, "piste_moyenne_c": 32.4, "sky": "partly_cloudy",
                 "measured_wind_ms": 2.6, "measured_wind_from_deg": 12.4, "measured_rain_pct": 0.0, "wet_track_pct": 0.0},
  "plateau": {"partants": 22, "sof_estime": 1984, "split": null, "nb_splits": null},
  "cles": {"week_end": "5012-3", "combo": "341-132"},
  "pilote": {"car_idx": 4, "nom": "...", "numero": "42", "user_id": 1004, "irating": 1900, "licence": "B 3.12"},
  "resultat": {"grille": 5, "arrivee": 4, "places_gagnees": 1, "tours": 12, "tours_course": 12, "incidents": 4,
               "meilleur_tour_s": 138.437, "tour_moyen_s": 138.866, "regularite_s": 0.315, "tour_theorique_s": 138.21,
               "meilleur_tour_course_s": 137.9, "ecart_meilleur_tour_s": 0.537, "ecart_meilleur_tour_pct": 0.39,
               "meilleur_tour_moyen_course_s": 138.4, "ecart_tour_moyen_s": 0.466, "ecart_tour_moyen_pct": 0.34},
  "chrono": {"depart_s": 30.2, "damier_s": 1700.4, "fin_trace_s": 1790.0, "tour_reference_s": 138.9},
  "secteurs": {"source": "SplitTimeInfo", "debuts_pct": [0.0, 0.25, 0.6]},
  "voitures": [ ... ],
  "moments": [ ... ],
  "clips": [ ... ],
  "videos": {"retrospective": {"fichier": "videos/spa_course.mp4"}, "course_entiere": { ... }},
  "replay": {"fichier": "spa_course.rpy", "archive": "replays/spa_course.rpy", "sha256": "...", "taille": 48213344},
  "fichiers": {"trace": "courses/spa_course/trace.jsonl.gz", "moments": "courses/spa_course/moments.json",
               "positions": "courses/spa_course/positions.json.gz", "circuit": "courses/spa_course/circuit.json",
               "iracing_laps": "courses/spa_course/iracing_laps.json"},
  "incidents_replay": [{"t": 130.8, "car_idx": 9}]
}
```

### Métadonnées

Tirées des infos de session du replay (`WeekendInfo`, `DriverInfo`, `SessionInfo`, `SplitTimeInfo`).

| Champ | Contenu |
|---|---|
| `date` | Date réelle de la course : date du replay archivé ; l'archive effacée, celle déjà écrite ici pour la même course (`subsession_id`) ; sinon date du replay d'origine, à défaut celle de la trace. |
| `circuit`, `voiture`, `serie` | Identifiants iRacing et noms. Le nom de la série n'est pas dans le replay : seul son `id` l'est (le nom viendra de l'API). `serie.semaine` = semaine de la saison (`RaceWeek`). |
| `cles.week_end` | `saison_id-semaine` : regroupe les courses d'une même semaine de course (même voiture, même circuit). |
| `cles.combo` | `circuit.id-voiture.id` : ce qui est comparable d'une semaine à l'autre. |
| `conditions` | Conditions annoncées, et celles mesurées pendant ma course, `null` si le replay ne les donne pas : `air_moyen_c`, `piste_moyenne_c`, `measured_wind_ms` et `measured_wind_from_deg` (d'où il vient), `measured_rain_pct` (la pluie qui tombe, en % comme la donne iRacing), et le ciel qu'il a fait le plus longtemps (`sky` : `clear`, `partly_cloudy`, `mostly_cloudy`, `overcast`), car `ciel` ne dit que « Dynamic » quand la météo change. `wet_track_pct` : la part de ma course courue sur une piste mouillée (`TrackWetness` de 3, « very lightly wet », à 7) ; il peut ne plus pleuvoir et la piste l'être encore. L'annonce date du chargement de la session : « 0 % » de pluie pour deux séances sous l'eau, un vent à 5 km/h et 29° près. Elles servent à expliquer un écart de chrono, et à savoir quelles courses se comparent (`weather.is_wet`). |
| `plateau.partants` | Les pilotes engagés, toutes classes confondues comme les places (`grille`, `arrivee`). Un inscrit qui n'a jamais pris la piste en est, comme dans les résultats d'iRacing. |
| `plateau.sof_estime` | Force du plateau de ma classe, calculée avec la formule d'iRacing à partir des iRatings des partants. Le split et le nombre de splits viendront de l'API. |

### `resultat` : mon résultat et mes indicateurs

`arrivee` : celle d'iRacing, pénalités comprises (`arrivee_officielle` de ma voiture), sinon celle calculée (son `arrivee`). `tours` : le numéro de mon dernier tour bouclé. `tours_course` : les tours du vainqueur, `null` si j'ai quitté la course avant le drapeau. Les écarts sont mesurés aux autres voitures **de ma classe** dans la même course : `ecart_meilleur_tour_*` compare mon meilleur tour au meilleur de la course (`meilleur_tour_course_s` : le plus petit `resume.meilleur_tour_s` de ma classe, donc sur les tours **propres** seulement ; un tour plus rapide avec sortie de piste n'en est pas un), `ecart_tour_moyen_*` mon tour moyen au meilleur tour moyen. Indicateur principal de progression de la spécification.

### `voitures` : toutes les voitures

```json
{"car_idx": 4, "nom": "...", "numero": "42", "user_id": 1004, "equipe": null, "voiture": "BMW M4 GT3", "voiture_id": 132,
 "classe": "GT3", "classe_id": 2708, "irating": 1900, "licence": "B 3.12",
 "grille": 5, "arrivee": 4, "arrivee_officielle": 4, "arrivee_classe_officielle": 4, "incidents": 4, "abandon": null,
 "damier_s": 1702.1,
 "tours": [{"n": 3, "debut_s": 213.172, "fin_s": 303.843, "temps_s": 90.672, "temps_officiel_s": 90.664,
            "secteurs_s": [34.238, 22.196, 34.238], "position": 4,
            "stand": false, "hors_piste": false, "premier_tour": false, "propre": true,
            "incident_events": [], "clean_source": "iracing"}],
 "resume": {"tours": 12, "tours_propres": 10, "meilleur_tour_s": 90.437, "meilleur_tour_n": 5,
            "tour_moyen_s": 90.866, "tour_median_s": 90.874, "regularite_s": 0.315,
            "meilleurs_secteurs_s": [34.131, 22.126, 34.181], "tour_theorique_s": 90.438},
 "unfinished_lap": null}
```

- Un tour `n` va du passage de la ligne `n-1` au passage `n` (le tour 1 part du départ). Quand iRacing n'a gardé que la suite de la course (longue), `grille` est `null` et les tours commencent au premier vu du début à la fin, avec son vrai numéro. Les tours après le damier ne sont pas comptés ; dans une course au temps, le damier sort à la fin du temps et le leader finit au passage de ligne suivant (son dernier tour compte), puis chaque voiture à son passage suivant le sien. Le type de course vient de `SessionLaps` (« unlimited » = au temps). Une voiture qui disparaît (déconnexion, remorquage au stand) puis réapparaît garde son compte de tours : pas de tour fantôme. Si le remorquage lui fait passer la ligne (elle réapparaît dans son stand, puis iRacing lui compte un tour alors qu'elle n'a pas bougé), ce tour finit à cet instant, comme chez iRacing : il est au stand, sans chrono officiel et pas propre.
- `temps_s` est mesuré dans le replay (passage de la ligne interpolé) ; `temps_officiel_s` est le chrono d'iRacing (`CarIdxLastLapTime`) quand la trace le contient. Les résumés utilisent le chrono officiel s'il existe.
- `secteurs_s` suit les secteurs officiels du circuit (`secteurs.debuts_pct`, issus de `SplitTimeInfo`) ; à défaut, trois tiers de tour égaux, et `secteurs.source` le dit.
- `propre` : ni premier tour, ni stand, chronométré par iRacing quand la trace contient ses chronos (`temps_officiel_s` présent), et **compté par iRacing**, source de vérité des limites de piste et des incidents. Ce dernier point se juge, dans l'ordre (`clean_source` dit lequel a servi) :
  1. `iracing` : le verdict d'iRacing tour par tour, s'il a été récupéré pour la course ([`iracing_laps.json`](format-iracing-laps.md)). Le tour compte s'il n'y a noté aucun incident (sortie de piste, contact avec une voiture ou le mur, perte de contrôle, même à 0x) et ne l'a ni invalidé, ni passé au stand.
  2. `best_lap` : sinon, ce qu'en dit le meilleur tour d'iRacing (`CarIdxBestLapTime`) : retenu, le tour compte ; plus rapide que le meilleur d'avant mais pas retenu, iRacing l'a écarté. Juste sur les 217 tours où il tranche (8 courses d'Oulton Park, 19/12/2026).
  3. `telemetry` (depuis 1.11, mes tours seulement) : sinon, les points d'incident qu'iRacing m'a comptés pendant le tour, gardés par ma télémétrie (voie `incident_count` de [`telemetrie.json.gz`](format-telemetrie.md)). Aucun point, le tour compte. Juste sur les 19 tours où le meilleur tour permet de le vérifier (7 courses, 28/12/2026) ; un contact à 0x n'y est pas.
  4. `replay` : sinon (tour plus lent que le meilleur), la surface relevée dans le replay : un relevé hors piste exclut le tour. Approximatif : il ne voit pas un contact sans sortie et compte des relevés qu'iRacing ignore (6 % de tours mal jugés sur ces 8 courses). Au Red Bull Ring, l'asphalte au-delà des lignes y passe pour la piste : 11 des 13 tours qu'il disait propres portaient un point.

  Seuls les tours propres entrent dans le meilleur tour, la moyenne, la régularité (écart-type) et le **tour théorique** (somme des meilleurs secteurs).
- `hors_piste` : la voiture a été vue hors piste au moins une fois sur le tour dans le replay (relevé brut, gardé tel quel ; le jugement est dans `propre`).
- `incident_events` (depuis 1.3) : les incidents qu'iRacing a notés sur le tour (`off_track`, `contact` pour le mur ou un objet, `car_contact`, `lost_control`), `[]` s'il n'en a noté aucun. Sans `iracing_laps.json`, ceux que compte ma télémétrie pour mes tours (depuis 1.11 ; 1 point : `off_track`, 2 : `lost_control`, ou un choc contre un objet qui vaut autant, au-delà : `car_contact`), au tour où iRacing les compte ; un incident grave en cache un moindre, donc la sortie de piste que le replay a vue dans ce tour s'y ajoute. `null` sans l'un ni l'autre, ou si un trou de l'enregistrement a pu cacher un point.
- `arrivee` : place à l'arrivée sans les pénalités, calculée depuis le replay avec la règle d'iRacing : le plus de tours bouclés, puis la première à avoir bouclé le dernier, abandons et disqualifiés compris (sur 15 courses, mêmes places que ses résultats pour les 166 voitures où ils sont définitifs). Quand le replay s'arrête avant l'arrivée, parce que je pars, mon tour en cours ne sera jamais bouclé, mais celui des voitures encore en course le sera : elles finissent devant une voiture partie. À son stand ou perdue de vue depuis plus de 10 s, une voiture est tenue pour partie (délai qui se trompe le moins souvent de place, sur 6275 départs simulés dans 13 courses).
- `arrivee_officielle`, `arrivee_classe_officielle` : la place des résultats d'iRacing que le replay a gardés (`ResultsPositions`), pénalités comprises. `null` quand ils sont provisoires : la voiture, ou une autre classée devant elle, y a moins de tours qu'à l'arrivée (Oulton Park, 19/12 à 17h40 : ils me disaient 7e, avant l'arrivée des autres ; 12e au classement final).
- `damier_s` : passage sous le drapeau à damier ; `null` pour un abandon, un passage que le replay ne montre pas, et pour toutes les voitures (comme `chrono.damier_s`) quand il s'arrête avant le drapeau.
- `position` : position en piste au passage de la ligne.
- `unfinished_lap` (depuis 1.2) : le tour commencé et jamais terminé d'une voiture qui n'a pas pris le damier (arrêt ou sortie de piste sans repasser la ligne, abandon, déconnexion, ou replay qui finit avant son passage), `null` si elle a pris le damier ou n'a pas parcouru 2 % du tour suivant (dans un fichier 1.1 relu, `null` veut dire inconnu : la prochaine extraction le réécrit, `is_up_to_date` refusant une version plus ancienne). Le tour s'arrête où la voiture disparaît (remorquée, elle ne réapparaît pas plus loin sur le tour). `tours` ne compte que les tours entiers, comme iRacing (`LapsComplete`), donc ce tour n'entre ni dans `tours`, ni dans `resume`, ni dans `resultat.tours`. Champs : `n` (numéro du tour), `start_s` (passage de la ligne précédente), `end_s` (dernière fois que la voiture est vue sur ce tour), `distance` (part du tour parcourue au plus loin, entre 0 et 1), `position` (à `end_s`), `pit`, `off_track`. Exemple : `{"n": 7, "start_s": 691.464, "end_s": 773.66, "distance": 0.625, "position": 8, "pit": false, "off_track": true}` (arrêt hors piste au tour 7, Oulton Park le 19/12).

### `moments`

Tous les moments que le montage tire des événements de la course, calculés par l'extraction sur ses seules entrées (trace et verdict d'iRacing, comme à la capture) sans écrire `events.json`, que l'étape des événements du lot écrit ensuite avec l'analyse et la télémétrie (mêmes `id` : ceux des événements filmés ne dépendent que du replay), au format de `moments.json` (`event_id` compris, depuis 1.4), avec deux champs de plus :

- La détection actuelle fait foi : une règle corrigée après la capture (ex. bataille limitée à la voisine directe) s'applique aussi aux courses déjà capturées, en relançant l'extraction.
- `retenu` : `true` s'il est dans la vidéo, c'est-à-dire s'il correspond à un moment de `moments.json` (même type, même adversaire, périodes qui se chevauchent ; une erreur, une sortie de piste et un incident comptent pour un même type quel que soit l’adversaire, car la détection peut requalifier le contact, si leurs débuts sont à moins de 5 s ; un incident évité et un incident face au même adversaire aussi, ma réaction ayant pu devenir un contact) ; il garde alors l'identifiant et le clip de ce moment. L'`event_id` n'y sert pas : une règle de détection changée depuis la capture décale ces numéros. `false` s'il a été écarté par le seuil de score. Les moments écartés restent dans les données pour la bibliothèque ; leur identifiant commence par `x`. Un moment de `moments.json` que la détection ne trouve plus sort des données ; `moments.json` et le clip restent intacts (le clip ne cite plus ce moment).
- `clip` : identifiant du clip qui le montre, ou `null`.

### `clips`

```json
{"id": "c02", "moments": ["m02", "m04"], "debut_s": 93.8, "fin_s": 148.6, "duree_s": 54.8, "score": 87,
 "cameras": [{"from_s": 93.8, "to_s": 96.4, "role": "chase", "group": "Chase"}], "ralentis": [],
 "fichier": "courses/spa_course/clips/c02.mp4", "video_debut_s": 93.85}
```

`fichier` est `null` si le clip n'a pas été capturé. Prise unique (décision du 20/12/2026) : un clip qui n'a pas été filmé à part pointe vers le morceau de la course entière qui le contient, et `video_debut_s` est le temps de session de la première image de ce morceau ; le clip se lit de `debut_s` à `fin_s` dans cette vidéo, comme un clip filmé à part (bornes coupées là où iRacing a coupé la capture, comme dans le montage). Aucune version ne change : la règle qui place un instant dans la vidéo (Conventions) vaut pour les deux.

### `videos`

- `retrospective` : le montage final, `videos/<course>.mp4`, s'il existe.
- `course_entiere` : `{"fichier", "video_debut_s", "video_fin_s", "camera", "segments": [{"fichier", "video_debut_s", "video_fin_s"}], "time_jumps": [{"from_s", "to_s"}]}`. Plusieurs segments si iRacing a coupé la capture en plusieurs fichiers. `time_jumps` (depuis 1.13) : [les trous du replay](format-course-entiere.md#les-trous-du-replay), recopiés du manifeste de la vidéo.

## `positions.json.gz`

Toutes les séries ont la même longueur que `t` ; l'élément `i` de chaque série correspond à l'instant `t[i]`. Environ un échantillon toutes les 0,27 s de course (lecture du replay en x16).

```json
{
  "format": "iretro.positions", "version": "1.1",
  "iracing": {"version": "2026.12.16.02", "source": "installation", "build": "Release", "sdk": 2},
  "t": [0.0, 0.267, ...],
  "voitures": {
    "4": {"distance": [-0.012, -0.011, ...], "surface": [3, 3, ...], "stand": [0, 0, ...]}
  },
  "etat_session": [3, 3, ..., 4, ...],
  "camera": {"CamCarIdx": [4, 4, ...], "YawNorth": [1.2345, ...], "Speed": [55.2, ...]}
}
```

- `distance` : en tours depuis la ligne franchie au départ (négative avant, tour de formation compris), `null` quand la voiture n'est pas en piste (absente, retirée). La position en course à un instant se déduit en comparant les distances ; la place sur la carte, de l'avancement (partie décimale).
- `surface` : `CarIdxTrackSurface` (-1 absente, 0 hors piste, 1 stand, 2 entrée des stands, 3 en piste).
- `stand` : 1 si la voiture est dans la voie des stands.
- `etat_session` : `SessionState` (4 course, 5 damier, 6 fin).
- `camera` : télémétrie de la voiture suivie par la caméra (calée sur ma voiture pendant le parcours), quand le simulateur la donne. `CamCarIdx` dit quelle voiture était suivie.

## `circuit.json`

```json
{"format": "iretro.circuit", "version": "1.1", "iracing": {"version": "2026.12.16.02", "source": "installation", "build": "Release", "sdk": 2},
 "source": "cap YawNorth + avancement sur le tour", "sens_cap": "horaire",
 "tours_utilises": 10, "longueur_officielle_m": 7004.0, "longueur_tracee_m": 7001.2, "fermeture_moyenne_m": 18.4,
 "points": [[0.0, 0.0, 0.0], [0.002, 3.1, 13.7], ...]}
```

Le replay ne donne pas de coordonnées GPS. Le tracé est redessiné à partir du cap de ma voiture (`YawNorth`) et de la distance parcourue sur chaque tour propre, puis refermé sur la ligne et moyenné (`iretro/circuit.py`). `points` donne 500 points `[avancement, x, y]` en mètres, x vers l'est, y vers le nord, la ligne de départ en (0, 0). Une voiture se place sur la carte à partir de son seul avancement : `circuit.position_on_map(circuit, pct)`. `fermeture_moyenne_m` (écart entre le début et la fin d'un tour avant correction) dit si le tracé est fiable : quelques dizaines de mètres au plus sur un vrai circuit.

Sans aucun tour propre, `circuit.json` reprend le tracé d'une autre de mes courses sur le même circuit (même `circuit.id`, celui fait avec le plus de tours) ; à défaut, il est dessiné depuis celui de mes tours qui se referme le mieux, à moins de 1 % de la longueur du circuit.

Pas de `circuit.json` si aucun de ces tracés n'existe : première course sur ce circuit sans un tour complet exploitable, ou trace sans le cap (lue avant cette version, ou simulateur qui ne le donne pas en replay).

Vérifié le 19/12 sur un vrai replay (Oulton Park) : pendant la lecture, la caméra suit bien ma voiture, et `YawNorth` fait le tour complet (0 à 2π), sans saut, avec la même valeur au même endroit d'un tour à l'autre. Les 7 secteurs officiels (`SplitTimeInfo`) et les conditions sont présents ; `Lat`, `Lon` et `Alt` ne le sont pas. **Reste à vérifier** sur le premier tracé complet : le sens de rotation du cap (si la carte sort en miroir, changer `HEADING_CLOCKWISE` dans `circuit.py`).

## `index.json`

`iRacingRetro/courses/index.json`, `"format": "iretro.index"` : une ligne par `course.json` lisible, la plus récente d'abord, reconstruit à chaque extraction.

```json
{"format": "iretro.index", "version": "1.3", "courses": [
  {"id": "oulton_park8", "date": "2026-12-19T20:41:07", "version": "1.1",
   "season_week": {"year": 2027, "season": 1, "week": 1, "start": "2026-12-15", "end": "2026-12-21"},
   "iracing": {"version": "2026.12.16.02", "source": "installation", "build": "Release", "sdk": 2},
   "circuit": "Oulton Park Circuit", "configuration": "International", "voiture": "Ford Mustang FR500S", "serie_id": 4, "categorie": "Road",
   "cles": {"week_end": "5600-2", "combo": "180-129"}, "grille": 8, "arrivee": 6,
   "meilleur_tour_s": 98.123, "ecart_meilleur_tour_s": 1.372, "ecart_meilleur_tour_pct": 1.42, "moments": 9,
   "retrospective": "videos/oulton_park8.mp4", "course_entiere": "courses/oulton_park8/course_entiere.mp4",
   "vignette": {"fichier": "courses/oulton_park8/clips/c04.mp4", "instant_s": 6.4}}]}
```

`iracing` reprend le bloc de `course.json` (`null` pour un index 1.0), pour trier ou filtrer sans ouvrir chaque course. `ecart_meilleur_tour_s` (depuis 1.2, pour la page « Mes courses ») reprend `resultat.ecart_meilleur_tour_s` : mon meilleur tour face au meilleur de la course, pilotes de ma classe ; `null` dans un index 1.1 relu, jusqu'à la prochaine extraction qui reconstruit tout l'index. Depuis 1.2 aussi : `categorie` (catégorie iRacing de la série, `serie.categorie`) pour le filtre de l'appli, et `vignette`, l'image de la carte de la course : un clip brut, sans overlay (`fichier`), et l'instant à y montrer (`instant_s`, secondes depuis le début de ce fichier), celui du moment retenu au plus fort score hors départ et arrivée ; à défaut un autre clip filmé (5 s après son début), puis le milieu de la course entière ; `null` sans aucune vidéo. Depuis 1.3 : `season_week`, la saison et la semaine de course d'iRacing (du mardi 0 h UTC au lundi), données par `iretro/season.py` et recalculées à chaque lecture depuis `date` (`cles.week_end` départage une course finie juste après le changement de semaine) ; `null` sans date. Le replay ne nomme pas la saison (`saison_id` est propre à chaque série), d'où ce calendrier, vérifié sur les dates publiées par iRacing.

## Ce qui n'est pas dans le replay

Pédales, volant, trajectoires fines : absents du replay, donc pas dans ces données. iRating avant et après la course, Safety Rating, split, nombre de splits et chronos des autres splits : viendront de l'API iRacing (en pause).
