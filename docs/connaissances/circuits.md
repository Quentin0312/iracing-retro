# Circuits : lire une piste, l'apprendre, y faire un tour

Comment une piste se découpe, quels virages comptent, comment on l'apprend, et comment on réussit un tour de qualification. Le geste dans chaque virage : [technique-pilotage.md](technique-pilotage.md). Certitude : voir [README](README.md#degrés-de-certitude).

Sommaire : [1. Décrire un virage](#1-décrire-un-virage) · [2. Quels virages comptent](#2-quels-virages-comptent) · [3. Repères](#3-repères) · [4. Vibreurs, relief, largeur](#4-vibreurs-relief-largeur) · [5. Apprendre une piste](#5-apprendre-une-piste) · [6. Le tour de qualification](#6-le-tour-de-qualification) · [7. Types de circuits](#7-types-de-circuits) · [Sources](#sources)

## 1. Décrire un virage

Neuf caractères suffisent à prévoir la technique qu'il demande :

| Caractère | Question | Ce qu'il change |
|---|---|---|
| Rayon | Serré ou large ? | Vitesse mini, rapport |
| Angle total | 30°, 90°, 180° ? | Durée en appui, place du trail braking |
| Évolution du rayon | Constant, se referme, s'ouvre ? | Place de la corde |
| Largeur | Combien de voitures de front ? | Rayon réellement utilisable |
| Ce qui précède | Longue ligne droite, autre virage ? | Freinage, placement |
| Ce qui suit | Longue ligne droite, autre virage ? | Prix de la sortie |
| Dévers | Penche vers l'intérieur ou l'extérieur ? | Adhérence |
| Relief | Montée, descente, bosse, creux ? | Freinage, charge des pneus |
| Surface et bords | Raccord de bitume, vibreur, herbe, mur ? | Adhérence, risque |

**Rayon et vitesse.** Sans appui, la vitesse limite vaut √(adhérence × g × rayon) : quatre fois plus de rayon, deux fois plus de vitesse. **[établi]** Élargir la trajectoire de 10 % donne donc environ 5 % de vitesse. L'appui rend le gain plus grand dans les grandes courbes. Vitesses limites calculées avec des valeurs supposées : **[déduit]**

| Rayon | Sans appui (1,3 g) | GT à appui modéré | Monoplace à appui |
|---|---|---|---|
| 25 m | 64 km/h | 71 | 75 |
| 50 m | 91 km/h | 102 | 114 |
| 100 m | 129 km/h | 151 | 188 |
| 150 m | 157 km/h | 195 | à fond |

**Vocabulaire courant** : *épingle* (demi-tour serré), *chicane* (droite-gauche rapproché qui ralentit), *esses* (suite de courbes alternées), *courbe* (rapide, longue), *carrousel* (très longue courbe à rayon constant), *pif-paf* (enchaînement rapide de deux changements de direction), *double droit* ou *double gauche* (deux cordes), *contre-dévers* (la piste penche vers l'extérieur), *cassure* (léger changement de direction souvent à fond).

## 2. Quels virages comptent

- **La règle d'école** : travailler d'abord le virage rapide qui ouvre une longue ligne droite, puis les virages plus lents qui ouvrent une ligne droite, puis les virages rapides en bout de ligne droite, puis les lents en bout de ligne droite, enfin ceux qui ne mènent qu'à un autre virage ([Driver61](https://driver61.com/uni/prioritising-corners/)). Bentley classe de façon proche. **[admis]**
- **Pourquoi** : l'avance prise à la sortie grandit jusqu'au freinage suivant, même si l'écart de vitesse fond en route. Gain calculé pour 5 km/h de plus avant 900 m de ligne droite : 0,07 s en F3, 0,11 s en GT3, 0,16 s en Formula Ford, 0,22 s en MX-5. **[déduit]** Un km/h de sortie vaut plus dans une voiture peu puissante, mais on l'y obtient surtout en gardant de la vitesse au milieu du virage, pas en ralentissant pour accélérer plus tôt.
- **Son contrepoids** : le temps passé **dans** le virage compte aussi. Une longue courbe de 8 s à 3 % de la limite coûte 0,24 s, plus que beaucoup de sorties. **[déduit]** D'où le désaccord : pour Paradigm Shift, la ligne droite qui suit ne change pas la trajectoire idéale ; pour l'école classique, si ([technique, désaccords](technique-pilotage.md#11-désaccords-entre-sources)). **[débattu]**
- **Dans un virage rapide**, le temps se perd surtout à l'entrée (vitesse et confiance) ; dans un virage lent, surtout à la sortie. **[admis]**
- **Enchaînement** : seul compte le temps du premier freinage au bout de la ligne droite qui suit. Le dernier virage a la priorité ; on sacrifie le placement des précédents.
- **Virage de compromis** : quand la sortie idéale de l'un est l'entrée idéale de l'autre, il n'y a rien à sacrifier. Quand elles s'opposent, essayer les deux priorités au chrono.
- **Pour un pilote donné**, la priorité est le virage où **il** perd le plus, pas celui de la règle générale ([analyse-de-donnees.md](analyse-de-donnees.md#5-écart-par-virage)).

## 3. Repères

- **À quoi servent-ils ?** Un geste ne se répète que si son départ est fixe. Quatre repères par virage : freinage, braquage, corde, sortie. Un cinquième, la reprise, se sent plus qu'il ne se voit.
- **Un bon repère** est immobile, visible de loin, présent par tous les temps, au bord de la piste et du bon côté : panneau de distance, joint ou changement de bitume, début de vibreur, poste de commissaire, pont. **Mauvais** : ombre, cône, trace de gomme, voiture de devant, spectateur.
- **Plusieurs par point** : le panneau peut être caché par une voiture, la pluie ou la nuit. Un second repère, latéral, sert de secours ([Bentley](https://speedsecrets.com/q-how-can-i-improve-my-night-driving-in-endurance-racing/)). **[admis]**
- **Quand on progresse**, le repère sert d'alerte et non d'ordre : on sait où l'on est par rapport à lui et l'on ajuste (vitesse d'arrivée, vent, aspiration, pneus). **[admis]** Derrière une voiture, on arrive plus vite et on perd de l'appui : freiner au repère habituel est trop tard.
- **En simulation**, un vrai repère peut manquer ou changer d'une version du circuit à l'autre, et le champ de vision déforme les distances ([materiel-et-simulateur.md](materiel-et-simulateur.md#4-image)).

## 4. Vibreurs, relief, largeur

### Vibreurs

- **Le gain** : passer sur le vibreur de corde ou de sortie redresse la trajectoire, donc augmente le rayon et la vitesse. **Le coût** : il peut déséquilibrer la voiture et réduire l'adhérence. Le bon usage dépend de la souplesse de la voiture ([Bentley](https://speedsecrets.com/q-why-do-drivers-drive-over-apex-curbs/)). **[admis]**

| Type | Usage habituel |
|---|---|
| Plat, peint | Presque toujours utilisable au sec ; glissant mouillé |
| Strié, en dents basses | Utilisable, vibre ; éviter en plein freinage |
| Incliné, haut | Une roue au plus, jamais en accélérant fort |
| Boudin (saucisse) | À éviter : soulève la voiture, casse le fond plat |
| Bordure de rue | Jamais |

Tableau **[admis]** : usage courant, à essayer voiture par voiture. Prendre un vibreur les roues droites est moins risqué qu'en plein appui.

### Relief

- **Montée** : freinage plus court, motricité meilleure à l'arrière mais accélération plus faible. **Descente** : l'inverse ; l'arrière s'allège au freinage. 1 % de pente vaut 0,01 g. **[établi]**
- **Creux (compression)** : la voiture s'écrase, l'adhérence monte un instant ; c'est l'endroit pour demander beaucoup. **Sommet (crête)** : elle s'allège ; ne rien demander de brusque dessus. **[établi]** L'effet vaut v² / (rayon vertical × g) : à 180 km/h sur 500 m de rayon vertical, la voiture perd ou gagne la moitié de son poids. **[déduit]**
- **Virage en aveugle** : le repère de braquage est avant la crête, pas après. On vise un point du décor.
- **Dévers** : la limite latérale vaut (µ + tan θ) / (1 − µ tan θ), car la piste penchée pousse vers l'intérieur et charge aussi les pneus. Pour un pneu à 1,3 g, un dévers favorable de 5° (environ 9 %) ajoute à peu près 0,25 g, soit 10 % de vitesse ; un contre-dévers de 5° retire environ 0,2 g, soit 8 à 9 %. **[déduit]** (sans la sensibilité du pneu à la charge) Quand le dévers varie dans la largeur, la ligne la plus courte n'est pas la plus rapide.

### Largeur

- Utiliser toute la largeur au braquage, à la corde et à la sortie est la première source de vitesse gratuite : elle ne demande aucune adhérence de plus. **[établi]**
- Exceptions : trajectoire courte dans une courbe à fond (moins de distance), piste sale ou humide au bord, voiture à côté, enchaînement.
- **Limites de piste** : ce qui compte comme « dehors » dépend du règlement ([reglement-et-drapeaux.md](reglement-et-drapeaux.md#limites-de-piste)).

## 5. Apprendre une piste

Méthode commune aux formateurs ([Bentley, 22 étapes](https://speedsecrets.com/wp-content/uploads/2017/12/How-to-Learn-a-Track-v1.1.pdf), [Driver61](https://driver61.com/uni/learn-a-new-circuit/)). **[admis]**

1. **Avant de rouler** : plan du circuit, sens et nom des virages, vidéo embarquée d'une voiture proche, tour en simulateur. Se faire une image mentale complète, au point de pouvoir le parcourir les yeux fermés ; Bentley conseille au moins 20 minutes d'imagerie.
2. **À pied**, pour un vrai circuit : dévers, raccords de bitume, vibreurs, repères, zones de dégagement. Se baisser à la hauteur des yeux du pilote.
3. **Premiers tours à 60 ou 70 %**, sur toute la largeur, en cherchant les repères et non le chrono.
4. **Cordes tardives d'abord** : elles laissent de la marge en sortie. On les avance ensuite, peu à peu, jusqu'à utiliser juste toute la piste.
5. **La ligne, puis la sortie, puis l'entrée, puis la vitesse au milieu.** C'est l'ordre classique : la vitesse d'entrée vient en dernier, car une erreur y coûte tout le virage.
6. **Chercher la limite dans les virages lents et dégagés** avant les rapides.
7. **Freinages** : partir trop tôt, avancer de quelques mètres à la fois. Les amateurs freinent souvent 20 à 50 % trop tôt, selon Driver61.
8. **Trois points de travail au plus par séance.** Noter ses impressions virage par virage sur un plan **avant** de regarder les données.
9. **Comparer** à un tour de référence, virage par virage, puis recommencer.

- **Combien de temps ?** Le gros du gain vient dans les premières dizaines de tours, puis les progrès se comptent en centièmes. Un pilote expérimenté va plus vite parce qu'il reconnaît des familles de virages. **[admis]**
- **Transfert entre voitures** : les repères de freinage changent, le reste (dévers, bosses, priorités) reste.
- **Piège** : apprendre derrière une voiture plus rapide apprend sa ligne et ses points de freinage, pas les raisons.

## 6. Le tour de qualification

- **But** : mettre dans un seul tour des pneus à la bonne température, une piste dégagée et zéro faute.
- **Tour de lancement** : amener pneus **et** freins à température sans les surchauffer (accélérations et freinages francs ; les zigzags chauffent surtout la surface), prendre ses distances, puis préparer la sortie du dernier virage quitte à sacrifier son entrée : chaque km/h de plus au passage de la ligne fait gagner du temps jusqu'au premier freinage ([Driver61](https://driver61.com/sim-racing/how-to-qualify-pole-in-sim-racing/)). **[admis]**
- **Fenêtre du pneu** : un pneu tendre donne le meilleur de lui-même un ou deux tours ; un pneu dur ou froid demande plusieurs tours ([NASA Speed](https://nasaspeed.news/columns/driver-instruction/qualifying-strategy/)). Le connaître avant dit s'il faut attaquer au premier tour ou au troisième. **[admis]**
- **Espace** : se créer l'écart un ou deux tours à l'avance. Trop près d'une voiture : air sale ; trop loin : pas d'aspiration. Tenue sur 600 m, elle vaut au mieux 0,13 s en GT3 et 0,25 s en Formula Ford ([calcul](course-et-strategie.md#2-aspiration-et-air-sale)). Le bon écart dépend donc de l'appui de la voiture. **[déduit]**
- **Tour de sécurité** (banker) : un premier tour propre à 98 %, puis on attaque. Un tour annulé ne vaut rien.
- **Essence** : le minimum, une réserve comprise. 10 kg coûtent de un à cinq dixièmes au tour selon le poids de la voiture et le circuit. **[déduit]** ([course-et-strategie.md](course-et-strategie.md#essence))
- **Moment de la séance** : au sec, la piste se gomme et la fin est souvent plus rapide ; si la piste chauffe, si un drapeau rouge ou la pluie menacent, le début vaut mieux. **[admis]**
- **Erreurs types** : attaquer trop fort l'entrée du premier virage (pneus à peine prêts), vouloir rattraper une petite faute, vérifier son delta en plein virage.
- **Qualification contre course** : la ligne et les freinages de qualification usent davantage et supposent un air propre. Le rythme de course se travaille à part.

## 7. Types de circuits

| Type | Traits | Ce qui paie |
|---|---|---|
| Permanent moderne | Large, dégagé, longues lignes droites, épingles | Freinage tardif, sortie, limites de piste |
| Permanent ancien | Étroit, relief, courbes rapides, peu de dégagement | Vitesse en courbe, engagement mesuré |
| Urbain | Murs, bitume de route bosselé, faible adhérence, virages lents | Précision, motricité, rester loin des murs puis s'en approcher |
| À grande vitesse | Peu d'appui, aspiration | Freinages, sorties, choix de l'aileron |
| Très long (Nürburgring Nordschleife, Le Mans) | Mémoire, météo différente d'un bout à l'autre | Régularité, trafic |
| Course de côte | Un seul passage, pneus froids, montée | Mémoire, engagement immédiat |
| Ovale, terre, spéciale, kart | Autres règles | [disciplines.md](disciplines.md) |

**Tracés et surfaces** : un même circuit a souvent plusieurs tracés, et une surface refaite change l'adhérence et les bosses. Un chrono ne se compare que sur le même tracé, la même version du circuit et la même surface. **[établi]**

## Sources

[Driver61 : priorité des virages](https://driver61.com/uni/prioritising-corners/), [apprendre un circuit](https://driver61.com/uni/learn-a-new-circuit/), [qualification en sim](https://driver61.com/sim-racing/how-to-qualify-pole-in-sim-racing/), [phases du virage](https://driver61.com/uni/corner-phases/) ; [Bentley, How to Learn a Track](https://speedsecrets.com/wp-content/uploads/2017/12/How-to-Learn-a-Track-v1.1.pdf), [vibreurs](https://speedsecrets.com/q-why-do-drivers-drive-over-apex-curbs/) ; [NASA Speed, qualification](https://nasaspeed.news/columns/driver-instruction/qualifying-strategy/) ; [Paradigm Shift](https://paradigmshiftracing.com/racing-basics/the-rules-of-the-racing-line?view=full). Calculs : hypothèses dans [voitures.md](voitures.md#3-ordres-de-grandeur-comparés).
