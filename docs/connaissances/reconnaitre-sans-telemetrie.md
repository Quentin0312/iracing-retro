# Reconnaître une technique sans télémétrie

Estimer le pilotage d'une voiture dont on n'a **pas les pédales** : un autre pilote dans un replay, une vidéo embarquée, une retransmission. On part de la position, du volant, du rapport, du son et de l'image. Les techniques elles-mêmes sont dans [technique-pilotage.md](technique-pilotage.md), la lecture quand on a tout dans [telemetrie.md](telemetrie.md).

## En vidéo seule, à l'œil

Une vidéo embarquée dit déjà beaucoup, sans rien calculer. **[admis]**

| Regarder | Pour savoir |
|---|---|
| Repère au sol au moment où le nez plonge | Point de freinage |
| Nez qui remonte avant ou pendant le braquage | Fin du frein, trail braking |
| Mains : vitesse du braquage, nombre de corrections | Entrée, glisse |
| Mains qui se rouvrent | Début réel de la sortie |
| Son : première reprise, puis pleine charge tenue | Hésitation ou non |
| Distance au vibreur à la corde et à la sortie | Largeur utilisée |
| Deux vidéos lancées ensemble à l'entrée du virage | Où l'écart naît |

- Comparer les deux voitures **au même endroit de la piste** (même repère au sol), pas après le même temps écoulé.
- Une caméra à grand angle exagère la vitesse et écarte les bords ; une vidéo à 30 images par seconde date un geste à 0,03 s près au mieux.
- Une vidéo publiée est un tour choisi : elle montre le possible, pas l'habitude.

## Par le calcul

Tout ce qui suit est **[déduit]** : des calculs d'ordre de grandeur, avec leurs hypothèses, destinés à orienter la recherche. **Ils sont à vérifier sur une voiture dont on a la télémétrie** ; la première vérification est [plus bas](#ce-que-donne-la-mesure). Échelle de certitude : [README](README.md#degrés-de-certitude).

