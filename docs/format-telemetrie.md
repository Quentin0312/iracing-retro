# Télémétrie de ma voiture (`telemetrie.json.gz`, `pilotage.json`)

Module : `iretro/telemetrie/`. Brique indépendante, sans interface : elle lit les fichiers `.ibt` qu'iRacing enregistre pendant que je roule, les rattache à la bonne course et à ses tours, et les découpe par virage avec le découpage de l'analyse de performance ([format-analyse.md](format-analyse.md)). Elle ne dépend pas d'iRacing ni de pyirsdk, seulement de la bibliothèque standard de Python (PyYAML s'il est installé) : elle tourne sous Windows et Linux.

La trace du replay ne garde ni pédales ni volant ([ce que le replay donne](format-trace.md#ce-quun-replay-donne-mesuré-le-22122026)) : l'analyse de performance dit **où** je perds du temps. La télémétrie dit **pourquoi** : freinage trop tôt, vitesse mini trop basse, gaz repris trop tard.

```
python -m iretro.telemetrie iRacingRetro\courses\<course>       rattacher et découper une course
python -m iretro.telemetrie --tout                              toutes les courses
python -m iretro.telemetrie <course> --comparer V3              mon meilleur et mon pire passage au V3
python -m iretro.telemetrie <course> --comparer V3-T4 V3-T7     deux passages précis
python -m iretro.telemetrie --ibt fichier.ibt                   un .ibt seul (essais libres), rien n'est écrit
python -m iretro.telemetrie --liste                             les .ibt trouvés et ce qu'ils contiennent
python -m iretro.telemetrie.synthetique                         télémétrie synthétique pour essayer sans iRacing
```

Code de retour : 0 si tout va bien, 1 en cas d'échec, 2 si aucun `.ibt` ne correspond à la course (rien n'est écrit). Depuis Python (l'appli) : `telemetrie.analyser_dossier(dossier)`, `telemetrie.charger(dossier)`, `telemetrie.a_jour(dossier)`, `telemetrie.comparer(dossier, "V3-T4", "V3-T7")`, `telemetrie.analyser_ibt(chemin)`.

Le lot du soir la lance après l'analyse de performance (étape `telemetrie`) : « ignoree » s'il n'y a pas de `.ibt` pour la course, et son échec n'empêche pas la course d'être faite.

## D'où viennent les `.ibt`

iRacing les écrit dans `Documents\iRacing\telemetry\` quand l'enregistrement est actif (Alt+L dans la voiture, ou en permanence avec `irsdkEnableDisk=1` dans `app.ini`). Un fichier couvre le temps passé dans la voiture : il peut contenir essais, qualification et course, et une course peut se répartir sur plusieurs fichiers. Ils ne contiennent que **ma** voiture, mais toutes ses voies à 60 Hz. Pour un autre dossier : `--dossier-ibt`, le réglage `dossiers.telemetrie` de `config.toml`, ou la variable `IRETRO_TELEMETRIE`.

Les `.ibt` d'origine ne sont ni déplacés ni effacés. Une heure de course pèse quelques centaines de Mo en `.ibt` et environ 4 Mo dans `telemetrie.json.gz` : c'est ce fichier qui est gardé, avec le nom, la taille et l'empreinte du `.ibt` d'où il vient.

**Rattachement** à une course (`course.json`) : même sous-session iRacing (`SubSessionID`) et le fichier contient la session de course (`SessionNum`). Si la sous-session est inconnue d'un côté (course hors ligne, contre l'IA) : même circuit, fichier commencé à moins de 12 h de la course, contenant la session de course, et mes passages de la ligne aux mêmes instants que dans `course.json` (0,02 s d'écart au plus sur 7 vraies courses) : plusieurs courses le même soir sur le même circuit ne se mélangent pas. Les temps sont ceux de la session (`SessionTime`), la même horloge que les vidéos et `course.json`.

## Organisation du code

| Fichier | Rôle |
|---|---|
| `ibt.py` | Lecture du format `.ibt` (en-tête, voies, YAML de session). Seule porte d'entrée vers le format : s'il change, c'est le seul fichier à adapter. Vérifiée valeur par valeur contre pyirsdk. |
| `extraction.py` | Trouver les `.ibt` d'une course, garder la session de course et les voies utiles dans `telemetrie.json.gz`. |
| `pilotage.py` | Passages par virage et indicateurs de pilotage ; voies d'un passage rééchantillonnées tous les 5 m. |
| `techniques.py` | Moteur de détection : mes techniques de pilotage, datées. Pédales ici ; noms affichés dans `KINDS`. |
| `signals.py` | Voies prêtes à lire (forces lissées, maxima de la course) et seuils du moteur (`Settings`), les mêmes pour toutes les voitures. |
| `car.py` | Repères de la voiture mesurés dans ma télémétrie : dérive complète et adhérence de chaque essieu, démultiplication du volant, appui, travers après un choc. |
| `balance.py` | Équilibre : blocages, sous-virage, survirage, glisse des quatre roues, rotation, tête-à-queue. |
| `references.py` | Repères repris de mes autres courses avec la même voiture quand une course est trop courte. |
| `grip.py` | Budget d'adhérence : la part de la plus grande force atteinte au même endroit. |
| `controle.py` | Vidéo de contrôle : pédales, volant et techniques reconnues par-dessus la course, pour régler les seuils. |
| `comparaison.py` | Écarts entre deux passages d'un même virage, constats en clair. |
| `__init__.py`, `__main__.py` | Interface Python et ligne de commande. Les fichiers se lisent et s'écrivent par `iretro.formats` (`COURSE`, `ANALYSE`, `DECOUPAGE`, `TELEMETRY`, `DRIVING`). |
| `synthetique.py` | Écriture d'un `.ibt` et télémétrie synthétique (je freine 25 m trop tôt dans mon pire passage au V3) pour les tests et la démo. |

## Conventions

Celles des autres formats ([formats.md](formats.md)) : temps en secondes de session, chemins relatifs à `iRacingRetro/`, `null` pour une valeur inconnue, clés en anglais, textes affichés en français. **Positions en mètres depuis la ligne** (`*_m`), pour comparer directement deux passages. Les virages et les numéros de tour sont ceux de l'analyse de performance : le passage `V3-T5` de `pilotage.json` est celui de `analyse.json`. Versions : `"version": "majeur.mineur"`, déclarées dans `iretro/formats/telemetrie.py` ; tout changement suit la liste « Changer un format » de [formats.md](formats.md).

**Virages utilisés**, par ordre de préférence : ceux d'`analyse.json` ; sinon la référence du circuit (`iRacingRetro/circuits/<id>/decoupage.json`) ; sinon un découpage provisoire, fait avec les mêmes règles à partir de ma seule vitesse, qui n'est pas gardé comme référence (la référence reste celle de l'analyse de performance, tirée de toutes les voitures).

**Passage propre** (`clean`) : comme dans l'analyse de performance (ni premier tour, ni sortie de piste, ni voie des stands, ni perte de contrôle restée sur la piste, ni incident compté par iRacing dans ce virage, mêmes règles), d'après la télémétrie elle-même (`PlayerTrackSurface`, `OnPitRoad`, `PlayerCarMyIncidentCount`).

## `telemetrie.json.gz` : les voies de la session de course

Clés en anglais (règle des nouveaux formats, voir [formats.md](formats.md#langue-des-clés)) ; lu et écrit par `iretro.formats.TELEMETRY`.

```json
{"format": "iretro.telemetrie", "version": "1.5", "race": "spa_course",
 "extracted": {"at": "2026-12-19T23:10:02+0100"},
 "iracing": {"version": "2026.12.10.01", "source": "WeekendInfo", "build": "Release", "sdk": null},
 "sources": [{"file": "bmwm4gt3_spa 2026-12-19 21-40-12.ibt", "path": "C:\\Users\\...\\telemetry\\...",
              "size": 312000000, "sha1": "...", "date": "2026-12-19T20:40:12+00:00",
              "records": 190000, "kept": 152000, "ibt_version": 2}],
 "rate_hz": 60, "session_num": 2, "subsession_id": 222, "car": "BMW M4 GT3",
 "vehicle": {"id": 132, "path": "bmwm4gt3", "version": "2026.12.03.02", "category": "SportsCar", "front_weight": 0.482},
 "track": {"id": 341, "name": "Circuit de Spa-Francorchamps", "config": "Grand Prix Pits", "length_m": 7004.0},
 "channels": {"t": [...], "lap_pct": [...], "speed_kmh": [...], "throttle": [...], "brake": [...]}}
```

Une valeur par enregistrement (1/60 s), toutes les listes de `channels` ont la même longueur. Une voie absente du `.ibt` n'est pas écrite. `vehicle` (1.3) : de quelle voiture il s'agit, à quelle version de sa physique ; `front_weight`, la part du poids sur l'avant, vient du poids de chaque roue dans la feuille de réglages (`null` si elle ne le donne pas). `sources` : les `.ibt` d'où viennent les données (plusieurs si la course est répartie sur plusieurs fichiers), `kept` = enregistrements de la session de course gardés.

| Voie | Dans le `.ibt` | Unité |
|---|---|---|
| `t` | `SessionTime` | s de session |
| `lap_pct` | `LapDistPct` | 0 à 1 sur le tour |
| `lap` | `Lap` | numéro iRacing |
| `speed_kmh` | `Speed` | km/h |
| `throttle` | `ThrottleRaw` | 0 à 1 : ma pédale (1.5). `Throttle`, lu à défaut, y ajoute le coup de gaz que la voiture donne seule quand je rétrograde |
| `brake`, `clutch` | `Brake`, `Clutch` | 0 à 1 |
| `steering_deg` | `SteeringWheelAngle` | degrés (positif à gauche) |
| `gear` | `Gear` | -1 marche arrière, 0 point mort |
| `rpm` | `RPM` | tr/min |
| `track_surface` | `PlayerTrackSurface` | 0 hors piste, 1-2 stands, 3 piste |
| `on_pit_road`, `abs_active` | `OnPitRoad`, `BrakeABSactive` | 0 ou 1 |
| `lat_accel_g`, `long_accel_g` | `LatAccel`, `LongAccel` | g |
| `lat`, `lon`, `alt_m` | `Lat`, `Lon`, `Alt` | degrés, m (tracé GPS du circuit) |
| `fuel_l` | `FuelLevel` | l |
| `incident_count` | `PlayerCarMyIncidentCount` | points d'incident de la session (1.2) ; en viennent le contact et, sans le verdict d'iRacing, le type de mes fautes dans [events.json](format-events.md), mes tours propres de [course.json](format-course.md) et mes passages propres d'[analyse.json](format-analyse.md) |
| `yaw_rate_deg_s` | `YawRate` | degrés/s (positif à gauche) |
| `velocity_x_ms`, `velocity_y_ms` | `VelocityX`, `VelocityY` | m/s, vers l'avant et vers la gauche de la voiture |
| `vert_accel_g` | `VertAccel` | g, 1 à plat : la charge que portent les pneus, bosses et creux compris (1.3) |
| `pitch_deg`, `roll_deg` | `Pitch`, `Roll` | degrés (1.3) |
| `surface_material` | `PlayerTrackSurfaceMaterial` | revêtement sous la voiture, code d'iRacing (1.3) |
| `lf_height_mm`, `rf_…`, `lr_…`, `rr_…` | `LFrideHeight`… | mm, hauteur de caisse à chaque roue (1.4) ; en vient l'appui de chaque essieu |
| `lf_speed_kmh`, `rf_…`, `lr_…`, `rr_…` | `LFspeed`… | km/h, vitesse de chaque roue |
| `lf_brake_bar`, `rf_…`, `lr_…`, `rr_…` | `LFbrakeLinePress`… | bar, pression de frein de chaque roue |

Les mouvements de la voiture et les roues datent de la 1.1. Une course extraite avant est relue dans ses `.ibt` s'ils sont tous encore là ; sinon elle garde ses voies, et l'équilibre (sous-virage, survirage, blocage) n'y est pas détecté.

## `pilotage.json` : virage par virage

Lu et écrit par `iretro.formats.DRIVING`.

```json
{"format": "iretro.pilotage", "version": "1.11", "race": "spa_course",
 "computed": {"at": "...", "tool": "abc1234", "telemetry_version": "1.1"},
 "iracing": {"version": "2026.12.10.01", "source": "WeekendInfo", "build": "Release", "sdk": null},
 "telemetry": {"sources": ["....ibt"], "rate_hz": 60, "channels": ["brake", "throttle", ...]},
 "track_length_m": 4000.0,
 "segmentation": {"source": "analyse.json", "reference": "circuits/341/decoupage.json",
                  "corners": [{"id": "V1", "name": "V1", "start_pct": 0.0, "end_pct": 0.1537, "apex_pct": 0.0813}]},
 "corners": [...],
 "passes": [...],
 "grip": {"step_m": 5.0, "best_g": [null, 1.12, ...]},
 "car": {...},
 "techniques": [...]}
```

`segmentation.source` : `analyse.json`, `circuit reference` ou `telemetry speed (provisional)` (voir « Virages utilisés »).

### `passes` : chaque passage, avec ses indicateurs

```json
{"id": "V3-T3", "corner": "V3", "lap": 3, "start_s": 192.454, "end_s": 206.187, "time_s": 13.732,
 "off_track": false, "pit": false, "clean": true,
 "entry_speed_kmh": 269.2, "min_speed_kmh": 85.4, "min_speed_m": 1360.1, "exit_speed_kmh": 275.0,
 "braking": {"start_m": 1179.4, "end_m": 1352.5, "duration_s": 3.883, "distance_m": 173.2,
             "peak_pct": 100.0, "mean_pct": 67.9, "start_speed_kmh": 241.4, "abs_s": 1.533},
 "lift_m": null, "full_throttle_m": 1362.0, "full_throttle_share_pct": 33.4, "coast_s": 0.0,
 "min_gear": 2, "max_steering_deg": 111.7,
 "grip": {"used_pct": 92.1, "lowest_pct": 78.0, "lowest_m": 1322.5},
 "videos": [{"source": "course_entiere", "id": null, "file": "courses/spa/course_entiere-hevc.mp4",
             "video_start_s": 180.454, "video_end_s": 194.187}]}
```

- `braking` : la première phase de frein du tronçon (frein à plus de 5 %, jusqu'à ce qu'il retombe sous 2 %). `null` si je ne freine pas (courbe rapide) ; `lift_m` dit alors où je lève le pied (accélérateur sous 50 %). `abs_s` : temps passé avec l'ABS actif (`null` si la voie manque).
- `full_throttle_m` : où je remets pleine charge (plus de 95 %) après le point le plus lent ; `full_throttle_share_pct` : part du temps du tronçon à pleine charge ; `coast_s` : temps sans gaz (moins de 10 %) ni frein. Sans la voie du frein, `lift_m` et `coast_s` valent `null`.
- `grip` (1.4) : ma part du budget d'adhérence, du début de mon freinage au point le plus lent. Freinage et virage réunis en une seule force, comparée à la plus grande que j'aie atteinte **au même endroit** dans la course : le relief, le dévers et la gomme du jour sont donc déjà dedans. `used_pct` est la moyenne, `lowest_pct` et `lowest_m` le creux (souvent entre la fin du frein et le virage). 100 % veut dire « mon meilleur », pas la limite du pneu, et ne prouve pas que le passage est rapide. Absent d'un passage qui n'est pas propre.
- `videos` : comme dans `analyse.json`, chaque vidéo brute qui contient le passage, avec l'instant de début et de fin dans le fichier (absent sans `course.json`).

### `corners` : mon meilleur passage contre mon pire

Quand la piste change en pleine course (pluie, piste qui sèche), n'y comptent que les passages des périodes comparées d'`analyse.json` ([format-analyse.md](format-analyse.md#conventions)). `passes` les garde tous ; seuls ceux-là ont leur `grip`. `techniques` garde les gestes de toute la course, jugés à part dans chaque état de la piste (voir `car`).

```json
{"corner": "V3", "name": "V3", "clean_passes": 7, "best": "V3-T6", "worst": "V3-T4",
 "median_brake_start_m": 1180.2, "median_min_speed_kmh": 85.1, "median_full_throttle_m": 1362.4,
 "usual": {"passes": 7, "brake_m": 126.5, "turn_in_m": 48.8, "release_m": 23.5, "throttle_m": 18.7, "first_drop_m": 2.9, "full_throttle_m": -11.0},
 "comparison": {
   "a": "V3-T6", "b": "V3-T4",
   "deltas": {"time_s": 0.87, "brake_start_m": -25.8, "brake_end_m": -2.1, "brake_duration_s": 0.4,
              "brake_peak_pct": 0.0, "entry_speed_kmh": -1.0, "min_speed_kmh": -0.5, "min_speed_m": 0.3,
              "full_throttle_m": 1.2, "coast_s": 1.0, "exit_speed_kmh": -3.0, "min_gear": 0},
   "loss_before_apex_s": 0.05, "loss_after_apex_s": 0.82,
   "time_delta_s": [0.0, 0.0, 0.001, ...],
   "traces": {"a": {"x_m": [1100.0, 1105.0, ...], "t_s": [...], "speed_kmh": [...], "throttle": [...],
                    "brake": [...], "steering_deg": [...], "gear": [...]}, "b": {...}},
   "findings": ["V3-T4 est 0.87 s plus lent que V3-T6.", "Freinage 26 m plus tôt.", "..."]}}
```

- Les écarts sont toujours **B moins A** (A = meilleur, B = pire) : un `time_s` positif est du temps perdu, un `brake_start_m` négatif un freinage plus tôt, une `min_speed_kmh` négative un passage plus lent au point le plus lent.
- `traces` : les voies des deux passages rééchantillonnées sur les mêmes positions (tous les 5 m du début à la fin du tronçon), prêtes à superposer sur un graphique. `t_s` : temps écoulé depuis le début du tronçon. `time_delta_s` : B moins A à chaque position, l'écart qui se creuse mètre après mètre. `loss_before_apex_s` et `loss_after_apex_s` coupent l'écart au point le plus lent de A (entrée contre sortie).
- `findings` : les différences marquantes en clair, en français, de la plus forte à la plus faible (seuils : 5 m de freinage, 5 points de pression, 2 km/h, 10 m de remise des gaz, 0,1 s de roue libre).
- `usual` (1.5, `usual.py`) : mes gestes habituels, d'après `techniques`, en **mètres avant le point le plus lent** du virage (négatif : après), comme dans [reference_gap.json](format-reference.md). `brake_m` : je commence à freiner, d'après ma pédale (quelques mètres plus tôt que le `brake_m` de reference_gap.json, vu dans les positions) ; `turn_in_m` : je tourne en gardant du frein (début du trail braking) ; `release_m` : je lâche le frein ; `throttle_m` : je reprends l'accélérateur ; `first_drop_m` : je le relâche une première fois ; `full_throttle_m` : pleine charge tenue. Médiane des passages propres ; un geste absent de plus de la moitié d'entre eux vaut `null`. `usual` vaut `null` sans vrai freinage, ou sous deux passages propres. Le freinage retenu est le plus long de ceux commencés entre le point le plus lent du virage d'avant et celui-ci.
- `comparison` vaut `null` sous deux passages propres. N'importe quelle paire se compare à la demande avec `telemetrie.comparer` ou `--comparer V3-T4 V3-T7`.

### `grip` : la référence du budget d'adhérence

`best_g` : la plus grande force atteinte tous les `step_m` mètres depuis la ligne, sur mes passages propres. `null` là où moins de trois passages propres la donnent.

### `car` : les repères de la voiture

```json
{"vehicle": {"id": 132, "path": "bmwm4gt3", "version": "2026.12.03.02", "category": "SportsCar", "front_weight": 0.482},
 "source": "race", "races": [], "bent_deg": 0.05,
 "measured": {"rear_axle_m": 1.25, "steering_ratio": 13.4, "aero_per_ms2": 0.00011, "aero_source": "ride height", "samples": 48000,
              "front": {"full_deg": 3.4, "grip_g": 1.35, "aero_per_ms2": 0.000088, "limit_seen": true, "usual": 0.45, "usual_p90": 0.81},
              "rear": {"full_deg": 3.1, "grip_g": 1.37, "aero_per_ms2": 0.000134, "limit_seen": true, "usual": 0.41, "usual_p90": 0.66}}}
```

Mesurés sur la course, sans rien savoir de la voiture (méthode : `car.py`). `full_deg` est la **dérive complète** d'un essieu : l'angle où son pneu ne tient pas davantage. C'est l'unité de l'équilibre. `grip_g` : son adhérence à basse vitesse, en g. `aero_per_ms2` : l'appui, en part du poids par (m/s)², pour la voiture et pour chaque essieu (sur le poids qu'il porte ; négatif quand l'air le soulève). Il se lit sur la hauteur de caisse, qui baisse avec la vitesse (`aero_source` : `ride height`). Un fichier d'avant 1.4 n'a pas ces hauteurs, et un circuit tout plat ne permet pas de les lire : l'appui est alors deviné à l'adhérence qui monte avec la vitesse, le même devant et derrière (`grip`), et `grip_g` peut alors être jusqu'à 30 % trop haut. `limit_seen` à `false` : cet essieu est resté loin de sa limite toute la course ; son pneu (`full_deg`, `grip_g`) est repris à celles de mes autres courses qui l'ont montrée, nommées dans `races`, ou est un minimum si `races` est vide. `usual` et `usual_p90` : mon ordinaire en virage, en part de cette dérive (médiane et neuvième décile). Un `usual_p90` au-dessus de 1 à l'avant dit que je braque souvent plus que le pneu ne peut donner, même si c'est mon habitude. `bent_deg` : le travers de la voiture en ligne droite, après un choc ; il est retiré avant tout jugement. `source` vaut `other races` quand la course compte moins d'une minute de virage, ou n'a montré la limite d'aucun essieu : les repères sont alors la médiane de `races`, mes autres courses avec la même voiture (le fichier est refait quand elles changent). `source` vaut `wet race` quand la piste était mouillée (1.8) : la course se juge sur elle-même, même courte, et ne prête rien aux autres. `source` et `measured` à `null` : ni l'un ni l'autre, l'équilibre n'est pas jugé.

**La piste change en pleine course** (1.7) : un pneu mouillé ne tient ni autant, ni au même angle. Les périodes comparées d'`analyse.json`, puis chaque tranche entre elles, ont donc leurs propres repères et leur propre freinage maximal. L'état change toujours entre deux gestes : au premier instant où je suis à fond en ligne droite. `source` vaut alors `part of the race` et `measured` donne les repères des périodes comparées. Rien n'est emprunté à mes autres courses ni ne leur est prêté. Un état de moins d'un tour n'est pas mesuré : il garde ses gestes aux pédales, sans équilibre, avec `at_limit` à `null`.

### `techniques` : ce que je fais, moment par moment

Le moteur de détection (`techniques.py`) lit ensemble frein, accélérateur, volant et mouvements de la voiture, et nomme ce qu'il voit. Il ne juge pas si c'est bien. Les pages de l'appli et la vidéo lisent cette liste ; aucune ne redétecte. Théorie, critères et sources : [Lire mon pilotage dans la télémétrie](https://claude.ai/artifact/Ld2sLuw6yZ2JzzH4ovvzKi).

```json
{"kind": "trail_braking", "track": "brake", "lap": 3, "corner": "V1", "start_s": 303.9, "end_s": 304.4, "start_m": 205.1,
 "measures": {"peak_pct": 74.6, "time_to_peak_s": 0.3, "reapplied": 0, "decel_g": 1.35, "at_limit": true,
              "brake_at_turn_in_pct": 58.2, "release_vs_max_load_s": -0.7}}
```

| `track` | `kind` | Nom affiché | Quand |
|---|---|---|---|
| `brake` | `straight_braking` | Freinage en ligne | frein avant que la voiture tourne |
| | `trail_braking` | Trail braking | frein gardé au moins 0,25 s en tournant, en le relâchant progressivement (pression moyenne sous 80 % de la plus forte en tournant) |
| | `corner_braking` | Freinage en virage | frein gardé ou appuyé en tournant, sans relâchement progressif |
| | `light_braking` | Petit freinage | moins de 35 % de pression et moins de 1 s, hors virage |
| `throttle` | `clean_throttle` | Reprise franche | de la fin du frein à la pleine charge (tenue 0,3 s) sans redescendre |
| | `hesitant_throttle` | Reprise hésitante | l'accélérateur redescend d'au moins 15 points en route |
| | `lift` | Lever de pied | l'accélérateur quitte la pleine charge, sans frein |
| | `coasting` | Roue libre | ni frein ni accélérateur pendant au moins 0,25 s |
| `balance` | `understeer` | Sous-virage | l'avant **glisse** (plus bas), nettement plus que l'arrière (10 points) |
| | `oversteer` | Survirage | l'arrière **glisse** sans que l'avant glisse bien davantage, ou volant à l'opposé du virage pendant que l'arrière part |
| | `four_wheel_drift` | Glisse des quatre roues | pendant 0,95 s ou plus, l'avant **et** l'arrière dépassent ensemble mon ordinaire (au moins 35 % du chemin jusqu'à la glisse, 90 % au plus fort), sans contre-braquage pendant ni dans les 0,5 s : toute la voiture dérive (four-wheel drift), le plus souvent tenue à l'accélérateur (`mean_throttle_pct`). Remplace les survirages et sous-virages qu'elle contient |
| | `brake_release_rotation` | Rotation au lâcher de frein | pendant un trail braking et jusqu'à 0,3 s après, la voiture tourne au moins 0,4 s avec au plus 60 % du volant qu'il me faut d'habitude pour cette courbe (au plus fort, il en manque 12 % de la dérive complète de l'avant), l'arrière glissant plus que la force du moment ne le demande, sans partir, et sans que je contre-braque dans les 0,5 s. Remplace le survirage qu'elle contient |
| | `spin` | Tête-à-queue | un survirage qui finit à plus de 45° de la trajectoire |
| | `partial_wheel_lock` | Début de blocage | au frein, une roue au moins 18 % plus lente que la voiture pendant 0,1 s, son retard normal au freinage retiré : elle tourne encore, cela ne se voit pas forcément. Mesure à regarder quand elle revient (même roue, même virage) ; pas affichée seule |
| | `wheel_lock` | Blocage de roue | la même chose, roue au moins 50 % plus lente que la voiture, retard normal compris |

- Un freinage qui commence en ligne et se prolonge en tournant donne deux moments qui se suivent (`straight_braking` puis `trail_braking`), avec les mêmes mesures.
- « Tourner » se lit dans la force latérale, pas dans le tronçon : un tronçon contient parfois plusieurs virages. Un virage commence à 25 % de sa force la plus forte ; la secousse d'un vibreur, au-delà de mon maximum, n'y compte pas.
- **Un essieu glisse** quand sa dérive dépasse mon neuvième décile à l'avant (1,6 fois cet écart à l'arrière), jamais sous 60 % de sa dérive complète. Au-delà de 100 %, il glisse toujours, même si c'est mon habitude : un défaut constant ne devient pas normal. Aucun réglage par voiture ni par circuit.
- Sous une minute de virage au total, les repères viennent de mes autres courses avec la voiture ; à défaut, de cette course dès 10 s de virage ; sinon l'équilibre n'est pas détecté.
- Un survirage où `max_rear_slip_deg` reste sous 75 % du `full_deg` de l'arrière est une glisse légère, peu sûre (un tiers des annonces sur une monoplace légère à l'examen) : il reste dans les données, aucun écran ne l'affiche.
- Le coup de gaz du rétrogradage n'est pas une reprise : celui de la voiture n'est pas dans ma pédale, le mien se donne frein appuyé.
- Seuls les tours de la course comptent, au-dessus de 40 km/h et sur la piste. `techniques` vaut `null` dans un fichier relu en 1.0 : à recalculer.

## Historique des versions

- `iretro.telemetrie` 1.5 : `throttle` est ma pédale, et non plus ce que reçoit le moteur. `iretro.pilotage` 1.11 : mêmes règles, jugées sur elle (30/12/2026). Les `.ibt` encore là sont relus ; un fichier plus ancien garde l'accélérateur du moteur.
- `iretro.pilotage` 1.10 : trail braking jugé depuis la pression la plus forte, et un vibreur ne recule plus le début du virage (30/12/2026).
- `iretro.pilotage` 1.9 : un passage où iRacing m'a compté un incident n'est plus propre (29/12/2026).
- `iretro.pilotage` 1.8 : une course mouillée (`conditions.wet_track_pct` de `course.json`) n'emprunte ni ne prête ses repères, `car.source` `wet race` (28/12/2026). Au sec, rien ne change.
- `iretro.pilotage` 1.7 : quand la piste change en pleine course, `techniques` jugé à part dans chaque état, `car.source` `part of the race` (28/12/2026). Sur une piste constante, rien ne change.
- `iretro.telemetrie` 1.4 : hauteur de caisse aux quatre roues. `iretro.pilotage` 1.6 : appui de chaque essieu et `limit_seen` dans `car` (25/12/2026). Les `.ibt` encore là sont relus ; un fichier plus ancien garde son appui unique.
- `iretro.pilotage` 1.5 : `corners[].usual` (25/12/2026).
- `iretro.telemetrie` 1.3 : charge verticale, inclinaison, revêtement, `vehicle`. `iretro.pilotage` 1.4 : équilibre jugé par la dérive de chaque essieu, `car`, `grip` (24/12/2026). Les noms et les champs de `techniques` n'ont pas changé ; le lot refait les courses dont les `.ibt` sont encore là, les autres gardent leurs voies et supposent une piste plate.
- `iretro.pilotage` 1.2 : une perte de contrôle restée sur la piste n'est plus un passage propre (22/12/2026).
- `iretro.telemetrie` 1.2 : compteur de points d'incident. `iretro.pilotage` 1.3 : même contenu, pour que le lot relise les `.ibt` des courses déjà analysées (23/12/2026).
- `iretro.telemetrie` 1.1 : rotation, vitesses dans l'axe et en travers, vitesse et pression de frein de chaque roue. `iretro.pilotage` 1.1 : `techniques` (21/12/2026).
- `iretro.telemetrie` 1.0, `iretro.pilotage` 1.0 : premières versions (19/12/2026).

## Limites

Vérifiée sur des `.ibt` synthétiques écrits au format du SDK, et sur quatre vrais `.ibt` publics (Red Bull Ring, avril 2023 : course contre l'IA, essais en ligne et hors ligne, fixtures du projet itelem) : lecture identique à pyirsdk sur les 267 voies, session de course isolée, rattachement par circuit et date, tours et virages cohérents (épingle du Remus à 59 km/h en 1re, freinage à 55-80 %). Ces fichiers ne contiennent qu'un tour lancé chacun : la comparaison meilleur contre pire n'a été vérifiée que sur la télémétrie synthétique. Les techniques aux pédales sont réglées sur mes deux premières vraies courses avec télémétrie (Ray FF1600 à Oulton Park, 21/12/2026). L'équilibre est jugé sur des voitures simulées jamais vues, sur ces deux courses sur quatre courses en GR86 et sur quinze séances avec six autres voitures : résultats et limites dans [connaissances-appliquees.md](connaissances-appliquees.md#changer-de-voiture). Le `.ibt` ne contient que ma voiture : pas de comparaison de pédales avec les autres pilotes.

## Vidéo de contrôle des techniques

`python -m iretro.telemetrie.controle <course> --extraits 350-400 446-457.5` (`iretro/telemetrie/controle.py`) écrit dans `iRacingRetro/essais/controle-pilotage/` une vidéo à part avec le volant, les pédales, et les techniques qui défilent, pour juger la détection à l'œil après un réglage de seuil. Les extraits se donnent en secondes de session. La vidéo brute n'est pas modifiée. Outil de réglage : l'affichage dans l'appli reste à définir.
