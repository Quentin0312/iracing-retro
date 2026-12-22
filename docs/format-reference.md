# `reference_gap.json` : le temps perdu par virage face à un pilote plus rapide

Format `iretro.reference-gap`, version **1.0**. Schéma : [schemas/reference-gap.schema.json](schemas/reference-gap.schema.json). Écrit par `iretro.reference`, un fichier par course : `iRacingRetro/courses/<course>/reference_gap.json`.

```
python -m iretro.reference iRacingRetro\courses\<course>     une course
python -m iretro.reference --tout                            toutes les courses analysées
```

Brique indépendante : elle lit `course.json` (tours propres, modèle des voitures) et `analyse.json` (temps de chaque pilote dans chaque virage). Elle n'ouvre ni le replay ni la trace, donc elle marche sur toute course déjà analysée. Le lot du soir ne la lance pas encore et l'appli ne l'affiche pas : l'affichage se discute d'abord avec Quentin.

## La référence

Décision de Quentin du 22/12/2026 : un pilote de ma course, environ 1 s plus rapide au tour, sur la même voiture. On compare les **meilleurs tours propres** et on prend, parmi les pilotes plus rapides que moi, celui dont l'écart est le plus proche de 1 s (`target_gap_s`). Il n'y a donc pas de cas « personne à 1 s » : la règle prend le plus proche et `gap_s` dit l'écart réel.

- Même voiture : même modèle (`voiture_id`), ou même classe si le modèle est inconnu.
- Assez de données : un pilote dont on connaît le temps habituel dans au moins trois virages sur quatre passe avant les autres. Celui qui a abandonné après un seul tour rapide n'est pris qu'à défaut.
- Personne de plus rapide : `kind` vaut `my_best_lap`, et je suis comparé à mon meilleur tour **de cette course** (pas encore à celui de mes autres courses sur ce circuit).
- Aucun tour propre de ma part : `reference` est `null` et les écarts aussi.

## Contenu

```json
{"format": "iretro.reference-gap", "version": "1.0", "race": "rf_1600_oulton_park8",
 "computed": {"at": "2026-12-22T01:20:00+0100", "tool": "59a9cbc"}, "target_gap_s": 1.0,
 "me": {"car_idx": 9, "name": "Moi", "best_lap": {"n": 6, "time_s": 104.926}},
 "reference": {"kind": "driver", "car_idx": 7, "name": "Rapide", "best_lap": {"n": 6, "time_s": 103.868}, "gap_s": 1.058},
 "corners": [{"id": "V2", "name": "V2", "my_clean_passes": 4, "ref_clean_passes": 5,
              "my_median_s": 14.515, "ref_s": 14.224, "loss_s": 0.291,
              "my_best_lap_s": 14.286, "ref_best_lap_s": 14.104, "best_lap_loss_s": 0.182}],
 "worst_corners": ["V2", "V3", "V6"]}
```

Deux mesures par virage, positives quand je perds du temps :

- `loss_s` : **d'habitude**. Mon temps médian moins le sien, sur les passages propres (au moins 2 chacun, sinon `null`). Un passage raté isolé ne la change pas. Elle classe les virages.
- `best_lap_loss_s` : **au meilleur tour**. Mon meilleur tour propre contre le sien, virage par virage. Les virages couvrent tout le tour : leur somme est l'écart au tour (`gap_s`), à quelques millièmes près.

Les deux peuvent se contredire : un pilote plus rapide sur un tour peut l'être moins d'habitude (trafic, régularité). `worst_corners` donne au plus trois virages où `loss_s` vaut au moins 0,1 s, du plus coûteux au moins coûteux.

Un « virage » est un tronçon du tour, ligne droite suivante comprise ([format-analyse.md](format-analyse.md#découpage-en-virages)) : une mauvaise sortie se paie donc dans le virage qui l'a causée.
