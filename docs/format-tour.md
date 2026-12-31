# `driven_lap.json` et `seen_laps.json` : un tour vu de près, à poser sur la carte

Format `iretro.driven-lap`, version **1.1**. Schéma : [schemas/driven-lap.schema.json](schemas/driven-lap.schema.json). Un tour y est une trajectoire en mètres, avec ce que le pilote fait des pédales, ses rapports et ses techniques. Deux fichiers par course, un seul format, un seul programme par fichier :

| Fichier | Écrit par | Contient |
| --- | --- | --- |
| `courses/<course>/driven_lap.json` | `iretro.driven_lap`, étape `tour` du lot | mon meilleur tour, avec toutes mes données (`data: "all"`) |
| `courses/<course>/seen_laps.json` | `iretro.seen_laps` | des tours tirés seulement de ce qu'un replay donne de n'importe quelle voiture (`data: "any_car"`) : un pilote plus rapide, et le mien, pour vérifier que la lecture tombe juste, ou pour le montrer quand la course n'a pas de télémétrie |

```
python -m iretro.driven_lap iRacingRetro\courses\<course>     une course
python -m iretro.driven_lap --tout                            toutes les courses qui ont une télémétrie
python -m iretro.seen_laps iRacingRetro\courses\<course>      le tour du plus rapide, lu dans le replay (ouvre iRacing)
```

`iretro.driven_lap` lit `course.json`, `telemetrie.json.gz` (à partir de la 1.3 pour les bords), `pilotage.json` et l'en-tête de la trace, qui dit où est le circuit. Sans télémétrie, rien n'est écrit (code de retour 2) : l'appli montre alors mon tour de `seen_laps.json`, s'il y est. Sans tour propre, `laps` est vide. L'appli le montre dans « Une course » (`driving` de la vue, [api.md](api.md)).

## Le repère

- **Avancement** : la position qu'iRacing donne sur le tour (`LapDistPct`) fois la longueur du circuit, en mètres depuis la ligne. C'est le même nombre au même endroit de la piste pour toutes les voitures : deux tours se comparent donc point par point.
- **Place** : `x_m` vers l'est, `y_m` vers le nord, en mètres depuis `track.origin`, la latitude et la longitude qu'iRacing donne comme celles du circuit (`TrackLatitude`, `TrackLongitude`). Le même point dans un .ibt et dans un replay. Conversion : `iretro.track_frame.plane`.

## Le contenu

```json
{"format": "iretro.driven-lap", "version": "1.1", "race": "rf_1600_oulton_park9",
 "computed": {"at": "2026-12-30T08:00:00+0100", "tool": "59a9cbc"},
 "track": {"id": 180, "name": "Oulton Park Circuit", "config": "International", "length_m": 4286.5, "origin": [53.180009, -2.612779]},
 "step_m": 2.0,
 "laps": [{"car_idx": 9, "me": true, "data": "all", "lap": 4, "start_s": 409.55, "time_s": 104.828,
           "t_s": [0.0, 0.041], "x_m": [120.4, 120.9], "y_m": [310.2, 308.3], "speed_kmh": [174.6, 174.9],
           "throttle": [1.0, 1.0], "brake": [0.0, 0.0], "steering_deg": [1.2, 1.1],
           "phases": [{"kind": "throttle", "from_m": 0.0, "to_m": 118.4}, {"kind": "braking", "from_m": 118.4, "to_m": 176.0}],
           "gears": [{"gear": 4, "from_m": 0.0, "to_m": 191.6}],
           "techniques": [{"kind": "straight_braking", "corner": "V1", "from_m": 118.4, "to_m": 176.0, "duration_s": 1.21, "measures": {}}]}]}
```

- `time_s` : le temps officiel d'iRacing (`temps_officiel_s` de `course.json`), celui que toute l'appli montre ; à défaut, celui que mesure le replay. `t_s`, le temps depuis la ligne, finit à ce temps-là.
- Les colonnes (`t_s` à `steering_deg`) ont une valeur tous les `step_m` mètres. `null` là où elle n'est pas connue ; toute la colonne à `null` quand rien n'en est connu.
- `phases` se suivent sans trou, de la ligne à la ligne. `gears` : le point mort d'un changement de rapport compte avec le rapport d'avant.
- `techniques` : celles de `pilotage.json` ([format-telemetrie.md](format-telemetrie.md)), ramenées à l'avancement. Leur nom affiché n'est pas dans le fichier : la vue le pose (`formats.telemetrie.TECHNIQUES`).
- `video` : le film de ce tour, `{"path", "start_s", "end_s"}` : son chemin relatif à `iRacingRetro/`, et le temps de session de sa première et de sa dernière image. Vu de derrière la voiture, par la même caméra Chase d'iRacing que mes courses : l'appli le met à côté du mien. C'est `seen_lap-<voiture>-<tour>.mp4`, dans le dossier de la course : une image tous les soixantièmes de seconde, 5 s avant la ligne et 5 s après, le son, une image entière par seconde pour y sauter vite. `null` s'il n'a pas été filmé : le mien se lit alors dans la course entière. Le film de mon tour est fait à part, et gardé quand `driven_lap.json` est recalculé pour le même tour.
- Jamais de nom de pilote : `car_idx` suffit.

