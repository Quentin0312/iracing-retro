# Télémétrie : les canaux, les tracés, la méthode

Ce qu'on enregistre, comment on le lit et comment on en tire une décision, avec n'importe quel logiciel, en vrai ou en simulation. La statistique des tours (moyenne, régularité, tour théorique, références) est dans [analyse-de-donnees.md](analyse-de-donnees.md) ; les gestes eux-mêmes dans [technique-pilotage.md](technique-pilotage.md). Certitude : voir [README](README.md#degrés-de-certitude).

Sommaire : [1. Canaux](#1-les-canaux) · [2. Fréquence et bruit](#2-fréquence-précision-bruit) · [3. Aligner deux tours](#3-aligner-deux-tours) · [4. Lire chaque tracé](#4-lire-chaque-tracé) · [5. Graphiques croisés](#5-graphiques-croisés) · [6. Canaux calculés](#6-canaux-calculés) · [7. Méthode](#7-méthode-dune-séance) · [8. Pièges](#8-pièges) · [Sources](#sources)

## 1. Les canaux

| Famille | Canaux | Ce qu'ils disent |
|---|---|---|
| Pilote | Accélérateur, frein, embrayage, volant, rapport | Les gestes |
| Mouvement | Vitesse, accélérations (longitudinale, latérale, verticale), vitesse de lacet, vitesse latérale | Ce que la voiture en fait |
| Position | GPS ou coordonnées, distance sur le tour, écart à la ligne | Où |
| Roues | Vitesse de chaque roue, pression de frein | Blocage, patinage |
| Suspension | Course des amortisseurs, hauteurs de caisse | Transferts, appui, talonnage |
| Pneus | Températures (surface, cœur, trois points), pressions, usure | Réglage, dégradation |
| Moteur | Régime, températures, débit et niveau d'essence, pression de suralimentation | Mécanique, stratégie |
| Énergie | Charge de batterie, déploiement, récupération | Hybride et électrique |
| Environnement | Températures d'air et de piste, vent, humidité | Contexte |

**Le strict minimum pour analyser un pilote** : vitesse, accélérateur, frein, volant, position. Le reste précise le pourquoi. **[admis]**

- **En vrai**, tout coûte un capteur, et la vitesse vient du GPS ou des roues (fausse quand elles bloquent ou patinent). **En simulation**, les valeurs sont exactes, y compris celles qu'aucun capteur ne mesure bien (dérive, charge du pneu), mais le jeu ne les livre pas toujours, ou pas à la même cadence.
- **Conventions à vérifier avant tout calcul** : unités, signe (volant positif à gauche ou à droite ?), pédale brute ou après aides, frein en pourcentage ou en pression, accélération avec ou sans la gravité, origine de la distance.

## 2. Fréquence, précision, bruit

- **20 Hz suffisent** pour vitesse, accélérateur, frein et volant ; pas pour les amortisseurs ([HP Academy](https://www.hpacademy.com/courses/professional-motorsport-data-analysis/supporting-concepts-frequency-and-logging-rates)). **[admis]** Les suspensions demandent bien plus, souvent 200 Hz et au-delà (usage, sans chiffre dans cette source).
- **Règle générale** : enregistrer au moins deux fois plus vite que le phénomène le plus rapide à voir, dix fois en pratique. **[établi]** pour le facteur deux (théorème d'échantillonnage).
- **À 60 Hz**, une image vaut 0,017 s, soit 0,7 m à 150 km/h. Un geste de 0,1 s n'a que six points.
- **Lisser** : une moyenne glissante retire le bruit et écrase les pointes. Prendre une fenêtre plus courte que le phénomène, centrée (sinon le signal est retardé). Ne jamais dériver un signal brut : la dérivée multiplie le bruit.
- **Accélération latérale sur bosse ou vibreur** : pics sans rapport avec le pilotage.

## 3. Aligner deux tours

- **Par la distance, pas par le temps** : au même instant, deux voitures ne sont pas au même endroit. **[établi]**
- La distance mesurée diffère d'un tour à l'autre (trajectoire, glissement des roues) : la recaler sur le tour entier, ou mieux projeter la position sur une ligne de référence du circuit. Un défaut d'alignement de 5 m fabrique de faux écarts de freinage.
- **Écart cumulé** (delta, time variance) : différence de temps depuis la ligne, au même endroit. **Seule la pente compte** : avec la convention « positif = plus lent que la référence », elle descend, on gagne ; elle monte, on perd ; plate, on est à égalité. Certains logiciels font l'inverse : le vérifier sur un endroit connu. Le niveau à un endroit est l'héritage de tout ce qui précède.
- La pente d'un écart change souvent **avant** l'endroit où il devient visible : chercher la cause là où elle commence.

## 4. Lire chaque tracé

| Tracé | Forme d'un bon passage | Formes à questionner |
|---|---|---|
| **Vitesse** | Descente raide, creux net (V ou U), remontée sans palier | Creux large en virage lent ; double creux ; bosse avant le freinage (lever trop tôt) ; pointe plus basse (sortie ou aspiration) |
| **Frein** | Montée raide, plateau ou pic, relâchement progressif | Montée en escalier ; relâchement net au braquage ; reprise de frein ; traîne à faible pression |
| **Accélérateur** | Une seule montée jusqu'à 100 % | Dents de scie ; palier long ; ouverture avant la corde suivie d'un retrait |
| **Volant** | Une bosse arrondie, retour avec la sortie | Deux temps ; plateau haut avec force latérale qui baisse (sous-virage) ; inversion (contre-braquage) |
| **Force latérale** | Montée rapide, plateau, descente | Plateau sous le niveau des autres tours (marge) ; creux au milieu |
| **Rapport, régime** | Rétrogradages échelonnés, passage au bon régime | Rapport changé en plein appui ; rupteur ; rapport trop long en sortie |
| **Vitesses de roues** | Proches de la vitesse de la voiture | Chute brusque (blocage), dépassement (patinage) |

Lecture dans l'ordre : écart cumulé, puis vitesse, puis frein et accélérateur, puis volant, puis le reste. **[admis]** Aller du résultat vers le geste évite d'inventer un problème sans coût.

### Mesures usuelles par virage

Point et vitesse au début du freinage ; pression maximale et temps pour l'atteindre ; distance de freinage ; vitesse mini et sa position ; instant de première reprise et de pleine charge tenue ; vitesse en un point fixe de la ligne droite suivante ; temps du freinage à ce point. **[admis]**

## 5. Graphiques croisés

- **Cercle d'adhérence** (g-g) : accélération longitudinale contre latérale. Un nuage qui remplit les bords, surtout entre freinage et virage, montre un pneu bien exploité ; un nuage en croix montre des gestes séparés. Avec de l'appui, le contour grandit avec la vitesse : le tracer par tranches (g-g-V). Le côté accélération est souvent limité par le moteur : un bord creux n'y est pas une faute. **[établi]**
- **Volant contre force latérale** : la pente se couche quand l'avant sature.
- **Frein contre volant** : la transition d'un trail braking dessine une diagonale descendante.
- **Histogrammes** : part du tour à fond, au frein, ni l'un ni l'autre ; vitesses d'amortisseur (le réglage cherche souvent une répartition symétrique entre compression et détente, **[débattu]**).
- **Carte colorée** : une valeur (vitesse, écart, rapport) peinte sur le tracé ; excellente pour situer, mauvaise pour mesurer.
- **Température des pneus en trois points** : intérieur, milieu, extérieur ([dynamique-et-pneus.md](dynamique-et-pneus.md#6-pression-et-carrossage)).

## 6. Canaux calculés

| Canal | Calcul | Usage |
|---|---|---|
| Rayon | vitesse² / accélération latérale (en m/s²) | Comparer les lignes |
| Courbure | accélération latérale / vitesse², ou vitesse de lacet / vitesse quand la dérive ne varie pas | La même chose, sans valeur infinie en ligne droite |
| Angle de braquage sans glisse (Ackermann) | empattement / rayon, en radians (× 57,3 pour des degrés) | Volant « nécessaire » ; l'excédent mesure le sous-virage |
| Indice de sous-virage | angle des roues (volant / démultiplication), positif vers l'intérieur du virage, − empattement / rayon | Positif : sous-vire ; négatif : survire |
| Dérive de la voiture | arctan(vitesse latérale / vitesse) | Angle, à ramener à l'essieu arrière |
| Glissement d'une roue | vitesse de roue / vitesse de la voiture − 1 ; en virage, prendre la vitesse au centre de la roue (± vitesse de lacet × demi-voie) | Blocage, patinage |
| Accélération totale | √(long² + lat²) | Divisée par le maximum mesuré à la même vitesse : part d'adhérence utilisée |
| Douceur du volant | écart entre volant et sa moyenne glissante d'une demi-seconde environ ([HP Academy](https://www.hpacademy.com/courses/professional-motorsport-data-analysis/math-channels-advanced-math-channel-uses)) | Comparer deux tours d'un même pilote |
| Agressivité d'accélérateur | vitesse d'ouverture | Style, motricité |
| Répartition de freinage | pression avant / total | Réglage réel |
| Énergie de freinage | masse × (v₁² − v₂²) / 2 | Chauffe des freins |
| Essence par tour | niveau au début − niveau à la fin | Stratégie |

Ces indices comparent **un pilote à lui-même ou deux pilotes dans la même voiture**. En faire une note absolue trompe : la douceur, par exemple, n'est pas synonyme de vitesse. **[admis]**

## 7. Méthode d'une séance

1. **Une question** avant d'ouvrir les courbes : « où est-ce que je perds face à ce tour ? ».
2. **Vérifier les données** : pédales qui vont de 0 à 100 %, tour complet, conditions comparables.
3. **Choisir la référence** : son meilleur tour, puis un pilote un peu plus rapide, même voiture, mêmes conditions.
4. **Écart cumulé** : relever les trois plus grandes pentes.
5. **Pour chacune**, remonter à la cause : vitesse, puis pédales, puis volant, puis vidéo.
6. **Vérifier la répétition** sur plusieurs tours : un écart vu une fois est un hasard.
7. **Formuler une consigne** faisable en piste : « relâcher le frein moins vite à la 5 », pas « gagner 0,2 s à la 5 ».
8. **Rouler, puis mesurer** si le geste a changé, et ensuite si le temps a suivi. Ce sont deux questions distinctes.

Noter d'abord ses sensations évite que les courbes les réécrivent ([Bentley](https://speedsecrets.com/wp-content/uploads/2018/01/Data-for-Drivers-PRINT-Full.pdf)). **[admis]**

**Données et vidéo se complètent** : les courbes disent quand et combien, la vidéo dit où sur la piste, avec qui, et pourquoi. Les synchroniser sur un événement net (freinage, changement de rapport).

## 8. Pièges

| Piège | Conséquence |
|---|---|
| Comparer deux tours de conditions différentes (essence, pneus, aspiration, vent) | Des écarts réels attribués au pilote |
| Comparer deux pilotes au pourcentage de pédale | L'étalonnage diffère ; comparer la décélération |
| Chercher à copier la courbe du plus rapide | On copie son style, pas son temps |
| Regarder un seul virage d'un enchaînement | Le sacrifice voulu passe pour une faute |
| Prendre un lissage pour la réalité | Pics écrasés, gestes retardés |
| Confondre vitesse GPS et vitesse de roue | Faux blocages |
| Accumuler les canaux | Paralysie : trois suffisent souvent |

## Sources

HP Academy : [fréquences](https://www.hpacademy.com/courses/professional-motorsport-data-analysis/supporting-concepts-frequency-and-logging-rates), [canaux calculés](https://www.hpacademy.com/courses/professional-motorsport-data-analysis/math-channels-advanced-math-channel-uses), [freinage](https://www.hpacademy.com/courses/professional-motorsport-data-analysis/braking-performance-braking-technique), [équilibre](https://hpacademy.com/courses/professional-motorsport-data-analysis/cornering-performance-steering-data-and-balance). [Bentley, Data for Drivers](https://speedsecrets.com/wp-content/uploads/2018/01/Data-for-Drivers-PRINT-Full.pdf).
