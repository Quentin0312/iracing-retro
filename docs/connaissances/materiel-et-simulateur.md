# Matériel de simulation

Volant, pédales, image, mouvement, son, ordinateur, réseau : ce que chaque élément change au pilotage, comment le régler, et ce que valent les preuves. Les logiciels de course : [simulateurs-equipes-esport.md](simulateurs-equipes-esport.md). La posture : [corps-et-securite.md](corps-et-securite.md#position-de-conduite). Certitude : voir [README](README.md#degrés-de-certitude).

Sommaire : [1. Réel et simulé](#1-ce-qui-sépare-un-simulateur-dune-vraie-voiture) · [2. Pédales](#2-pédales) · [3. Volant](#3-volant-et-retour-de-force) · [4. Image](#4-image) · [5. Mouvement, vibrations, son](#5-mouvement-vibrations-son) · [6. Châssis et autres commandes](#6-châssis-et-autres-commandes) · [7. Ordinateur et latence](#7-ordinateur-et-latence) · [8. Réseau](#8-réseau) · [9. Où mettre son argent](#9-où-mettre-son-argent) · [10. Effets pris pour des fautes](#10-effets-du-matériel-pris-pour-des-fautes) · [Sources](#sources)

## 1. Ce qui sépare un simulateur d'une vraie voiture

- Pas de forces ressenties dans le corps : l'arrière qui part se sent par le volant, l'image et le son, donc plus tard. **[admis]**
- Pas de peur ni de coût : on prend plus de risques. Une technique vue chez les meilleurs du jeu peut exploiter le modèle du jeu et n'être ni sûre ni efficace en vrai. **[admis]**
- Le modèle change au fil des mises à jour. Un conseil ou un record d'il y a deux ans peut ne plus valoir : dater les sources. **[établi]**

## 2. Pédales

| Type | Mesure | Traits |
|---|---|---|
| Potentiomètre | Position | Bon marché, s'use, bruit de signal |
| Capteur à effet Hall ou magnétique | Position | Pas d'usure de contact |
| Cellule de charge | Pression | Comme un vrai frein : on dose une force |
| Hydraulique | Pression du circuit | Toucher proche du réel, entretien |
| Active (moteur dans la pédale) | Les deux | Simule ABS, vibration, dureté réglable ; cher |

- **Pression ou position ?** On retrouve mieux une force qu'une distance, dit-on partout. **[admis]** La mesure est moins nette : sur 19 pilotes, chrono moyen de 89,67 s avec la cellule de charge contre 89,97 s avec un capteur de position, différence non significative, mais un freinage dégressif plus long avec la première ; la courbe de réponse pourrait expliquer l'effet ([étude 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12251626/)). **[débattu]**
- **Régler le frein** : 100 % un peu au-dessus de la force que l'on tient toute une course, nettement sous la force maximale de sa jambe. Trop dur, on n'atteint jamais 100 % ; trop mou, on perd en finesse. **[admis]**
- **Zones mortes** : petite au repos (pied qui repose), petite en haut (pleine charge atteinte sûrement). Vérifier souvent l'étalonnage. **[admis]**
- **Courbe de réponse** : linéaire d'abord ; une courbe qui adoucit le début aide un frein trop sensible.
- **Accélérateur** : course longue et ressort ferme pour doser ; **embrayage** : point de patinage net pour les départs.
- **Fixation** : une pédale qui bouge rend tout réglage inutile.

## 3. Volant et retour de force

### Types de base

| Entraînement | Traits |
|---|---|
| Engrenages | Bon marché, crans et bruit, peu de détail |
| Courroie | Plus doux, un peu amorti |
| Prise directe (direct drive) | Volant sur l'axe du moteur : force et détail ; du modèle d'entrée de gamme au très puissant |

- **Couples** : de 2 à 5 Nm pour une base d'entrée de gamme, 8 à 15 Nm pour un milieu de gamme à prise directe, 20 Nm et plus pour les plus fortes, qu'on limite souvent par logiciel. [Wikipédia](https://en.wikipedia.org/wiki/Direct-drive_wheel) avance 7 à 10 Nm pour une voiture de route, chiffre sans doute élevé avec une direction assistée. Couple annoncé : souvent le maximum à l'arrêt, plus flatteur que le couple continu (même source). **[admis]**
- **Plus fort n'est pas forcément plus rapide** : chez 59 pilotes expérimentés, cinq tours par condition, une GT3 à Brands Hatch dans iRacing, un retour de force moyen donne de meilleurs chronos que l'absence de retour **et** qu'un retour fort ; les vibrations seules n'apportent rien de mesurable au chrono, mais plaisent ([université de Limerick](https://pure.ul.ie/en/publications/force-feedback-drives-sim-racing-performance-the-influence-of-for/), résumé seulement). **[mesuré]**, à ne pas étendre à un relais long.

### Réglages

| Réglage | Effet |
|---|---|
| Force générale | Niveau moyen ; assez haut pour sentir la perte d'avant, assez bas pour contre-braquer vite |
| Saturation (clipping) | Le jeu demande plus que la base ne donne ; tout se ressemble près de la limite ([Driver61](https://driver61.com/sim-racing/iracing-force-feedback-setup/)). Baisser la force jusqu'à ce que le signal ne plafonne plus que rarement |
| Amortissement, frottement, inertie | Stabilisent la base et cachent des détails ; le minimum qui supprime l'oscillation en ligne droite |
| Filtre, lissage | Moins de grain, un peu de retard |
| Angle total | Celui de la voiture, pour que la main virtuelle suive la vraie |
| Butée logicielle | Au même angle que la voiture |

- **Ce qu'il faut sentir** : volant qui s'allège quand l'avant lâche, contre-braquage qui se fait presque seul quand l'arrière part, texture de la piste.
- **Jantes** : diamètre petit (monoplace, 27 à 30 cm) vif et lourd ; grand (tourisme, 32 à 36 cm) plus lent et précis. **[admis]**
- **Sécurité** : [corps-et-securite.md](corps-et-securite.md#blessures-et-gênes-du-joueur).

## 4. Image

### Champ de vision (FOV)

- **Le bon champ** se calcule avec la taille de l'écran et la distance des yeux : l'image a alors les dimensions du réel. Trop large, il exagère la vitesse et rapetisse les objets, donc fausse les distances de freinage ([Fanatec](https://www.fanatec.com/eu/en/explorer/games/gaming-tips/optimizing-fov-for-sim-racing-getting-the-view-right/)). **[établi]** (géométrie)
- Formule : champ horizontal = 2 × arctan(largeur de l'écran / (2 × distance)). Un écran de 60 cm de large à 60 cm des yeux donne 53°. **[établi]**
- Sur un seul écran, le champ exact est étroit et cache les voitures à côté : beaucoup le prennent un peu plus large, au prix d'une distance un peu fausse. L'important est de **ne plus en changer**. **[admis]**
- **Regarder l'apex** en épingle demande un champ latéral large : trois écrans, ultra-large, VR ou boutons de regard.

### Écran, triple écran, VR

| Solution | Pour | Contre |
|---|---|---|
| Un écran | Simple, net, facile à lire | Peu de côtés |
| Ultra-large | Immersion, un seul câble | Bords déformés sans correction |
| Triple écran | Vision latérale, confort long | Place, puissance de calcul |
| VR | Profondeur, tête libre | Résolution, chaleur, mal des simulateurs, clavier invisible |

- **VR ou écran** : une étude de conduite trouve des panneaux vus bien plus tard en casque, à cause de sa résolution, mais un écart à la voie plutôt plus petit ([2024](https://www.frontiersin.org/articles/10.3389/frvir.2024.1484739/full)). Rien de net sur le chrono en course. **[débattu]**
- **Fréquence d'image** : en VR, 120 images par seconde est un palier utile, avec moins de mal des simulateurs et de meilleures performances qu'à 60 ou 90 ([étude 2023](https://pubmed.ncbi.nlm.nih.gov/37027727/)). **[mesuré]**, sur d'autres scènes que la course. Une fréquence stable vaut mieux qu'une haute irrégulière.
- **Images inventées** (reprojection, génération d'images) : plus fluide à l'œil, pas plus réactif ; défauts sur les bords. **[admis]**
- **Lisibilité** : baisser les effets (flou, reflets, herbe) avant la résolution ; afficher peu d'informations, au même endroit.

## 5. Mouvement, vibrations, son

- **Plateformes** : elles suggèrent l'accélération par de petits mouvements et par l'inclinaison ; elles ne la reproduisent pas. Une plateforme étudiée plafonne vers 2,5 m/s², soit un quart de g. **[mesuré]**
- **Preuves** : sur 23 conducteurs, le niveau de mouvement change peu la vitesse mais améliore la précision du freinage au réglage le plus fort, alors que les participants préféraient le réglage moyen ([étude 2023](https://pmc.ncbi.nlm.nih.gov/articles/PMC10300727/)) ; conduite ordinaire, sans test statistique. **[débattu]** Rien n'établit un gain au tour en course.
- **Perte d'arrière** (traction loss) : l'information la plus utile que le mouvement peut donner avant l'image ; c'est son argument principal. **[admis]**
- **Transducteurs** (vibreurs sous le siège, dans les pédales) : régime, blocage, vibreurs de piste. Peu chers ; un canal par information.
- **Son** : régime, patinage, crissement, voitures à côté. Casque ou enceintes bien placées ; monter les pneus, baisser l'ambiance. Le son arrive plus vite à la conscience que l'image. **[admis]**
- **Vent** : ventilateurs asservis à la vitesse ; confort surtout.

## 6. Châssis et autres commandes

- **Rigidité** d'abord : un châssis qui plie mange la finesse des pédales et du volant. **[admis]**
- **Levier et frein à main** : utiles pour voitures anciennes, rallye, drift ; inutiles pour une monoplace à palettes.
- **Boîtier de boutons** : répartition, antipatinage, radio, stands, sans quitter la route des yeux. Les gestes de course se mettent sur le volant.
- **Tableau de bord, écran secondaire** : lire en ligne droite seulement.

## 7. Ordinateur et latence

- **Chaîne de latence** : capteur, USB, jeu, carte graphique, écran. Au total, de quelques dizaines à plus de cent millisecondes. **[admis]** À 200 km/h, 50 ms font 2,8 m.
- La **réduire** : fréquence d'image haute, synchronisation verticale coupée ou variable, mode jeu de l'écran, peu de programmes en arrière-plan.
- **Pertes d'images** : une saccade au freinage peut causer une faute. Viser une marge : régler le jeu sur la pire scène (départ, pluie, nuit), pas sur un tour seul.
- **Processeur ou carte graphique** : beaucoup de voitures, processeur ; résolution et VR, carte graphique.

## 8. Réseau

- Chaque machine affiche les autres voitures **prédites** à partir de données déjà vieilles. Avec 50 ms de latence chacune, le décalage est d'environ 0,1 s, soit 4 m à 150 km/h ([explication d'iRacing](https://www.iracing.com/code-of-uncertainty/), article ancien, principe commun à tous les jeux). **[établi]**
- Un choc peut donc avoir lieu chez l'un et pas chez l'autre (« netcode »), surtout roue contre roue ou quand une voiture change brusquement de ligne : la prédiction se trompe quand le mouvement est imprévu.
- Dans une rediffusion enregistrée par un joueur, on voit **sa** version : un écart peut rester visible entre deux voitures au moment même où un contact est compté. **[déduit]**
- **Stabilité avant débit** : une course en ligne consomme peu ; ce qui gêne est la variation du délai et les pertes. Câble plutôt que sans-fil. **[admis]**
- Une voiture qui saute, clignote ou disparaît est un problème de connexion, ni un dépassement ni un incident.
- **Laisser un peu plus de place** en côte à côte qu'en vrai : l'autre ne vous voit pas exactement où vous êtes.

## 9. Où mettre son argent

Ordre le plus souvent conseillé : un poste rigide et un volant honnête, puis de bonnes pédales (le frein surtout), puis l'image, puis une base plus fine, enfin le mouvement. **[admis]** Aucune étude ne chiffre ce que chaque étape rapporte. Un matériel modeste et bien réglé suffit pour rouler vite : l'essentiel de l'écart entre pilotes vient du pilote. **[admis]** Rouler à la manette, au clavier ou sur console : [debuter.md](debuter.md#3-manette-clavier-console).

### Mise en route d'un poste, pas à pas

1. Fixer siège, pédales, volant : rien ne bouge au freinage le plus fort.
2. Mettre à jour le micrologiciel et le pilote, puis étalonner : volant centré, pédales au repos et à fond.
3. Frein : appuyer dix fois avec la force tenable toute une course, régler 100 % un peu au-dessus.
4. Zone morte minimale qui garde 0 au repos.
5. Angle total du volant accordé à la voiture dans le jeu.
6. Champ de vision calculé ([§ 4](#4-image)).
7. Force générale : monter jusqu'à la saturation dans le virage le plus rapide, puis redescendre un peu.
8. Filtres au minimum, amortissement juste assez pour que le volant n'oscille pas en ligne droite.
9. Graphismes réglés sur un départ en peloton. Noter tous les réglages, puis ne plus y toucher pendant une semaine. **[admis]**

### Pannes courantes

| Symptôme | Chercher d'abord |
|---|---|
| Volant ou pédales qui se déconnectent | Mise en veille USB, concentrateur sans alimentation, câble trop long, interférences du moteur |
| Pédale qui tremble ou saute | Capteur sale ou usé, câble, étalonnage |
| Saccades régulières | Programme en arrière-plan, enregistrement, température |
| Saccades en peloton seulement | Processeur : baisser voitures visibles, ombres, rétroviseurs |
| Commandes inversées ou doublées | Deux périphériques affectés à la même fonction |
| Retour de force inversé ou absent | Sens dans le jeu, pilote, mode de compatibilité de la base |

**[admis]** Changer une chose à la fois.

## 10. Effets du matériel pris pour des fautes

| On voit | Cause matérielle possible |
|---|---|
| Frein qui n'atteint jamais 100 %, ou jamais 0 | Étalonnage, zone morte |
| Petites variations rapides, pédale tenue | Bruit de capteur |
| Coups de gaz ou d'embrayage que le pilote n'a pas faits | Aide automatique : lire la pédale brute, pas ce que reçoit le moteur (dans iRacing, `ThrottleRaw` et non `Throttle`) |
| Corrections toujours tardives | Saturation du retour de force, latence |
| Faute au même endroit et au même moment qu'une saccade | Perte d'images |
| Freinages trop tôt ou trop tard partout après un changement | Champ de vision modifié |
| Deux pilotes à 60 % et 80 % de frein pour la même décélération | Étalonnages différents : comparer l'effet, pas la pédale |

## Sources

Études : [pédales 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12251626/), [retour de force, Limerick](https://pure.ul.ie/en/publications/force-feedback-drives-sim-racing-performance-the-influence-of-for/), [fréquence d'image en VR 2023](https://pubmed.ncbi.nlm.nih.gov/37027727/), [VR ou écran 2024](https://www.frontiersin.org/articles/10.3389/frvir.2024.1484739/full), [mouvement 2023](https://pmc.ncbi.nlm.nih.gov/articles/PMC10300727/). Guides : [Driver61, retour de force](https://driver61.com/sim-racing/iracing-force-feedback-setup/), [Fanatec, champ de vision](https://www.fanatec.com/eu/en/explorer/games/gaming-tips/optimizing-fov-for-sim-racing-getting-the-view-right/), [Wikipédia, prise directe](https://en.wikipedia.org/wiki/Direct-drive_wheel).
