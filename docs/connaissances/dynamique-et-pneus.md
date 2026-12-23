# Dynamique de la voiture, pneus, freins, air

**Pourquoi** la voiture réagit : charge, dérive, équilibre, température, usure, freins, aérodynamique, relief. Nommer le geste ou la glisse : [technique-pilotage.md](technique-pilotage.md). Changer ce comportement par les réglages : [reglages.md](reglages.md). Certitude : voir [README](README.md#degrés-de-certitude).

Sommaire : [1. Charge](#1-charge) · [2. Dérive et glissement](#2-dérive-et-glissement) · [3. Équilibre](#3-équilibre) · [4. Mouvements de caisse](#4-mouvements-de-caisse) · [5. Pneus : température](#5-pneus--température) · [6. Pression et carrossage](#6-pression-et-carrossage) · [7. Usure](#7-usure-grainage-cloquage) · [8. Freins](#8-freins) · [9. Transmission](#9-transmission) · [10. Aérodynamique](#10-aérodynamique) · [11. Relief](#11-relief) · [Sources](#sources)

## 1. Charge

- L'adhérence d'un pneu augmente avec la charge qui pèse dessus, mais **de moins en moins** : doubler la charge ne double pas l'adhérence (sensibilité à la charge) ([VRS](https://virtualracingschool.com/academy/iracing-career-guide/setups/arb-basics/)). **[établi]**
- Conséquence : tout transfert **latéral** fait perdre un peu d'adhérence totale à l'essieu, car le pneu qui gagne de la charge gagne moins que ce que l'autre perd. En long, c'est différent : l'essieu qui reçoit la charge **gagne** de l'adhérence, et l'autre en perd ; c'est la base du trail braking.
- Freiner transfère vers l'avant, accélérer vers l'arrière, tourner vers l'extérieur. Le total dépend de l'accélération, de la hauteur du centre de gravité, de la masse et de l'empattement ou de la voie, **pas** des ressorts ni des barres ; ceux-ci changent seulement la répartition du transfert latéral entre avant et arrière ([HP Academy](https://www.hpacademy.com/courses/suspension-tuning-and-optimization/lateral-load-transfer-basics-total-lateral-load-transfer-distribution-and-tuning)). **[établi]**
- **Formule** : transfert en long = masse × accélération × hauteur du centre de gravité / empattement ; en large, remplacer l'empattement par la voie. **[établi]**

| À 1 g, part du poids transférée | En long | En large |
|---|---|---|
| Monoplace légère (hauteur 0,32 m, empattement 2,5 m, voie 1,45 m) | 13 % | 22 % |
| GT (0,45 m, 2,6 m, 1,65 m) | 17 % | 27 % |
| Voiture de route (0,55 m, 2,6 m, 1,55 m) | 21 % | 35 % |
| Kart avec pilote (0,30 m, 1,05 m, 1,2 m) | 29 % | 25 % |

Dimensions supposées, ordre de grandeur. **[déduit]**

- **La vitesse du transfert compte** : un geste brusque fait osciller la voiture avant qu'elle se pose. D'où les gestes progressifs et l'importance du relâchement du frein. **[admis]**
- **Plus légère**, à pneus et appui égaux, une voiture freine et tourne mieux (le pneu rend plus par kilo porté, et l'appui pèse davantage) et accélère mieux (moins de masse à pousser). Sa vitesse de pointe change peu. **[établi]**

## 2. Dérive et glissement

- **Angle de dérive** (slip angle) : angle entre la direction de la roue et celle où elle va vraiment. Il en faut pour créer une force latérale : une voiture en virage à la limite glisse toujours un peu. **[établi]**
- La force monte presque en ligne droite avec la dérive, plafonne, puis baisse ou reste plate. Le sommet arrive à quelques degrés : un exemple calculé donne 3,3° et 8 % de glissement en long ([Beckman](https://miata.net/sport/Physics/Part25.html)). **[établi]** pour la forme ; toute valeur en degrés se mesure pneu par pneu.
- **Trois zones** : linéaire (la voiture répond comme sur route), de transition (elle répond moins, c'est là qu'on roule vite), saturée (tourner plus n'apporte rien).
- **Un sommet pointu ou rond** : les pneus à faible dérive et sommet pointu (course, radial) préviennent peu ; ceux à sommet large (route, diagonal) préviennent longtemps. **[admis]**
- **Glissement en long** : écart entre la vitesse de la roue et celle de la voiture. Négatif au freinage (−100 % = roue bloquée), positif au patinage.
- **Freiner et tourner à la fois** : les deux glissements se partagent la même adhérence. Près du sommet de l'un, il reste peu pour l'autre ([cercle d'adhérence chiffré](technique-pilotage.md#1-lidée-centrale)).
- **Couple d'autoalignement** : le pneu avant tend à se remettre droit ; c'est ce que la direction fait sentir. Il **baisse avant** que l'adhérence n'atteigne son maximum : un volant qui s'allège en plein virage annonce la limite. L'allègement est plus discret avec beaucoup de chasse, une direction assistée ou un retour de force saturé. **[établi]**
- **Retard** : la force ne vient pas à l'instant du braquage, mais après une fraction de tour de roue, et la caisse suit plus tard encore. Conduire vite, c'est agir avant. **[établi]**
- **Angle de caisse et dérive d'essieu sont deux choses** : l'angle de caisse mesuré au centre de la voiture dépend aussi de la vitesse et du rayon. Une voiture peut avoir un angle de caisse nul en virage rapide sans être « neutre ». **[établi]**

## 3. Équilibre

- **Sous-virage** : l'avant dérive plus que l'arrière. **Survirage** : l'inverse. **Neutre** : les deux pareils.
- C'est un état **du moment**, pas de la voiture : la même voiture peut sous-virer à l'entrée, survirer au lâcher de frein et sous-virer à l'accélération dans un même virage.
- **Stabilité** : une voiture qui sous-vire un peu se corrige d'elle-même ; une voiture qui survire doit être tenue par le pilote. D'où le choix de l'équilibre : un rien de sous-virage pour la course, moins pour la qualification. **[admis]**
- **Répartition des masses et moteur** :

| Architecture | Tendance |
|---|---|
| Moteur avant, traction | Sous-vire à l'accélération, pivote au lever |
| Moteur avant, propulsion | Équilibrée, transferts lisibles |
| Moteur central | Pivote vite, tête-à-queue rapide une fois parti |
| Quatre roues motrices | Très forte motricité ; tend à sous-virer à l'entrée et à l'accélération, selon la répartition du couple |
| Moteur arrière | Forte motricité, avant léger, arrière qui se balance au lever |

**[admis]** Les masses éloignées du centre (moment d'inertie) rendent la rotation plus lente à lancer **et** à arrêter. **[établi]**

## 4. Mouvements de caisse

- **Roulis** (vers le côté), **tangage** (avant et arrière : plongée, cabrage), **pompage** (vertical), **lacet** (rotation vue de dessus).
- Le **ressort** fixe de combien la caisse bouge, l'**amortisseur** à quelle vitesse, la **barre antiroulis** travaille dès que les deux roues d'un essieu ne bougent pas pareil : en roulis, et sur une bosse prise d'un seul côté.
- **Fréquence propre** : √(raideur à la roue / masse par roue) / 2π. Repères d'un fabricant : 1 à 1,5 Hz sur route, 1,5 à 2,5 Hz pour une voiture de course sans appui, 2 à 3 Hz en stock-car sur asphalte, 3 Hz et plus avec beaucoup d'appui ([Penske](https://www.penskeshocks.com/blog/natural-frequency-ride-frequency-cpm-in-race-suspension)). **[admis]**
- Raideur à la roue = raideur du ressort × (rapport de mouvement)². **[établi]** Comparer deux voitures par la raideur de leurs ressorts n'a donc pas de sens.
- **Trop raide** : la roue quitte le sol sur les bosses. **Trop souple** : la caisse bouge trop, l'appui varie, elle talonne.

## 5. Pneus : température

- Trop froide, la gomme est raide et accroche peu ; trop chaude, elle s'adoucit, cloque ou s'arrache. La bonne plage dépend du mélange et peut être étroite, parfois quelques degrés pour un pneu de course ([Izze Racing](https://cdn.shopify.com/s/files/1/0798/0249/files/Izze_Racing_White_Paper_Tire_Temperature.pdf)). **[établi]**
- **D'où vient la chaleur** : la déformation de la carcasse à chaque tour de roue (cœur) et le glissement (surface). Elle repart par l'air, la piste et la jante.
- **Surface et cœur** : la surface change en une fraction de tour (une glisse la chauffe d'un coup) ; le cœur change lentement. Une surface surchauffée par une grosse glisse se remet en quelques virages ; un cœur trop chaud demande un ou plusieurs tours calmes. **[admis]**
- **Ordres de grandeur** très variables : une introduction de Formula Student cite 100 à 120 °C pour la compétition ([source](https://www.formulastudent.de/pr/news/details/article/pats-corner-formula-student-tyres-for-dummies)) ; beaucoup de slicks de GT ou d'école travaillent plus bas, vers 70 à 100 °C ; pneus de route et surtout de pluie, plus froids. **[débattu]** : seule la plage du fabricant fait foi. Toujours préciser où l'on mesure (surface, cœur, gaz intérieur).
- **Deux mécanismes d'adhérence** : la gomme épouse le relief du bitume (déformation), et elle y colle (adhésion). Le premier marche encore mouillé, le second presque plus. **[établi]**
- **Mise en température** : premiers tours plus lents, puis progrès. Le pilote qui prend confiance fait le même dessin.
- **Chauffer un pneu** : freiner et accélérer fort en ligne chauffe mieux le cœur que zigzaguer. **[admis]**

## 6. Pression et carrossage

| Pression | Contact | Température type | Comportement |
|---|---|---|---|
| Trop basse | Bords chargés | Bords plus chauds que le milieu | Réponse molle, flanc qui se couche, échauffement |
| Juste | Régulier | Écart faible et régulier | – |
| Trop haute | Milieu chargé | Milieu plus chaud | Vif, puis glissant ; rebondit |

- La pression monte avec la température : on règle la pression **à chaud**, donc on part plus bas à froid. Environ 0,1 bar pour 10 °C vers 1,8 bar affiché ; 0,075 vers 1,2 bar, 0,14 vers 3 bar. **[établi]** (loi des gaz)
- **Carrossage** : en virage, la caisse penche et le pneu extérieur se couche ; un carrossage négatif le remet à plat. Trop : l'intérieur surchauffe et le freinage perd du contact ([VRS](https://virtualracingschool.com/academy/iracing-career-guide/setups/camber-toe/)). **[établi]**
- **Lire trois températures** : milieu contre moyenne des bords pour la pression ; intérieur contre extérieur pour le carrossage. L'intérieur un peu plus chaud est normal et souvent recherché. **[admis]** Prises aux stands, elles mélangent le dernier virage et le retour ; prises en roulant, elles valent bien mieux.

## 7. Usure, grainage, cloquage

| Phénomène | Ce que c'est | Cause | Que faire |
|---|---|---|---|
| Usure | La gomme part peu à peu | Glissement × charge × distance | Moins glisser |
| Dégradation thermique | La gomme perd son accroche, définitivement ou non | Trop chaud trop longtemps | Refroidir, changer de rythme |
| Grainage (graining) | Surface qui se déchire en rouleaux | Pneu froid en surface qui glisse, piste froide ([Pirelli](https://www.pirelli.com/global/en-ww/race/racingspot/formula-1/it-s-graining-men--124082/)) | Rouler proprement ; peut disparaître en quelques tours |
| Cloquage (blistering) | Bulles qui éclatent depuis l'intérieur | Cœur trop chaud | Baisser le rythme ; irréversible |
| Méplat (flat spot) | Zone plate | Roue bloquée | Vibration à la fréquence de la roue ; irréversible |
| Billes collées (pick-up) | Débris de gomme ramassés | Rouler hors ligne, au ralenti | Quelques virages appuyés pour nettoyer |

**[admis]**, sauf mention.

- Moins de gomme, donc un pneu qui garde moins la chaleur : un fabricant de capteurs estime la perte autour de 10 % d'adhérence entre une gomme d'épaisseur neuve et une gomme réduite au tiers, sur un cas (Izze Racing). Pas un barème.
- **Reconnaître l'usure** : perte progressive, dans tous les virages, plus forte dans ceux qui sollicitent le même pneu. Une perte en marche d'escalier n'est pas de l'usure (dégât, crevaison, trafic, vent).
- **Quel pneu souffre ?** L'extérieur du côté des virages les plus longs et rapides. Avant : freinage et sous-virage ; arrière : motricité et survirage.
- **Structure** : radial (carcasse souple, réponse vive, dérive faible) ou diagonal (plus de dérive, plus progressif). **Lisse** (slick) : surface maximale, sec seulement. **Sculpté** : évacue l'eau, plus mobile et plus chaud au sec.

## 8. Freins

- Un frein transforme la vitesse en chaleur : énergie = masse × (v₁² − v₂²) / 2. Une GT de 1 380 kg de 250 à 80 km/h dégage environ 3 MJ en quelques secondes. **[déduit]**
- **Température** : une plaquette de course a une plage utile ; en dessous elle mord mal, au-dessus elle s'effondre. Repères d'un atelier : fenêtre visée 400 à 800 °C sur un exemple, beaucoup de plaquettes de course plafonnent vers 800 °C ([HP Academy](https://www.hpacademy.com/previous-webinars/289-optimizing-brake-temperatures/)). Disques carbone d'une F1 : jusqu'à 1 200 °C environ ([Autosport](https://www.autosport.com/f1/news/explaining-the-complicated-art-of-f1-braking/10852436/)). **[admis]**
- **Deux pertes de frein à ne pas confondre** ([Performance Racing](https://performanceracing.com/magazine/featured/10-01-2024/heat-tamers), [Wikipédia](https://en.wikipedia.org/wiki/Brake_fade)) : **[établi]**

| | Pédale | Cause | Réaction |
|---|---|---|---|
| Plaquette surchauffée | Ferme, mais la voiture ne ralentit pas | Frottement qui chute | Freiner plus tôt, laisser refroidir |
| Liquide bouilli | Molle, course longue | Bulles de vapeur | Pomper, rentrer. La pédale peut revenir en refroidissant, mais le liquide est abîmé : le purger |

- **Répartition** : l'avant reçoit la charge, donc plus de pression ; l'idéal bouge avec la décélération, l'appui, l'essence et la surface. Trop à l'avant : roue avant bloquée, voiture qui va droit. Trop à l'arrière : arrière qui passe devant. **[établi]**
- **Récupération d'énergie** : sur hybride ou électrique, une part du freinage est électrique et varie avec la batterie ; la répartition doit suivre (brake-by-wire, migration). La F1 récupère jusqu'à 350 kW (Autosport). **[établi]**
- **ABS** : module la pression pour garder la roue près de son meilleur glissement ; il ne remplace pas le relâchement progressif ([voitures.md](voitures.md#4-abs-et-antipatinage)).

## 9. Transmission

- **Différentiel ouvert** : les deux roues reçoivent le même couple ; la roue intérieure délestée patine et limite la motricité de l'autre. **[établi]**
- **Autobloquant** : lie en partie les deux roues. À l'accélération : meilleure motricité, sous-virage à faible charge, survirage possible à forte charge. Au lever : stabilise et freine le pivot. **Verrouillé ou essieu rigide** (spool) : effet maximal, sous-virage dans les virages serrés. **[admis]**
- **Frein moteur** : freine l'essieu moteur seul. Sur une propulsion, il aide à pivoter ou fait décrocher l'arrière.
- **Rapports courts** : plus de force à la roue, donc plus de patinage et plus de frein moteur.

## 10. Aérodynamique

- La traînée et l'appui croissent avec le carré de la vitesse ; la puissance absorbée, avec le cube. **[établi]** Part de la puissance prise par l'air, calculée : 40 % à 160 km/h pour une Formula Ford, 15 % pour une GT3, 20 % pour une F3. **[déduit]**
- **Sans ailerons** : adhérence presque indépendante de la vitesse. La limite en g est à peu près la même dans tous les virages plats. **[établi]**
- **Avec appui** : l'adhérence croît avec la vitesse. Certains virages sont plus faciles vite que lentement ; la pression de frein doit suivre la vitesse. **[établi]**
- **Centre de poussée** : l'endroit où l'appui s'applique. Trop en avant de l'équilibre mécanique : survirage en courbe rapide seulement ; trop en arrière : sous-virage rapide. D'où la règle : problème à haute vitesse seulement, regarder l'air ; à basse vitesse seulement, regarder la mécanique. **[admis]**
- **Effet de sol** : l'air accéléré sous la voiture crée une dépression. Très efficace et peu coûteux en traînée, mais sensible à la hauteur ; trop bas, le flux décroche et la voiture se met à pomper (marsouinage) ([Racer](https://racer.com/racerpedia/technical-explainers/how-do-diffusers-work)). **[établi]**
- **Inclinaison** (rake) : arrière plus haut que l'avant ; augmente souvent l'appui avant et celui du diffuseur, jusqu'à un point.
- **Au freinage, le nez plonge** : l'appui se déplace vers l'avant, ce qui peut déstabiliser l'arrière.
- **Air sale** : derrière une voiture, moins d'air et plus de turbulences ([course-et-strategie.md](course-et-strategie.md#air-sale)).
- **Ailerons mobiles** : le DRS n'ouvre que l'aileron arrière, donc réduit traînée et appui arrière. En F1 depuis 2026, l'aérodynamique active agit à l'avant et à l'arrière, ce qui garde l'équilibre. Dans les deux cas, l'appui doit être revenu avant de freiner. **[admis]**

## 11. Relief

- Pente : 0,01 g par pour-cent, en long. Dévers : aide si la piste penche vers l'intérieur. Bosse ou sommet : la voiture s'allège, l'adhérence baisse un instant ; dans un creux, elle augmente. **[établi]**
- Usage en piste : [circuits.md](circuits.md#relief).

## Sources

[Beckman, Physics of Racing](https://miata.net/sport/Physics/10-GripAngle.html), [Wikipédia, slip angle](https://en.wikipedia.org/wiki/Slip_angle), [HP Academy, transferts](https://www.hpacademy.com/courses/suspension-tuning-and-optimization/lateral-load-transfer-basics-total-lateral-load-transfer-distribution-and-tuning) et [freins](https://www.hpacademy.com/previous-webinars/289-optimizing-brake-temperatures/), [Izze Racing, températures](https://cdn.shopify.com/s/files/1/0798/0249/files/Izze_Racing_White_Paper_Tire_Temperature.pdf), [Pirelli, grainage](https://www.pirelli.com/global/en-ww/race/racingspot/formula-1/it-s-graining-men--124082/), [Penske, fréquences](https://www.penskeshocks.com/blog/natural-frequency-ride-frequency-cpm-in-race-suspension), [Autosport, freinage en F1](https://www.autosport.com/f1/news/explaining-the-complicated-art-of-f1-braking/10852436/), [Racer, diffuseurs](https://racer.com/racerpedia/technical-explainers/how-do-diffusers-work), [VRS, barres](https://virtualracingschool.com/academy/iracing-career-guide/setups/arb-basics/). Calculs : hypothèses dans [voitures.md](voitures.md#3-ordres-de-grandeur-comparés).