### Les phases

| `kind` | Quand |
| --- | --- |
| `throttle` | le pilote appuie sur l'accélérateur ou le tient, même en partie |
| `off_throttle` | il le relâche, d'au moins 15 points ou jusqu'en bas, jusqu'à ce qu'il appuie de nouveau |
| `braking` | il freine : toute technique de freinage sauf le trail braking |
| `trail_braking` | il relâche le frein en tournant |
| `null` | l'accélérateur n'est pas connu |

Un changement est daté du début du geste, pas du moment où le seuil est franchi. Une phase de moins de 0,1 s se fond dans celle d'avant : c'est un coup d'accélérateur en rétrogradant, ou deux pédales qui se croisent.

### Écrire le tour d'un autre pilote

`iretro.driven_lap.driven_lap(ch, length_m, lap, techniques, origin)` fait ce calcul pour n'importe quel pilote : `lap` est son tour dans `course.json`, et `ch` contient ses voies, nommées comme celles de `telemetrie.json.gz` (`t`, `lap_pct`, `lat` et `lon` ou `x_m` et `y_m`, `speed_kmh`, `throttle`, `brake`, `gear`, `steering_deg`), avec `None` où on ne sait pas. Une pédale connue en tout ou rien se donne en 0 et 1. Ainsi deux tours ne diffèrent à l'écran que par leurs voies, jamais par leur calcul.

### Vérifier la lecture d'un autre pilote

`python -m iretro.driven_lap.agreement iRacingRetro\courses\<course>` compare les deux lectures de mon meilleur tour : la mienne (`driven_lap.json`) et celle tirée du seul replay (`seen_laps.json`, où `python -m iretro.seen_laps … --controle` l'écrit). Distance entre les deux trajectoires, écart de vitesse et de pédales, puis chaque phase, chaque rapport et chaque technique : à combien de mètres, manqués et en trop. Ce que vaut la lecture sur ma voiture dit ce qu'elle vaut sur celle d'un autre, dont personne n'a la vérité.

## Les bords de la piste

`circuits/<id>/edges.json` : format `iretro.track-edges`, version **1.0**. Schéma : [schemas/track-edges.schema.json](schemas/track-edges.schema.json). `left` et `right` sont les deux bords dans le sens de la course, un point `[est, nord]` tous les `step_m` mètres environ, dans le même repère.

iRacing ne donne la place des bords nulle part. `source` dit d'où ils viennent :

- `my_laps` : de la télémétrie de mes courses sur ce circuit (les 20 plus récentes). Elle dit sur quel revêtement est le centre de ma voiture ; là où il passe de la route à la ligne blanche, au vibreur ou à l'herbe, le bord est connu à 0,1 m près et `left_line` ou `right_line` est vrai. Ailleurs (la plus grande partie du tour), le point dit seulement jusqu'où je roule d'habitude, 19 fois sur 20, plus la moitié de la voiture. L'appli ne trace alors aucun bord net.
- `camera` : vus d'au-dessus dans le replay. Ils valent mieux : `iretro.driven_lap` ne les remplace jamais.

Mesuré le 30/12/2026 : un pneu qui touche le vibreur (`TireLF_RumblePitch`) situe le même bord 0,2 m plus loin, sans rien apprendre de plus, donc la télémétrie gardée suffit. Et deviner les bords jamais touchés en leur donnant une largeur constante se trompe de 1,3 m une fois sur deux à Oulton Park (jugé contre les lignes blanches lues dans la vidéo) : ils ne sont pas devinés.

## La photo du circuit

`circuits/<id>/photo.json` : format `iretro.track-photo`, version **1.0**. Schéma : [schemas/track-photo.schema.json](schemas/track-photo.schema.json). La carte la pose sous la trajectoire, à la place de la piste dessinée d'après les bords : la vraie route, ses lignes blanches et ses vibreurs, au bon endroit.

La grande photo vient de la brique qui filme le replay d'en haut, circuit vide : le nord en haut, avec la place de son coin en haut à gauche (`left_m`, `top_m`) et sa finesse (`m_per_px`) dans le repère ci-dessus. La course dit de quel circuit il s'agit :

```
python -m iretro.driven_lap.photo photo.jpg photo.json iRacingRetro\courses\<course>
```

`pictures` : tout le circuit d'abord (`whole.webp`, 0,8 m par pixel), puis des carrés de 1024 pixels à 0,2 et à 0,1 m par pixel, dans `photo/<instant de la photo>/`. Une photo refaite a donc des chemins neufs : l'ancienne sert jusqu'à ce que la nouvelle soit entière, et un navigateur qui a gardé des images ne les mélange pas. L'appli ne charge que ceux qu'elle montre, à la finesse de l'écran. Un endroit resté noir dans la grande photo n'a pas été filmé : il est transparent, d'un bord qui s'efface sur 5 m. Le Red Bull Ring tient en 98 images, 3,5 Mo.

Cette image est celle d'iRacing : elle reste sur le PC et sur la page web privée, jamais dans le dépôt. Les tests en dessinent une.

Historique : première version (30/12/2026) ; 1.1 : `laps[].video` (30/12/2026).
