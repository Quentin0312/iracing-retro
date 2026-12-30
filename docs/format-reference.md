# `reference_gap.json` : moi face à un pilote plus rapide, mètre par mètre et virage par virage

Format `iretro.reference-gap`, version **1.2**. Schéma : [schemas/reference-gap.schema.json](schemas/reference-gap.schema.json). Écrit par `iretro.reference`, un fichier par course : `iRacingRetro/courses/<course>/reference_gap.json`.

```
python -m iretro.reference iRacingRetro\courses\<course>     une course
python -m iretro.reference --tout                            toutes les courses analysées
```

Brique indépendante : elle lit `course.json` (tours propres, modèle des voitures), `analyse.json` (temps de chaque pilote dans chaque virage) et `positions.json.gz` (avancement de chaque voiture). Elle n'ouvre ni le replay ni la trace, donc elle marche sur toute course déjà analysée. L'analyse du soir la lance après l'analyse de performance (étape `comparaison`). L'appli la montre dans « Une course » (`race_view.reference`, [api.md](api.md)).

Historique : **1.2** ajoute `speed` à chaque virage ; **1.1** ajoute `lap_gap` et, par virage, ses bornes, l'entrée et la sortie, le début de freinage et les vitesses des deux pilotes. Un fichier plus ancien relu reçoit `null` pour ces champs ; la prochaine analyse le réécrit.

## La référence

Décision de Quentin du 22/12/2026 : un pilote de ma course, environ 1 s plus rapide au tour, sur la même voiture. On compare les **meilleurs tours propres** et on prend, parmi les pilotes plus rapides que moi, celui dont l'écart est le plus proche de 1 s (`target_gap_s`). Il n'y a donc pas de cas « personne à 1 s » : la règle prend le plus proche et `gap_s` dit l'écart réel.

- Même voiture : même modèle (`voiture_id`), ou même classe si le modèle est inconnu.
- Assez de données : un pilote dont on connaît le temps habituel dans au moins trois virages sur quatre passe avant les autres. Celui qui a abandonné après un seul tour rapide n'est pris qu'à défaut.
- Personne de plus rapide : `kind` vaut `my_best_lap`, et je suis comparé à mon meilleur tour **de cette course** (pas encore à celui de mes autres courses sur ce circuit).
- Aucun tour propre de ma part : `reference` est `null` et les écarts aussi.
- La piste change en pleine course (pluie, piste qui sèche) : tours et passages ne comptent que dans les périodes comparées d'`analyse.json` ([format-analyse.md](format-analyse.md#conventions)). Sans tour propre de ma part dans ces périodes, les meilleurs tours de toute la course désignent encore un pilote plus rapide ; s'il n'y en a pas, `reference` est `null`.

## Contenu

```json
{"format": "iretro.reference-gap", "version": "1.2", "race": "rf_1600_oulton_park8",
 "computed": {"at": "2026-12-24T20:40:00+0100", "tool": "59a9cbc"}, "target_gap_s": 1.0,
 "me": {"car_idx": 9, "name": "Moi", "best_lap": {"n": 3, "time_s": 104.926}},
 "reference": {"kind": "driver", "car_idx": 7, "name": "Rapide", "best_lap": {"n": 6, "time_s": 103.868}, "gap_s": 1.058},
 "lap_gap": {"my_start_s": 258.912, "ref_start_s": 569.4,
             "lap_pct": [0.0, 0.00233, 0.00466], "gap_s": [0.0, -0.002, -0.004],
             "my_speed_kmh": [168.1, 169.4, 170.6], "ref_speed_kmh": [169.0, 170.2, 171.3]},
 "corners": [{"id": "V3", "name": "V3", "start_pct": 0.31, "apex_pct": 0.388, "end_pct": 0.45,
              "my_clean_passes": 5, "ref_clean_passes": 5,
              "my_median_s": 17.448, "ref_s": 17.19, "loss_s": 0.258, "entry_loss_s": 0.324, "exit_loss_s": -0.066,
              "my_best_lap_s": 17.413, "ref_best_lap_s": 16.949, "best_lap_loss_s": 0.464,
              "best_lap_entry_loss_s": 0.45, "best_lap_exit_loss_s": 0.014,
              "my_brake_m": 132.3, "my_brakings": 5, "my_min_speed_kmh": 94.9, "my_exit_speed_kmh": 161.4,
              "ref_brake_m": 122.1, "ref_brakings": 5, "ref_min_speed_kmh": 86.8, "ref_exit_speed_kmh": 160.8,
              "speed": {"from_m": -155.0, "step_m": 5.0, "my_kmh": [181.2, 181.9], "ref_kmh": [181.0, 182.1]}}],
 "worst_corners": ["V2", "V3", "V6"]}
```

