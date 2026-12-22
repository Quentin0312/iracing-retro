# Météo et piste

Lire cette page pour afficher ou interpréter la météo, comparer deux courses, ou expliquer un écart de chrono par les conditions. Certitude : voir [README](README.md#degrés-de-certitude).

## Température

| Ce qui chauffe | Effet | Certitude |
|---|---|---|
| **Piste** | Souvent moins d'adhérence une fois les pneus chauds ; plus d'usure ; mise en température plus rapide | [admis] |
| **Air** | Moins dense : moins de traînée et d'appui, moteur atmosphérique moins puissant | [établi] |

- De 10 à 35 °C, la densité de l'air baisse de 8 % ([université de Leicester](https://journals.le.ac.uk/index.php/pst/article/download/5152/5034/20334)). **[établi]**
- **Pour une FF1600** : moins de puissance, en partie compensée par moins de traînée. Calcul entre 10 et 35 °C d'air : environ 0,2 s perdue et 3 km/h de moins **par ligne droite de 600 m**, si la puissance suit la densité ; donc quelques dixièmes au tour. La part de la piste n'est pas chiffrée. **[déduit]**
- iRacing calcule la température de la piste en couches, avec soleil, ombre et passage des voitures ([iRacing](https://www.iracing.com/?p=244840)). Elle change pendant la course et d'un virage à l'autre : une moyenne cache une part de l'effet. **[établi]**
- Aucun barème fiable « tant de secondes par degré » : il dépend du circuit, de la voiture et du pneu. Le mesurer sur beaucoup de courses, ou s'abstenir.

## Vent

- Le vent s'ajoute à la vitesse de l'air sur la voiture. De face : pointe plus basse, plus d'appui, freinage aidé. De dos : l'inverse. De côté : la voiture dérive, surtout en courbe rapide. **[établi]**
- **Pour une FF1600**, sur une ligne droite, sortie de virage à 108 km/h : **[déduit]**

| Vent | 300 m | 600 m | 900 m |
|---|---|---|---|
| 2 m/s (7 km/h) de face | +0,04 s | +0,12 s, −3 km/h | +0,21 s |
| 5 m/s (18 km/h) de face | +0,12 s | +0,30 s, −7 km/h | +0,53 s |
| 5 m/s de dos | −0,10 s | −0,26 s, +7 km/h | −0,46 s |

- **Sur un tour, le vent ne s'annule pas tout à fait** : on perd un peu plus de face qu'on ne gagne de dos, et tout dépend de l'orientation des longues lignes droites.
- **Conséquence pour les comparaisons** : entre deux courses, un écart de quelques dixièmes dans une ligne droite ou de quelques km/h en pointe peut venir du seul vent. Le comparer à la direction de la ligne droite avant de parler de sortie de virage.
- **Convention** : une direction de vent se donne par sa **provenance** (vent du nord = vient du nord). Vérifier le sens de la donnée iRacing avant de dessiner une flèche. **[établi]** pour l'usage météo.

## Gomme et propreté

- **Trajectoire gommée** : les voitures déposent de la gomme, l'adhérence monte sur la ligne au fil de la session (sur le sec). **[établi]**
- **Hors trajectoire** : poussière et billes de gomme (marbles), adhérence plus basse, et quelques virages pour nettoyer les pneus après y avoir roulé. **[établi]** iRacing simule gomme et billes par petites cellules de piste ([iRacing, 2015](https://www.iracing.com/?p=17294)). Une gomme très chaude peut au contraire devenir glissante (même source).
- **Dans les données** : dépasser ou défendre hors de la ligne coûte de l'adhérence. Le premier tour, sur piste « verte », est plus lent. L'état de gomme au départ dépend de la session : ne pas le supposer identique d'une course à l'autre.

## Pluie

- Moins d'adhérence partout, et surtout **la ligne sèche devient mauvaise** : gomme et bitume poli y glissent. On cherche l'adhérence à côté, souvent plus large à l'entrée et avec une corde tardive ([HP Academy](https://www.hpacademy.com/courses/race-driving-fundamentals/wet-vs-dry-lines-wet-vs-dry-lines/), [Driver61](https://driver61.com/uni/circuit-driving-in-the-rain/)). **[admis]**
- iRacing simule l'eau, son écoulement et la ligne qui sèche ([iRacing](https://www.iracing.com/weather/), [conseils](https://coachdaveacademy.com/tutorials/the-fundamentals-of-wet-weather-driving-in-iracing/)). **[établi]**
- **Gestes** : réduits et progressifs ; des experts disent partir avec 30 à 50 % de moins au premier tour, puis remonter ([entretiens](https://arxiv.org/pdf/2405.02620.pdf)). **[admis]**
- **Aquaplanage** : ne pas freiner ni braquer, lever très peu (Driver61). **[admis]**
- **Pour l'analyse** : une course mouillée ou séchante ne se compare à aucune autre. Tours, points de freinage, lignes et seuils d'habitude changent à chaque tour. La tenir hors des séries de progression, ou la signaler. **[déduit]**

## Heure et lumière

- Soleil bas : éblouissement, repères moins visibles. Nuit : repères perdus, piste plus fraîche. Raisons possibles d'un point de freinage plus tôt sans faute de technique. **[admis]**

## Comparer deux courses

1. Mêmes voiture et circuit, piste sèche dans les deux cas : sinon, ne pas comparer.
2. Écart de température de piste ou de vent important : comparer au plateau plutôt qu'au chrono ([analyse-de-donnees.md](analyse-de-donnees.md)).
3. Ne jamais attribuer un écart à la météo par simple coïncidence. Écrire « piste plus chaude de 12 °C » (un fait), pas « à cause de la chaleur » (une cause).

## Dans l'appli

La météo est affichée comme contexte (vent, températures, pluie), sans conclusion : c'est la bonne règle. Le vent est celui **annoncé** pour la session, pas une mesure. Il n'a d'intérêt que rapporté à l'orientation du circuit, d'où la boussole près de la carte.