**Voiture d'exemple des calculs** : monoplace école sans appui (Formula Ford), 82 kW au moteur, 88 % à la roue, 490 kg avec pilote et essence, surface de traînée 0,55 m², adhérence 1,3 g, roulement 1,8 %. C'est un cas favorable : sans appui ni aide, les effets se séparent bien. Pour une autre voiture, refaire le calcul avec ses valeurs ([voitures.md](voitures.md#3-ordres-de-grandeur-comparés)) ; ce qui change est dit au fil du texte.

## Ce que chaque donnée peut prouver

| Donnée | Prouve | Ne prouve pas |
|---|---|---|
| Position sur le tour à 60 Hz | Vitesse, décélération forte, début du freinage, vitesse mini, temps | Trajectoire en largeur, courbure réelle, dérive |
| Volant | Braquage, corrections, contre-braquage, ouverture en sortie | La glisse, tant qu'on ne sait pas combien la voiture tourne vraiment |
| Rapport | Rétrogradages et leur place dans le freinage | L'usage de l'embrayage |
| Son du moteur | Régime, donc vitesse des roues motrices ; charge ou relâché | L'ouverture exacte |
| Son des pneus | Un pneu près de la limite ou au-delà | Lequel, sans autre indice |
| Image, caméra fixée à la voiture | Dérive de la voiture, rotation, roulis, plongée | Les pédales |
| Image, caméra extérieure | Dérive visible, angle des roues avant, fumée, poussière | Les petits angles |

La position sur le tour est **une seule dimension** : la courbure doit venir d'ailleurs (tracé du circuit, volant), et la place du pilote dans la largeur n'y laisse au mieux qu'une trace ([mesurée plus bas](#ce-que-donne-la-mesure)).

## La décélération sans frein

Une voiture ralentit même pied levé. Ordres de grandeur :

| Cause | Décélération |
|---|---|
| Air et roulement, à 80 / 120 / 160 km/h | 0,05 / 0,09 / 0,15 g |
| Frein moteur, rapport engagé | environ 0,05 à 0,1 g, plus en rapport court |
| Pneus en dérive au maximum d'adhérence latérale | adhérence × sinus de l'angle : 1,3 g × sin(5°) ≈ 0,11 g |
| Pente | 0,01 g par pour-cent |
| **Total plausible en plein virage, pied levé** | **environ 0,2 à 0,35 g** |

**Selon la voiture** : l'air compte plus avec de l'appui (une F3 perd 0,28 g pied levé à 200 km/h, frein moteur non compté) ; un hybride ou un électrique qui récupère au lever ralentit bien davantage.

Conséquences :
- Une décélération en virage **sous 0,3 g environ ne prouve pas le frein** dans cet exemple. Des freinages finis en ligne passent ainsi facilement pour du trail braking.
- Les derniers 10 à 20 % de pression d'un trail braking (0,1 à 0,25 g) se perdent dans ce bruit : la **fin** du frein lue sur la position est floue par nature. Mieux vaut chercher la rupture de pente que le passage par zéro. Avec une position à 2 mm près et la voiture bien connue, ce flou tombe à 1,5 m ([mesure](#ce-que-donne-la-mesure)).
- Le seuil se mesure sur la voiture : décélération en virage quand on sait que le frein est relâché, par tranche de vitesse et de force latérale.
- Meilleur test du trail braking : au moment où le volant atteint, disons, la moitié de son maximum, la décélération est-elle nettement au-dessus de celle d'une voiture pied levé au même endroit ?

## La fausse accélération due à la trajectoire

La position est mesurée **le long du circuit**, sur sa ligne de référence (à vérifier pour chaque source). Une voiture à l'intérieur avance plus vite sur cette ligne que sa vitesse réelle, une voiture à l'extérieur moins vite : facteur 1 / (1 − décalage / rayon).

| Virage | La voiture traverse | En | Fausse variation de vitesse | Fausse accélération |
|---|---|---|---|---|
| Rayon 25 m, 64 km/h | 6 m | 1,5 s | environ 24 % | environ 0,3 g |
| Rayon 50 m, 91 km/h | 8 m | 1,5 s | environ 16 % | environ 0,3 g |
| Rayon 100 m, 129 km/h | 8 m | 2 s | environ 8 % | environ 0,15 g |

(chaque rayon à sa vitesse limite, 1,3 g). Même sans traverser la piste, un décalage constant crée un saut de vitesse apparente à l'entrée et à la sortie du virage, là où la courbure change. C'est du même ordre que l'effet de l'accélérateur : **première suspecte des fausses reprises hésitantes et du flou autour de la corde**.

**Sens de l'erreur** : à courbure constante, passer de l'extérieur à l'intérieur crée une fausse accélération, qui cache un trail braking ; repartir vers l'extérieur crée une fausse décélération, qui cache une reprise. Quand la courbure naît alors que la voiture est à l'extérieur, la vitesse apparente baisse : cela imite un frein.

Parades :
- Comparer au même endroit entre pilotes ou entre tours : la trajectoire étant presque la même, l'erreur s'annule en grande partie. Les trajectoires de pilotes varient le moins au plus fort de la courbure ([Kegelman](https://ddl.stanford.edu/publications/journal/insights-vehicle-trajectories-handling-limits-analysing-open-data-race-car)).
- Séparer par la durée : l'effet de trajectoire est lent (1 à 2 s), un geste d'accélérateur plus rapide (0,1 à 0,5 s, visible à partir de 0,2 à 0,3 s).
- Corriger avec une ligne type du virage, prise d'une voiture dont on connaît la position en plan.

## Finesse de la position

Bruit d'accélération d'une régression du second degré sur toutes les images (60 par seconde) d'une fenêtre. L'erreur est prise comme un écart-type, indépendante d'une image à l'autre ; 2 mm et 12 mm sont deux exemples, position presque exacte et position arrondie. **[déduit]**

| Durée totale de la fenêtre | Position à 2 mm près | Position à 12 mm près |
|---|---|---|
| 0,1 s | 0,16 g | 1 g |
| 0,15 s | 0,06 g | 0,4 g |
| 0,2 s | 0,03 g | 0,2 g |
| 0,3 s | 0,013 g | 0,08 g |
| 0,4 s | 0,006 g | 0,04 g |

Il faut donc environ 0,3 s de données fines pour voir sûrement une variation de 0,05 g. **Un geste plus court que 0,2 s n'est pas résolu par la position seule** ; au-delà de 0,3 s, c'est la trajectoire et la pente qui limitent, plus le bruit.

## L'accélérateur

Écart d'accélération entre pleine charge et pied levé, hors frein moteur :

| Vitesse | Pleine charge | Pied levé | Écart | 15 points d'accélérateur (si proportionnel) |
|---|---|---|---|---|
| 80 km/h | +0,62 g | −0,05 g | 0,67 g | 0,10 g |
| 120 km/h | +0,36 g | −0,09 g | 0,45 g | 0,07 g |
| 160 km/h | +0,18 g | −0,15 g | 0,33 g | 0,05 g |
| 180 km/h | +0,11 g | −0,19 g | 0,30 g | 0,04 g |

- **Lever complet** : franc, visible à toutes les vitesses s'il dure 0,2 s ou plus avec une position à 2 mm près ; à 12 mm, compter 0,3 s ou plus.
- **Lever partiel ou hésitation de 15 points** : à la limite sur la position seule, d'où l'intérêt du son.
- **Le couple n'est pas proportionnel à la pédale** : sur un moteur atmosphérique, l'essentiel du couple est souvent déjà là à mi-ouverture, surtout à bas régime. Passer de 100 à 85 % peut ne presque rien changer à l'accélération : ce geste serait alors **invisible par la physique**, seulement lisible dans le son, et sans coût en temps.
- **Distinguer franche et hésitante** : ne pas chercher la forme de la pédale, mais un **creux d'accélération suivi d'une remontée**, après avoir retiré l'accélération habituelle au même endroit. Une montée lente sans creux est une reprise franche ou progressive.
- Exclure 0,2 à 0,3 s autour de chaque changement de rapport.
- **Selon la voiture** : plus elle est puissante, plus l'écart est grand (GT3 à 160 km/h : 0,57 g entre pleine charge et pied levé) et plus un lever partiel se voit ; l'antipatinage et la suralimentation brouillent en revanche le lien entre pédale et accélération.

## Le son du moteur

- Moteur quatre temps à quatre cylindres : fréquence d'allumage = régime / 30. À 3 000 tr/min 100 Hz, à 6 000 tr/min 200 Hz, avec ses multiples et sous-multiples. **[établi]**
- Rapport engagé, régime et vitesse des roues motrices sont liés par un facteur fixe par rapport. Régime qui dépasse ce que donne la vitesse de la position : **patinage** (sortie) ; régime inférieur au freinage : **arrière qui se bloque ou rétrogradage sans coup de gaz**. Quel que soit le différentiel, le régime suit la moyenne des deux roues motrices : une seule roue qui patine se voit à moitié. Ne comparer régime et vitesse de position qu'en ligne, ou après correction de la trajectoire : 3 m d'écart sur un rayon de 25 m faussent la vitesse d'environ 12 %.
- **Charge ou relâché** : même régime, timbre et volume différents. Comparer à régime égal, jamais en volume brut. Un classement à trois niveaux (ouvert, intermédiaire, fermé) est plus réaliste qu'un pourcentage.
- **Coup de gaz** : montée brusque du régime, 0,1 à 0,3 s, juste avant la baisse du rapport.
- **Coupure de montée** : chute de régime vers la valeur du rapport suivant. Ce n'est pas un lever de pied.
- Pièges : décalage entre son et données, à mesurer pour chaque vidéo ; son des autres voitures ; caméra extérieure (effet Doppler : à 150 km/h, environ 14 % de fréquence en plus à l'approche et 11 % en moins à l'éloignement pour un point fixe). Préférer une caméra embarquée.

## Le son des pneus

- Un pneu fait du bruit quand ses pavés accrochent et lâchent en alternance ; il change à l'approche, à la limite et au-delà ([Bentley](https://speedsecrets.com/q-how-can-i-use-tire-noise-to-learn-to-drive-faster-at-the-limit/)). Un pneu à sculptures s'entend plus qu'un slick. **[admis]**
- Le crissement prouve une forte dérive, **pas** quelle extrémité glisse. Pour trancher : volant et rotation.
- Crissement tenu une seconde ou plus, volant stable : bon candidat pour la **glisse des quatre roues**. Crissement bref avec volant qui se réduit : survirage. Crissement qui grandit avec le volant : sous-virage. Crissement en ligne au freinage : pneu près du blocage.
- Dans un simulateur, ce son est calculé par le jeu : son seuil exact est à étalonner sur une voiture dont la dérive est connue.

## L'image : mesurer la dérive

La dérive de la voiture est l'angle entre son axe et sa trajectoire : c'est ce que la position et le volant ne donnent pas.

- **Principe** : avec une caméra **fixée rigidement** à la voiture, tout le décor semble fuir d'un point (foyer d'expansion) qui marque la direction du mouvement. Son écart horizontal au point visé quand la voiture roule droit est la dérive.
- **Sensibilité** : avec un champ de 60° sur 1 280 pixels, 1° vaut environ 19 pixels au centre de l'image. La glisse recherchée, 2 à 4° de plus que d'habitude, en fait 40 à 75.
- **Retirer la rotation d'abord** : à 35°/s, la voiture tourne de 0,6° par image à 60 i/s, soit une douzaine de pixels, identiques pour tout ce qui est loin comme près. Seul le mouvement dû au déplacement dépend de la distance. Le décor lointain donne la rotation, le sol proche donne la translation.
- **Position de la caméra** : la dérive mesurée varie d'un point à l'autre de la voiture, d'environ 0,7 à 2° par mètre vers l'arrière ou l'avant selon le rayon (57 / rayon en mètres). Ramener à l'essieu arrière avec la vitesse de lacet.
- **Caméra vers le sol** : méthode éprouvée en recherche. Le défilement du sol donne directement vitesse avant et latérale ; l'angle ne dépend pas de la hauteur de la caméra, contrairement aux vitesses ([Padoue 2024](https://research.unipd.it/retrieve/066d407a-d5c8-4a24-94ca-4e52956113c2/Serena2024real.pdf), proche d'un capteur optique du commerce d'après ses auteurs, sans chiffre d'erreur). Leur caméra filmait à 200 images par seconde ; à 60, le sol avance de 0,7 m par image à 150 km/h, donc flou et répétitions : chercher un champ large ou un décor plus lointain. **[mesuré]** pour la méthode, **[déduit]** pour la limite.
- **Caméras de poursuite** (Chase) : elles suivent avec un retard et un lissage propres au jeu. L'angle apparent de la voiture à l'écran mélange dérive et retard de caméra. À étalonner ou à éviter.
- **Caméra sur la roue avant** : angle réel des roues par rapport à la caisse, fumée, déformation du flanc. Utile pour confirmer, difficile à chiffrer.
- **Roulis et plongée** : le nez plonge au freinage et remonte au lâcher. Sur une caméra fixée au châssis suspendu, le tangage date la **fin du frein** et la reprise mieux que la position. **[déduit]**

## Combiner : quelle preuve pour quelle technique

| Technique | Preuve principale | Preuve secondaire | Piège à éliminer |
|---|---|---|---|
| Freinage en ligne | Décélération forte avant le volant | Rétrogradages, plongée | – |
| Trail braking | Décélération nettement au-dessus de celle « sans frein » pendant que le volant monte | Tangage, son relâché | Frein lâché, pneus qui freinent |
| Lever de pied | Son qui passe de chargé à relâché, sans décélération forte | Creux d'accélération | Changement de rapport, aspiration, pente |
| Reprise franche | Son chargé continu après la vitesse mini | Accélération sans creux | Changement de trajectoire |
| Reprise hésitante | Son chargé, relâché, chargé | Creux d'accélération face à l'habitude du lieu | Rapport, trafic, trajectoire |
| Sous-virage | Volant au-dessus de l'habitude pour ce lieu et cette vitesse | Crissement qui grandit, dérive faible à l'image | Ligne plus serrée |
| Survirage | Volant qui se réduit vite ou s'oppose | Dérive qui grandit à l'image | Ouverture normale en sortie |
| Glisse des quatre roues | Dérive à l'image au-dessus de l'habitude, stable au moins 1 s | Crissement tenu, volant stable, vitesse un peu plus basse | Survirage lent, vibreur |

Précautions, à l'œil comme avec un programme :
- **Se méfier de l'habitude** : une technique présente dans presque tous les passages se devine sans rien observer. Une méthode n'a de valeur que si elle fait mieux que « ce pilote fait ici ce qu'il y fait d'habitude ».
- Compter les fausses reconnaissances autant que les oublis, et vérifier sur des virages et des courses jamais vus.
- Comparer par virage au même endroit, pas à un seuil unique sur le tour.
- Ce que l'on apprend en observant un seul pilote contient ses habitudes. Sur un autre, s'appuyer sur la physique et dire « probable ».
- Annoncer ce qui reste indécidable plutôt que de choisir au hasard.

## Ce que donne la mesure

**[mesuré]** Décembre 2026, dans iRacing. Un pilote est traité comme un inconnu : on ne prend de sa voiture que la position sur le tour (60 fois par seconde, à 2 mm près), le volant (un pas d'un demi-degré, une image sur deux) et le rapport. Ses vraies pédales servent de vérité. Voiture de tourisme à propulsion (Toyota GR86 Cup) au Red Bull Ring, apprise sur quatre courses, jugée sur 201 passages propres de onze autres séances sur le sec, critères écrits avant.

| Geste | Erreur médiane | Neuf fois sur dix | Face à « il fait comme d'habitude » |
|---|---|---|---|
| Début du freinage | 0,7 m | 2,2 m | erreur moyenne divisée par 5 |
| Trail braking, présence | 268 sur 271 | 19 de trop | à peine mieux : le geste est presque toujours là |
| Trail braking, début (la voiture commence à tourner) | 1,5 m | 4,5 m | par 2,5 |
| Trail braking, fin du frein | 1,5 m | 6,8 m | par 4 |
| Frein gardé en commençant à tourner | 2,6 points de pédale | 8,5 | par 3 |
| Première reprise de l'accélérateur | 0,8 m | 3,7 m | par 5, sauf une touche légère, invisible |
| Pleine charge | 2,7 m | 14,6 m | par 2,7 |
| Lever de pied en virage | 12 sur 23 | 9 de trop | – |
| Place dans la largeur, au point le plus lent | 0,35 m | 0,94 m | par 2,6 |
| Vitesse mini | 0,6 km/h | 1,5 km/h | par 2,5 |

- **Ce qui rend la lecture possible** : comparer l'accélération de la voiture non pas à un seuil, mais à ce qu'elle vaut pied à fond et pied levé, à la même vitesse, sur le même rapport et dans un virage aussi serré. Il faut donc l'avoir apprise sur une voiture identique ; une course suffit.
- **Ce qui reste invisible, comme le calcul l'annonçait** : passer de 100 à 85 % d'accélérateur, et une touche de 10 à 20 % tôt dans le virage. Un pilote qui en a l'habitude paraît reprendre plus tard qu'en vrai, de 37 m au pire.
- **La place dans la largeur se devine en virage, pas en ligne droite.** La ligne de référence de ce simulateur est faite d'arcs mis bout à bout, tous les 20 m environ. Sa courbure saute à chaque raccord, et l'avancement d'une voiture y change d'allure d'autant plus qu'elle est loin de la ligne.
- **Une voiture faussée par un choc trompe tout** : elle ne va droit que le volant tourné, et 2° suffisent à décaler les repères de plusieurs mètres. Relever l'angle tenu en ligne droite et le retirer. Dans une course de 18 voitures, trois en étaient là (4,7° pour deux d'entre elles, 18° pour la dernière).
- **Pluie, avec une voiture apprise sur le sec** : la fin du frein (1,6 m) et la pression tiennent ; le début du trail braking, la reprise et la place dans la largeur, non.
- **Autre voiture**, pendant la mise au point : sur une monoplace école sans appui (Ray FF1600) à Oulton Park, même précision pour la fin du frein (1,4 m) et la reprise (1,3 m). Le début du trail braking y est flou dans un virage où la force latérale monte par paliers.
- **Sur un vrai adversaire**, dont une vidéo montre les feux stop : 64 freinages sur 66 retrouvés, un en trop, début à 0,01 s près et fin à 0,05 s.

## Vu d'en haut, avec une caméra que l'on place

**[mesuré]** Décembre 2026, dans iRacing, dont le replay accepte des caméras posées où l'on veut. Une caméra se tient à 60 m à la verticale de la voiture ; chaque image du sol se pose sur celle du même endroit, filmée pendant un tour dont chaque place est connue. La trajectoire en sort, la vitesse et les accélérations en découlent, et les pédales se lisent dans ces accélérations, apprises sur la même voiture. Contrôlé sur des tours dont on connaissait les pédales, avec deux voitures et sur deux circuits : place à 3 mm une fois sur deux et à 3 cm dans 99 % des cas, tous les freinages et tous les rapports retrouvés, la même pédale sur 97 à 99 % du tour.

- **Le sol porte une empreinte** : le grain du bitume, les taches et les lignes suffisent à poser une image au centimètre, sans rien savoir du circuit. Mais dans un jeu ce grain est un motif répété (tous les 5 m ici) : une image se pose aussi bien un motif à côté. C'est la suite des images, et non chacune, qui dit la bonne place.
- **Le haut de la pédale ne se voit pas** : un moteur donne souvent toute sa force bien avant le plancher (70 % de l'accélérateur sur une monoplace de 1 600 cm³, 80 à 85 % sur un coupé de 2,4 litres). Au-dessus, la voiture avance pareil : un accélérateur dosé là se lit à fond.
- **La glisse se voit** : l'angle de la voiture dans l'image, face à la direction où elle va, donne sa dérive. La voiture penche en virage, et son toit se décale : cela se corrige sur un tour connu.
- **L'heure d'une vidéo ne vient pas de son son.** Celui d'une autre voiture arrive 0,1 à 0,2 s après son mouvement ; le sien, non. Deux changements de caméra dont le moment est connu datent chaque image.
- **Il manque parfois une image à une vidéo** : comptées par leur rang, toutes celles qui suivent sont décalées de 0,017 s à 60 images par seconde, soit 0,7 m à 150 km/h. L'heure inscrite avec chaque image, elle, reste juste.
- **Un replay n'est pas toujours exact** : par endroits, la voiture y dérive de quelques centimètres pendant une demi-seconde, puis revient d'un coup (jusqu'à 20 cm, une fois en six tours). L'image le montre, elle ne peut pas le corriger.
- **Les feux stop** disent ce que le mouvement ne dit pas : un frein effleuré alors que l'accélérateur est encore enfoncé. Ceux d'une voiture suivie par le réseau s'allument parfois en retard sur son ralentissement, de 0,1 s au pire.
- **Vérifier sur sa propre voiture ne suffit pas** : le son et les feux des autres n'arrivent pas à la même heure. Il faut des contrôles qui se passent de la vérité : la place lue dans l'image contre l'avancement que donne le jeu, l'adhérence demandée, le temps au tour.

## Autres signes d'une technique

- Le volant d'un autre pilote est souvent transmis avec peu de finesse, en ligne comme à la télévision : les petites corrections disparaissent, le contre-braquage franc reste. Mesurer le pas et la cadence avant de compter des corrections.
- Volant habituel par virage : à construire avec **les autres tours de ce pilote**, pas avec ceux d'un autre ; deux pilotes ont des lignes différentes.
- Un écart de vitesse mini de 1 km/h à 80 km/h demande environ 2,5 % d'adhérence ou de rayon en plus : souvent une trajectoire différente, pas un geste différent.

## Sources

[Kegelman, Stanford](https://ddl.stanford.edu/publications/journal/insights-vehicle-trajectories-handling-limits-analysing-open-data-race-car), [Bentley, bruit des pneus](https://speedsecrets.com/q-how-can-i-use-tire-noise-to-learn-to-drive-faster-at-the-limit/), [Padoue 2024, dérive par caméra](https://research.unipd.it/retrieve/066d407a-d5c8-4a24-94ca-4e52956113c2/Serena2024real.pdf). Le reste est calculé.