Un écart est positif quand je perds du temps. Un « virage » est un tronçon du tour, ligne droite suivante comprise ([format-analyse.md](format-analyse.md#découpage-en-virages)) : une mauvaise sortie se paie donc dans le virage qui l'a causée. L'**entrée** va du début du tronçon au point le plus lent, la **sortie** de là à la fin de la ligne droite qui suit. Les deux sont toujours données ensemble avec le virage entier : une entrée gagnée qui coûte la sortie se voit.

### Au meilleur tour : `lap_gap`, `best_lap_*`

Mon meilleur tour propre contre le sien. `gap_s` est le temps perdu depuis la ligne, un point tous les 10 m environ : il monte là où je perds, il descend là où je gagne. Son dernier point est l'écart au tour, à 0,01 s près de l'écart officiel (`gap_s` de `reference`), et la somme des `best_lap_loss_s` est ce même point : aucune perte n'est comptée deux fois ni oubliée. `my_start_s` et `ref_start_s` situent les deux tours dans la course, donc dans la vidéo. `null` face à moi-même, sans positions, ou si un des deux tours a un trou de données.

### D'habitude : `loss_s`, freinage, vitesses

Un tour ne fait pas une habitude. `loss_s` est mon temps médian moins le sien, sur les passages propres (au moins 2 chacun, sinon `null`) : un passage raté isolé ne le change pas. Il classe les virages. `entry_loss_s` et `exit_loss_s` partagent ce même temps, selon la différence habituelle entre entrée et sortie ; leur somme est exactement `loss_s`.

- `*_brake_m` : début du freinage, en mètres avant le point le plus lent, médiane des passages propres. `null` si on ne le voit pas dans au moins la moitié d'entre eux (`*_brakings` dit dans combien) : le pilote passe alors sans vrai freinage.
- `*_min_speed_kmh`, `*_exit_speed_kmh` : vitesse la plus basse du virage, vitesse au bout de la ligne droite qui suit.
- `speed` : nos vitesses au même endroit, un point tous les `step_m` mètres depuis `from_m` (négatif : avant le point le plus lent). La courbe commence un peu avant le premier des deux freinages et s'arrête après le point le plus lent, à 0,7 fois cette distance. Chaque point est la médiane des passages propres.

Le meilleur tour et l'habitude peuvent se contredire : un pilote plus rapide sur un tour peut l'être moins d'habitude (trafic, régularité). `worst_corners` donne au plus trois virages où `loss_s` vaut au moins 0,1 s, du plus coûteux au moins coûteux.

## Ce que valent ces mesures

Tout vient de l'avancement des voitures, environ quatre fois par seconde (`iretro/perf/driving.py`). Mesuré le 24/12/2026 en gardant une image sur seize d'enregistrements complets, donc dans les conditions de la trace :

| Mesure | Comparée à | Résultat |
|---|---|---|
| Instant d'un passage | ma télémétrie, Ray FF1600 à Oulton Park | 0,3 ms d'écart médian (2 ms sans `frame_clock`) |
| Début de freinage d'un **autre** pilote | ses feux stop, GR86 au Red Bull Ring | 64 sur 66 retrouvés, aucun en trop ; dispersion médiane 1,1 m, 3,3 m neuf fois sur dix |
| Vitesse la plus basse, vitesse de sortie | ma télémétrie, 6 courses (Ray FF1600 et GR86) | 1 km/h et 0,2 km/h d'écart médian ; 3 et 1 km/h neuf fois sur dix, 5 et 1,4 km/h au pire |
| Vitesse tout au long du virage (`speed`) | ma télémétrie, 6 courses (Ray FF1600 et GR86) | 0,8 km/h d'écart médian ; 2,2 km/h neuf fois sur dix, 6,6 au pire |
| Mon début de freinage | ma télémétrie, 2 courses de Ray FF1600 | 102 sur 104, aucun en trop ; 1,3 m, 4,6 m neuf fois sur dix |

- Le début de freinage est vu 0,08 à 0,13 s après l'appui sur la pédale (4 m en GR86, 6,5 m en Ray), le temps que la voiture ralentisse. Le décalage est le même pour deux pilotes de la même voiture : leur **différence** est juste, la valeur seule est en retard. Ne pas la comparer à `pilotage.json`.
- Un freinage qui fait perdre moins de 18 km/h ne se distingue pas d'un lever de pied : il n'est pas donné.
- Au-delà de 10 km de tour (Nordschleife, Le Mans), l'arrondi de `positions.json.gz` rendrait le début de freinage faux de plus de 5 m : `null`, tout le reste est donné.
- La vitesse la plus basse est celle de l'avancement le long du circuit : un pilote qui passe large avance moins vite que sa voiture ne roule. L'**écart** entre deux médianes est juste à 1 km/h près, 4,4 km/h au pire (49 paires de courses face à la télémétrie ; le pire est au Red Bull Ring, 1,3 km/h au plus à Oulton Park). À partir de 4 km/h, son sens est toujours bon ; en dessous, il ne compte pas. Même résultat face à la vraie vitesse d'un autre pilote, reconstruite avec sa trajectoire : 1,3 km/h d'erreur au plus dans les cinq virages mesurés. Au bout de la ligne droite, cet effet disparaît.
- La **fin** du freinage n'est pas donnée : 0,2 s de dispersion. La durée d'un freinage et le trail braking d'un autre pilote demandent le [relevé pris pendant le filmage](format-car-frames.md) ([connaissances-appliquees.md](connaissances-appliquees.md#son-trail-braking)).
- Rien ici ne dit quoi faire. À vitesse et freinage différents, deux pilotes peuvent valoir le même temps.
