# Technique de pilotage

Les gestes du pilote dans un virage, et les réactions de la voiture : ce que c'est, à quoi ça sert, comment on le fait, comment on le reconnaît, avec quoi on le confond.
Pages voisines : [circuits.md](circuits.md) (quel virage demande quoi, apprendre une piste), [dynamique-et-pneus.md](dynamique-et-pneus.md) (pourquoi la voiture réagit), [disciplines.md](disciplines.md) (ovale, terre, drift, karting), [reconnaitre-sans-telemetrie.md](reconnaitre-sans-telemetrie.md) (voir ces gestes sans les pédales).

**Certitude** de chaque affirmation (échelle commune, voir [README](README.md#degrés-de-certitude)) : **[établi]** physique ou plusieurs sources solides ; **[mesuré]** une seule étude ; **[admis]** les formateurs sont d'accord, sans mesure publiée ; **[débattu]** des sources sérieuses se contredisent ; **[déduit]** notre calcul ou notre raisonnement, à vérifier.

Les principes valent pour toute voiture sur asphalte sec. « Selon la voiture » dit quand la règle change ; les exemples viennent de monoplaces école sans appui, de tourisme, de GT et de monoplaces à appui.

Sommaire : [1. L'idée centrale](#1-lidée-centrale) · [2. La trajectoire](#2-la-trajectoire) · [3. Le freinage](#3-le-freinage) · [4. Trail braking et rotation](#4-trail-braking-et-rotation) · [5. L'accélérateur](#5-laccélérateur) · [6. L'équilibre de la voiture](#6-léquilibre-de-la-voiture) · [7. Volant, pieds, boîte, regard, vibreurs](#7-volant-pieds-boîte-regard-vibreurs) · [8. Par type de virage](#8-par-type-de-virage) · [9. Tableau des confusions](#9-tableau-des-confusions) · [10. Ce qui change selon la voiture](#10-ce-qui-change-selon-la-voiture) · [11. Désaccords](#11-désaccords-entre-sources) · [Sources](#sources)

## 1. L'idée centrale

- Un pneu a un budget d'adhérence à partager entre freiner ou accélérer et tourner : le cercle d'adhérence. **[établi]** Sur un cercle parfait, 50 % en virage laisse 87 % au freinage, 75 % laisse 66 %, 90 % laisse 44 % (√(1 − x²)). **[déduit]** Le vrai contour est plutôt une ellipse irrégulière : ces chiffres sont un ordre de grandeur.
- Rouler vite, c'est garder ce budget dépensé de la première pression sur le frein jusqu'à la sortie, sans trou ni dépassement. La règle « 100 % du pneu » de [Bentley](https://speedsecrets.com/wp-content/uploads/2021/10/RossBentley-Trail-Braking-20210928-1.pdf) dit la même chose. **[admis]**
- Les pédales déplacent la charge : freiner ou lever charge l'avant (la voiture tourne mieux, l'arrière s'allège), accélérer charge l'arrière (l'avant tourne moins). Dans une voiture sans appui, le volant, le frein et l'accélérateur dirigent tous les trois ([Hales](https://www.pistonheads.com/news/blog/mark-hales-on-technique-shifting-the-weight-about/36496)). **[établi]**
- Les phases d'un virage : freinage en ligne, mise en virage (le volant part, le frein se relâche), rotation jusqu'au point de corde, reprise, ouverture du volant jusqu'au bord extérieur. Elles se chevauchent ; un bon passage n'a pas de frontière nette. **[admis]**
- Les pilotes rapides ne font pas tous pareil : deux pilotes dans la même voiture font des chronos proches avec des trajectoires mesurablement différentes ([Kegelman, Stanford](https://purl.stanford.edu/jh569zw7186)). **[mesuré]** Conséquence : un écart à la référence n'est pas une erreur tant qu'il ne coûte pas de temps.
- Les trajectoires de pilotes professionnels varient le moins là où la piste est le plus courbée ([même équipe](https://ddl.stanford.edu/publications/journal/insights-vehicle-trajectories-handling-limits-analysing-open-data-race-car)). **[mesuré]** Une dispersion au point de corde est donc plus parlante qu'une dispersion en ligne droite. **[déduit]**

## 2. La trajectoire

### Vocabulaire

| Terme | Sens |
|---|---|
| Point de freinage | Où le frein est enfoncé |
| Point de braquage (turn-in) | Où la voiture commence à tourner |
| Point de corde (apex, clipping point) | Où la voiture touche ou approche le plus l'intérieur |
| Vitesse mini | Le point le plus lent ; près du point de corde, rarement pile dessus |
| Point de reprise | Où l'accélérateur est réappliqué |
| Point de sortie (track-out) | Où la voiture revient au bord extérieur |

### Types de corde

| Corde | Ce que c'est | Effet | Quand |
|---|---|---|---|
| Géométrique | Au milieu, arc le plus large possible | Vitesse mini la plus haute, accélération plus tardive | Courbes rapides |
| Retardée (late apex) | On tourne plus tard et plus lentement, corde après le milieu | Sortie plus droite, pleine charge plus tôt | Virages lents, avant une accélération longue |
| Précoce (early apex) | On tourne trop tôt | Entrée rapide, puis la piste manque en sortie : il faut lever ou rajouter du volant | Faute dans la plupart des virages ; voulue quand toute la largeur n'est pas utile en sortie |
| Double corde | Deux contacts avec l'intérieur dans un long virage | Un seul arc relie les deux | Virage long, supérieur à 90° environ |

- Plus le virage est rapide, plus la trajectoire idéale est proche de la géométrique, car il reste peu d'accélération à gagner ([Driver61](https://driver61.com/uni/racing-line/), [Bentley cité par Wikipédia](https://en.wikipedia.org/wiki/Racing_line)). **[admis]**
- Plus la voiture accélère fort par rapport à son adhérence en virage, plus la corde recule ([Paradigm Shift](https://paradigmshiftracing.com/racing-basics/the-rules-of-the-racing-line?view=full)). Une voiture école peu puissante prend donc une corde moins tardive qu'une GT dans le même virage ; un kart, encore moins. **[admis]**
- L'arc d'entrée se resserre en continu (la vitesse baisse, donc le rayon possible aussi) : proche d'une spirale d'Euler, pas d'un arc de cercle. Une vitesse qui baisse régulièrement jusqu'à la corde est le signe principal d'une entrée juste (Paradigm Shift). **[admis]**

### Slow in, fast out

- **Définition** : accepter une entrée un peu plus lente pour placer la voiture et accélérer plus tôt. Une vitesse de sortie plus haute fait gagner du temps tout au long de la ligne droite, même si l'écart en km/h fond en route : 2 km/h de plus en sortie ne laissent que 0,1 à 0,35 km/h d'écart après 600 m. **[déduit]** Un gain d'entrée ne porte que sur quelques mètres.
- **Bien fait** : la vitesse mini est peut-être plus basse, mais la pleine charge arrive plus tôt et la vitesse reste supérieure jusqu'au freinage suivant.
- **Piège** : trop ralentir (over-slowing). La voiture n'a plus assez de vitesse pour pivoter, et le pilote remet les gaz avant la corde en poussant l'avant dehors ([Bentley](https://rossbentley.substack.com/p/speed-secrets-how-to-rotate-your)). **[admis]**
- **Selon la voiture** : une voiture peu puissante (Formula Ford, MX-5, kart) ne rattrape pas en ligne droite une vitesse perdue en virage ([Coach Dave](https://coachdaveacademy.com/tutorials/iracing-guide-ray-ff1600)) : « slow in » y coûte plus cher. Ordre de grandeur, 2 km/h de plus en sortie avant 600 m de ligne droite : 0,08 s en coupé de tourisme léger, 0,06 s en Formula Ford, 0,04 s en GT3, 0,03 s en F3. **[déduit]** (hypothèses dans [voitures.md](voitures.md#3-ordres-de-grandeur-comparés))
- **Dans les données** : comparer la vitesse mini, l'instant de pleine charge, la vitesse 50 à 100 m après la sortie et surtout le temps jusqu'au freinage suivant. La vitesse en bout de ligne droite dit peu de la sortie : le vent et l'aspiration y pèsent davantage. Juger sur la seule vitesse mini ou la seule vitesse de sortie trompe. Le juge est le temps, du freinage au freinage suivant.

### Reconnaître une trajectoire

| Ce qu'on cherche | Avec la position en plan (GPS, coordonnées du simulateur) | Avec la seule distance parcourue |
|---|---|---|
| Point de corde | Point le plus proche du bord intérieur | Invisible. La vitesse mini n'en est qu'une approximation |
| Corde précoce | Courbure forte **après** la vitesse mini, volant rajouté en sortie | Indice : reprise tôt puis lever ou plateau en sortie |
| Corde retardée | Courbure maximale avant la corde, puis sortie presque droite | Indice : vitesse mini plus tôt et plus basse, accélération plus franche ensuite |
| Largeur utilisée | Écart latéral à la ligne centrale | Invisible |

Le point le plus lent n'est **pas** le point de corde : il vient souvent un peu avant dans une corde retardée, et n'en est vraiment proche que dans un virage à rayon constant, corde au milieu ; si la vitesse est presque constante, il n'a plus de sens. **[déduit]**

## 3. Le freinage

### Freinage à la limite (threshold braking)

- **But** : la plus forte décélération possible, pour freiner le plus tard possible.
- **Comment** : montée rapide de la pression, plateau juste avant le blocage, puis relâchement. Sans appui, la pression optimale change peu avec la vitesse, donc un plateau assez long ; avec de l'appui, elle doit baisser à mesure que la voiture ralentit ([VRS](https://virtualracingschool.com/academy/iracing-career-guide/second-season/braking-technique/), [HP Academy](https://www.hpacademy.com/courses/professional-motorsport-data-analysis/braking-performance-braking-technique)). **[admis]**
- **Ordres de grandeur** :
  - Du premier contact à la course maximale de la pédale : 0,38 s en moyenne pour 7 pilotes de course contre 1,12 s pour 10 conducteurs ordinaires, dans un virage, en monoplace de 115 ch sans aide sur simulateur ([TU Delft, PLoS ONE 2017](https://pmc.ncbi.nlm.nih.gov/articles/PMC5679571)). **[mesuré]** Un professionnel en vraie voiture monte à une vitesse comparable ou plus vite (courbe de l'[essai TUM](https://arxiv.org/pdf/2005.10044), un seul pilote).
  - Règle de Bentley : environ deux tiers du freinage dans le premier tiers de la zone. **[admis]**
  - Décélération : environ 1 à 1,4 g sans appui, bien plus avec appui (17,4 m/s², soit 1,8 g, dans l'essai TUM). Les valeurs sans appui sont **[déduit]** ; mesurer la voiture sur elle-même vaut mieux.
- **Erreurs** : frein mou au début puis panique en fin de zone ; pression maximale tardive ; pression relâchée parce qu'on a freiné trop tôt, puis remise au braquage (HP Academy la cite comme faute type).
- **Reconnaître** : décélération proche du maximum de la voiture, atteinte en moins de 0,5 s environ, tenue. **Confusions** : une pente change la décélération de 0,01 g par pour-cent de pente ; une bosse fait un pic bref.

### Freinage en ligne

- Tout ou presque se fait avant de tourner. C'est aussi le **début** normal d'un trail braking : les deux se suivent, ils ne s'opposent pas.
- Finir tout le freinage avant de braquer est l'exception, pas la règle, pour les pilotes rapides ([Bentley](https://speedsecrets.com/when-should-i-trail-brake-when-shouldnt-i/)) ; utile surtout dans les virages rapides. **[admis]**
- **Reconnaître** : pression nulle avant que la force latérale monte.

### Petit freinage (brush, dab)

- Pression faible et brève pour charger l'avant, placer la voiture ou perdre quelques km/h entre deux virages. Trace symétrique, sans pic en début ([HP Academy](https://www.hpacademy.com/courses/professional-motorsport-data-analysis/braking-performance-braking-technique)). **[admis]**
- **Confusions** : pied qui repose sur la pédale (très faible, long, accélérateur ouvert) ; lever de pied (pas de pression du tout).

### Points de freinage

- Déplacer un point de freinage se fait par petits pas : une longueur de voiture à la fois (Bentley). **[admis]**
- Freiner plus tard n'est pas un but en soi : gain faible si la vitesse au braquage ne change pas, perte si la rotation est ratée. À 150 km/h, 5 m représentent 0,12 s de trajet, mais le gain réel est bien plus petit, puisqu'on ne gagne que la différence entre rouler vite et rouler freiné sur ces mètres. **[déduit]**

## 4. Trail braking et rotation

### Trail braking (freinage dégressif)

- **Définition** : garder du frein en commençant à tourner et le relâcher à mesure que le volant se braque.
- **But**, dans l'ordre de Bentley : garder les pneus à leur limite pendant la transition ; garder de la charge à l'avant pour tourner ; accessoirement freiner un peu plus tard.
- **Comment** : commencer à relâcher juste avant de braquer ; pression à peu près inversement liée à l'angle de volant ; derniers 10 à 15 % de pression pour contrôler l'assiette ; frein fini juste avant la corde ([Driver61](https://driver61.com/uni/trail-braking/)). Un geste continu, sans marche. **[admis]**
- **Preuves** : interrogés, des pilotes experts jugent que freiner jusqu'à la corde est le plus efficace dans la phase de freinage ([arXiv 2405.02620](https://arxiv.org/pdf/2405.02620.pdf)). Il apparaît aussi dans les passages optimaux calculés pour certains virages serrés ([SAE 2008](https://saemobilus.sae.org/papers/trail-braking-driver-input-parameterization-general-corner-geometry-2008-01-2986), résumé seulement). **[admis]** qu'il est utile dans les virages lents ; sa longueur idéale est **[débattu]**.
- **Quand** : plus il faut faire pivoter la voiture, plus il en faut. Long dans un virage lent et serré ; court ou nul dans une courbe rapide.
- **Selon la voiture** : dans une monoplace école sans appui, garder le frein plus longtemps que dans une voiture à appui, « diriger avec les freins » ([Esterson](https://www.iracing.com/?p=265113)). Dans une traction, le frein tenu est le principal moyen de faire pivoter l'arrière. **[admis]**

| Relâchement | Effet le plus fréquent | Trace |
|---|---|---|
| Tard et lent | Plus de rotation, jusqu'au survirage d'entrée | Frein qui s'étire, volant moindre que d'habitude |
| Tôt et vite | L'avant se décharge : sous-virage | Frein coupé net, puis volant rajouté |
| Trop de frein au volant braqué | Au choix : l'avant saturé (sous-virage) **ou** l'arrière qui part (survirage) | Point au-dessus de la droite frein-volant |
| Trop long | Voiture trop ralentie, ne pivote plus | Vitesse mini basse, atteinte tôt |

La troisième ligne est un double effet : Driver61 cite le survirage ; le sous-virage suit du cercle d'adhérence quand c'est l'avant qui sature. Le sens dépend de la répartition de freinage, de la charge et de l'angle de volant. **Ne jamais déduire l'équilibre de la voiture du seul frein : le lire dans la rotation.** **[admis]**

- **Reconnaître** : frein au-dessus d'un seuil **et** voiture qui tourne (force latérale ou volant), pression en baisse pendant ce temps. Sur un nuage frein-volant, les points suivent une droite descendante (HP Academy).
- **Ce qui le distingue** :
  - *Freinage en virage* : pression constante ou en hausse pendant qu'on tourne.
  - *Frein lâché au braquage* : la pression tombe à zéro en 0,1 à 0,2 s au début du virage. La voiture **continue pourtant à ralentir** sans frein (pneus qui glissent, moteur, air) : voir [la décélération sans frein](reconnaitre-sans-telemetrie.md#la-décélération-sans-frein). C'est la première cause de faux trail braking quand on n'a pas la pédale.
  - *Pied qui traîne* : quelques pour-cent sans effet sur la vitesse.

### Rotation au lâcher de frein

- **Définition** : pendant ou juste après le relâchement, la voiture pivote plus que le volant ne le demande, l'arrière dérivant légèrement, sans qu'il faille contre-braquer. C'est le but d'un trail braking réussi en virage lent. **[admis]**
- **Mécanisme** : tant que l'avant est chargé et l'arrière allégé, l'essieu arrière prend plus de dérive ; rendre à l'avant son adhérence latérale en relâchant le frein accentue le pivot. **[admis]**
- **Reconnaître** : vitesse de lacet supérieure à ce que donne d'habitude ce volant à cette vitesse, pendant le relâchement et environ 0,3 s après, sans volant opposé.
- **Confusions** : survirage (il faut contre-braquer, ou l'arrière continue de partir) ; changement de rayon de la trajectoire (le volant baisse parce que la courbe s'ouvre).

### Brake-turning, flick

- *Brake-turning* : freiner surtout pour faire pivoter, pas pour ralentir. Bentley le classe comme un usage du trail braking.
- *Appel-contre-appel* (Scandinavian flick) : braquer d'abord à l'opposé pour lancer la rotation. Rallye et surfaces glissantes ; sur asphalte, l'optimum calculé reste une conduite à faible dérive ([Tavernini et al.](https://eprints.soton.ac.uk/384111/), résumé seulement). **[mesuré]** À ne pas chercher en circuit.

## 5. L'accélérateur

### Reprise franche

- **Définition** : une seule montée jusqu'à la pleine charge, sans redescendre.
- **Bien fait** : l'accélérateur s'ouvre à mesure que le volant se redresse. Une fois engagés, les experts ne relâchent pas : ils corrigent au volant et à la trajectoire ([arXiv 2405.02620](https://arxiv.org/pdf/2405.02620.pdf)). Les meilleurs tours montrent un accélérateur presque tout ou rien ([étude F3 sur simulateur](https://pmc.ncbi.nlm.nih.gov/articles/PMC7857611)). **[admis]** : 13 participants dont 2 professionnels, sur une F3 à appui.
- **Selon la voiture** : peu de puissance et différentiel ouvert (Formula Ford), l'avant glisse à l'accélération, y aller franchement plutôt que très progressivement (Esterson) ; beaucoup de couple sans aide, doser à mesure que le volant se redresse ; antipatinage, il masque l'excès mais le coupe en motricité perdue. **[admis]**

### Reprise hésitante

- **Définition** : l'accélérateur monte, redescend, remonte.
- **Causes** : sous-virage d'accélération (on lève pour recharger l'avant) ; répété, c'est le « hobby horse » de [HP Academy](https://www.hpacademy.com/courses/data-analysis-fundamentals/the-data-analysis-tool-box-throttle-application) ; reprise trop tôt ; corde précoce ; survirage ; trafic ; manque de confiance.
- **Reprise trop tôt** : cause la plus citée. Elle pousse l'avant dehors, empêche de redresser le volant et **retarde** la pleine charge ([Blayze](https://blayze.io/blog/car-racing/does-an-earlier-throttle-application-mean-a-better-exit)). Mesurer donc l'instant de pleine charge **tenue**, pas celui de la première pression. **[admis]**
- **Ce qui la distingue** : un changement de rapport fait un creux bref (souvent 0,05 à 0,2 s) avec changement de rapport ; un coup de gaz au rétrogradage se fait frein enfoncé ; un palier (la pédale s'arrête sans redescendre) n'est pas une hésitation.

### Accélérateur de maintien (maintenance throttle)

- Ouverture partielle et stable pour garder la vitesse dans une longue courbe. Normal dans une courbe longue ; signe d'une entrée trop lente ou d'une reprise trop tôt dans un virage court. **[admis]**
- **Reconnaître** : 10 à 80 % d'ouverture, stable, vitesse à peu près constante.

### Lever de pied (lift)

| Variante | But | Trace |
|---|---|---|
| Lever de placement | Charger l'avant pour tourner dans une courbe rapide | Bref, avant ou au braquage, volant qui part ensuite |
| Lever de confiance | Peur, alors que l'adhérence restait | Force latérale sous le maximum habituel, pleine charge aussitôt après |
| Lever de correction | Sous-virage ou sortie trop large | En milieu ou fin de virage, volant déjà braqué |
| Lever pour économiser ou patienter (lift and coast) | Carburant, freins, écart avec la voiture devant | En ligne droite, avant le point de freinage |
| Lever de sécurité | Drapeau, incident devant | Hors de l'habitude du tour, lié à une autre voiture |

- Lever n'est pas neutre : à 160 km/h, une Formula Ford passe d'environ +0,2 g à −0,15 g, une GT3 de +0,5 à −0,1 g, frein moteur non compté. **[déduit]** Lever brusquement en plein virage peut provoquer le survirage au lever de pied.
- Un lever de confiance ne se prouve qu'avec une référence : un passage plus rapide au même endroit, ou une force latérale nettement sous le maximum (HP Academy). **[admis]**

### Roue libre (coasting)

- **Définition** : ni frein ni accélérateur.
- **[débattu]** HP Academy en fait un signal d'alarme : freinage trop tôt ou manque de confiance. Von Moltke (Blayze) juge normale une **courte** roue libre à la limite entre frein et accélérateur : une demi-longueur de voiture en épingle, quelques longueurs en courbe rapide. Ordre de grandeur : moins de 0,2 s en épingle, moins de 0,4 s en courbe rapide. **[déduit]**
- Un professionnel en cumule quand même : environ 2 s sur un tour de 63 s dans l'essai TUM.
- À juger par position : avant le freinage, presque toujours du temps perdu ; entre frein et accélérateur, seulement si elle est longue ou plus longue que dans les meilleurs passages.

## 6. L'équilibre de la voiture

### Angle de dérive

- **Dérive d'un pneu** (slip angle) : angle entre la direction de la roue et celle où elle avance. Un pneu ne crée de force latérale qu'avec de la dérive : « glisser » un peu est normal. **[établi]**
- La force monte avec l'angle, passe par un maximum, puis baisse. Angle du maximum : environ 3 à 7° pour des pneus de course, 10 à 15° pour des pneus de route ou de trackday ; les chiffres viennent de modèles et de propos d'ingénieurs, pas d'une mesure de chaque pneu ([Beckman](https://miata.net/sport/Physics/Part25.html) : 3,3° ; [discussion f1technical](https://www.f1technical.net/forum/viewtopic.php?p=83722) : 6° sur une courbe Goodyear, 10 à 15° en pneus de piste). Un pneu à carcasse diagonale travaille à des angles plus grands qu'un radial ([f1technical](https://f1technical.net/forum/viewtopic.php?p=67293)). **[déduit]** : aucune valeur en degrés n'est assez sûre pour un seuil.
- **Dérive de la voiture** (body slip) : angle entre l'axe de la voiture et sa trajectoire. Ce n'est pas la dérive des pneus. Même sans aucune glisse, l'axe s'écarte de la trajectoire de la géométrie du virage : environ (distance à l'essieu arrière) / rayon, soit environ 1 à 2° pour un rayon de 40 à 80 m, 3° à 25 m et 5 à 7° dans une épingle de 12 à 15 m, **de sens opposé** à la glisse de l'arrière. Un angle nul au centre peut donc cacher une vraie glisse : pour juger la glisse, ramener la dérive à l'essieu arrière (vitesse latérale − distance × vitesse de lacet) au lieu de lire l'angle brut au centre. **[déduit]**
- Équilibre : dérive avant plus grande que l'arrière = sous-virage ; arrière plus grande = survirage ; égales = neutre. **[établi]**

### Sous-virage

- **Sensation** : je braque plus, la voiture ne tourne pas plus.
- **Causes** : entrée trop rapide, frein lâché trop tôt, trop de volant d'un coup, reprise trop tôt, pneus avant usés ou froids, réglage.
- **Reconnaître** : le volant augmente alors que la force latérale plafonne ou baisse (HP Academy). Plus robuste : volant supérieur à celui qu'il faut d'habitude pour la même courbure à la même vitesse.
- **Confusions** : la courbe qui se resserre (volant et force montent ensemble) ; vitesse plus basse avec la même ligne (presque pas plus de volant nécessaire) ; sous-virage provoqué par un braquage trop brusque, qui n'est pas un défaut de la voiture : volant doux d'abord, puis brutal près de la corde.
- Une voiture en appui sur l'avant à pleine charge en sortie n'est pas forcément une faute (Paradigm Shift). **[débattu]**

### Survirage

| Variante | Quand | Cause |
|---|---|---|
| Au freinage | Frein enfoncé, avant ou pendant le braquage | Arrière allégé, trop de frein arrière, blocage au rétrogradage |
| Au lever de pied | L'accélérateur se ferme en virage | Transfert vers l'avant et frein moteur sur l'arrière. Courant sur les voitures à moteur central |
| À l'accélération | L'accélérateur s'ouvre, volant braqué | Pneus arrière saturés. Courant avec une propulsion puissante ; rare à haute vitesse dans une voiture peu puissante ; absent d'une traction |
| Sec (snap) | Départ très brusque de l'arrière | Deux cas courants : l'avant reprend d'un coup, volant trop braqué après un sous-virage ; ou l'arrière reprend, contre-braquage encore en place, et la voiture part de l'autre côté |

- **Reconnaître** : rotation supérieure à celle demandée, puis volant qui se réduit ou passe à l'opposé (contre-braquage). Le contre-braquage est la preuve la plus nette mais arrive **après** le début de la glisse, et un petit survirage se corrige sans passer par zéro.
- Les professionnels passent régulièrement près de la limite de stabilité et parfois au-delà ([Kegelman](https://purl.stanford.edu/jh569zw7186)). Un survirage bref n'est donc pas une faute en soi. **[déduit]**

### Glisse des quatre roues (four-wheel drift)

- **Définition** : l'avant et l'arrière dérivent ensemble, plus que d'habitude, la voiture légèrement en travers, tenue surtout à l'accélérateur, sans contre-braquage franc.
- Moss (1955) : provoquer le départ de l'arrière par un léger freinage au braquage, remettre les roues avant droites, puis ne plus bouger le volant et doser à l'accélérateur. Paul Frère : pas de frontière nette entre dérive et dérapage ; on parle de drift quand les roues avant pointent encore à peu près vers l'intérieur, ou sont droites à la limite (cités par le [forum Autosport](https://forums.autosport.com/topic/139579-four-wheel-drift/)). **[admis]**
- Époque et pneus : très visible avec les pneus étroits d'alors, à grands angles de dérive ; discrète avec des pneus modernes.
- **Ce qu'on en attend dans les données** :
  - volant **proche de l'habitude** pour cette courbe, stable. À courbure égale, l'angle des roues vaut empattement / rayon + dérive avant − dérive arrière : si les deux augmentent autant, il ne change pas ;
  - rotation régulière, sans pic ;
  - dérive de la voiture élevée et **stable**, au moins une seconde ;
  - accélérateur ouvert ou modulé ;
  - vitesse qui baisse un peu plus que d'habitude : les pneus en forte dérive freinent la voiture. **[déduit]**
- **Volant nettement réduit** : l'arrière glisse plus que l'avant, donc rotation ou survirage. Les roues presque droites de Moss décrivent une technique d'époque, à grands angles. Comme le volant seul ne montre rien, il faut la dérive de l'arrière. **[déduit]**

| À ne pas confondre | Différence |
|---|---|
| Survirage | L'arrière glisse seul ; volant réduit vite ou opposé ; bref |
| Powerslide | Arrière en patinage, contre-braquage tenu, moteur qui monte en régime |
| Sous-virage | L'avant glisse seul ; volant au-dessus de l'habitude ; dérive de la voiture normale ou faible |
| Drift (discipline) | Très grands angles, contre-braquage permanent, plus lent |

- **Est-ce rapide ?** Un peu de glisse est bon, l'arrière ne doit jamais être complètement posé, mais sans excès (Esterson) ; trop glisser surchauffe les pneus (Coach Dave, pour iRacing). **[admis]** Ni une faute ni un exploit : le chrono du passage tranche.

### Tête-à-queue, blocage

- **Tête-à-queue** : la voiture dépasse l'angle récupérable. La vitesse de lacet lors des sorties était de 272°/s en moyenne chez les conducteurs ordinaires contre 124°/s chez les pilotes (TU Delft), avec une très grande dispersion : la perte de contrôle se lit dans la rotation, mais ces chiffres ne sont pas des seuils.
- **Blocage** : la roue tourne nettement moins vite que la voiture. Le maximum d'adhérence au freinage est vers 8 % de glissement dans le modèle de Beckman, plus souvent cité vers 10 à 15 % : un glissement de quelques pour-cent est donc **normal** au freinage. **[admis]**
- Roue avant intérieure qui se bloque au braquage : fréquente en trail braking (elle est la moins chargée). Roues arrière qui se bloquent au rétrogradage : coup de gaz manqué.

### Rattraper

Gestes de base, propres au bitume sec. **[admis]** ([VRS](https://virtualracingschool.com/academy/iracing-career-guide/second-season/car-control/), [Driver61](https://driver61.com/uni/oversteer/))

| Problème | Geste | À ne pas faire |
|---|---|---|
| Sous-virage à l'entrée ou au milieu | Cesser d'ajouter du volant, le rouvrir un peu ; lever doucement ou garder un filet de frein ; attendre que l'avant reprenne | Braquer davantage ; tout lâcher d'un coup, car l'avant reprend et l'arrière part |
| Sous-virage à l'accélération | Marquer un palier ou réduire un peu les gaz, puis rouvrir le volant | Insister pied au plancher |
| Survirage à l'accélération | Contre-braquer aussitôt, regarder où l'on veut aller, réduire les gaz sans les couper | Lever d'un coup |
| Survirage au lever ou au freinage | Contre-braquer, relâcher le frein ; en propulsion, un filet de gaz recharge l'arrière ; en traction, accélérer tire la voiture droite | Freiner plus fort |
| Fin de la glisse | Ramener le volant **dès que la rotation ralentit**, avant que la voiture soit droite | Garder le contre-braquage : la voiture part de l'autre côté (contre-coup) |
| Roue bloquée | Relâcher juste assez pour que la roue reparte, puis reprendre | Garder la pression, ou tout lâcher |
| Deux roues dans l'herbe en sortie | Garder le volant presque droit, ralentir doucement, revenir à petit angle | Tirer sur le volant pour revenir : les roues accrochent d'un coup et la voiture traverse la piste |
| Tête-à-queue engagé | Frein à fond et débrayer ; tenir le frein jusqu'à l'arrêt, repartir quand la piste est libre | Lâcher le frein : la voiture repart en travers de la piste |

- **La correction vient de l'anticipation** : plus elle est précoce, plus elle est petite. La main suit le regard, d'où la consigne de regarder la sortie.
- **S'y entraîner** : à basse vitesse, sur piste mouillée ou pneus froids, en simulateur ou sur aire de dérapage ([progression-et-mental.md](progression-et-mental.md#5-exercices)).

## 7. Volant, pieds, boîte, regard, vibreurs

### Volant

- **Ouverture en sortie** : le volant se redresse en proportion de l'accélérateur (experts, arXiv 2405.02620). Ne pas redresser alors que la piste le permet garde de la force latérale et freine la voiture ([Data for Drivers](https://speedsecrets.com/wp-content/uploads/2018/01/Data-for-Drivers-PRINT-Full.pdf)). **[admis]**
- **Douceur** : un volant calme n'est pas une preuve de qualité. Les pilotes bougeaient le volant **plus vite** en virage que les autres en fin d'étude (16,8 contre 12,0°/s ; écart non significatif à la première séance, TU Delft) et un professionnel fait plus de corrections qu'un logiciel de conduite autonome (TUM, un seul pilote). À l'inverse, dans l'[étude F3](https://pmc.ncbi.nlm.nih.gov/articles/PMC7857611), les tours rapides vont plutôt avec un volant moins dispersé, sans tendance nette entre groupes. **[débattu]** Ne jamais noter la douceur seule.
- **Deux temps au braquage** (doux puis brusque près de la corde) : braquage trop tôt, corde mal visée (HP Academy). **[admis]**

### Rétrogradage et coup de gaz

- **But du coup de gaz** (blip) : accorder le régime au rapport inférieur. Sans lui, l'embrayage ou la boîte freinent l'arrière, qui peut décrocher.
- **Quand** : au milieu du freinage, en ligne ; ni dans la toute première attaque, ni après le braquage ([Blayze](https://blayze.io/blog/car-racing/what-is-rev-matching)). **[admis]**
- **Selon la boîte** : **[admis]**
  - *H synchronisée* (voiture de route) : embrayage à chaque passage, talon-pointe à la descente.
  - *H à crabots* (monoplaces école, anciennes voitures de course) : montée en levant brièvement, sans embrayage ; descente avec un coup de gaz franc (exemple de la Formula Ford : Esterson, Coach Dave).
  - *Séquentielle* : un cran à la fois ; coupure d'allumage à la montée ; coup de gaz du pilote ou automatique à la descente.
  - *Palettes* : la voiture fait la coupure et le coup de gaz ; elle refuse un rétrogradage qui ferait sauter le régime.
- **Quand monter le rapport** : au régime où la force aux roues du rapport suivant dépasse celle du rapport en place, souvent un peu après le régime de puissance maximale, pas forcément au rupteur. **[établi]** Un passage dans un virage près de la limite secoue la voiture : le faire avant ou après.
- **Choisir le rapport d'un virage** : le plus court donne plus de force et de frein moteur, le plus long une voiture plus calme et un changement de moins. Entre deux rapports, essayer les deux au chrono jusqu'au bout de la ligne droite. **[admis]**
- **Reconnaître** : pic d'accélérateur bref, frein enfoncé, rapport qui baisse. À exclure des reprises et des hésitations.
### Pied gauche ou pied droit

| | Pied droit au frein, talon-pointe | Pied gauche au frein |
|---|---|---|
| Principe | Le pied droit freine, son bord ou son talon donne le coup de gaz ; le gauche débraye | Un pied par pédale |
| Avantage | Compatible avec un embrayage à chaque rapport | Pas de temps de transfert, enchaînement frein puis accélérateur plus lisse, relâchement plus fin ([Driver61](https://driver61.com/uni/left-foot-braking/)) |
| Limite | Un temps mort entre les pédales | Pied gauche peu entraîné ; boîte en H avec embrayage ; colonne de direction gênante sur certaines voitures |

- **Chevauchement** frein et accélérateur : court, il adoucit la transition ; voulu, un léger frein pédale ouverte charge l'avant dans une courbe presque à fond, garde un turbo en charge ou stabilise la voiture ; long et involontaire, c'est du temps perdu et des freins qui chauffent. **[admis]**
- En simulation, presque toutes les voitures permettent le pied gauche, et c'est la pratique courante. Apprendre par étapes : freinages en ligne d'abord, puis relâchement progressif. **[admis]**

### Regard

- **Règle des formateurs** : regarder une étape plus loin que ce que fait la voiture. Pendant le freinage et le braquage, la corde ; à la corde, la sortie ; en sortie, le virage suivant. Les repères proches se lisent en vision périphérique, et la tête tourne avec le regard ([Driver61](https://driver61.com/uni/vision/)). **[admis]**
- **Mesures** : la tête d'un pilote anticipe la rotation de la voiture d'environ 0,9 s sur piste réelle ([Land et Tatler 2001](https://discovery.dundee.ac.uk/en/publications/steering-with-the-head-the-visual-strategy-of-a-racing-driver/)) et 0,65 s sur simulateur ([étude 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12302049/)). Le regard saute vers l'intérieur du virage avant le braquage, puis quitte la corde pour la sortie **avant** d'y être ; 1,4 % seulement des regards vont au décor sans repère. **[admis]** : deux études d'un seul pilote chacune.
- **Erreurs** : fixer le vibreur à toucher, fixer la voiture de devant (on copie ses erreurs), fixer le danger (la voiture tend à suivre le regard). **[admis]**

### Vibreurs

- Prendre un vibreur plat raccourcit ou élargit la trajectoire. Un vibreur haut décharge un côté : la voiture saute, l'avant élargit. Les voitures basses, raides et légères y sont les plus sensibles. **[admis]** Types de vibreurs et usage : [circuits.md](circuits.md#4-vibreurs-relief-largeur).
- **Dans les données** : pics brefs de force latérale et de rotation, vibration du volant. Lisser avant de conclure à une glisse.

## 8. Par type de virage

| Type | Priorité | Technique attendue | Trace d'un bon passage | Erreur type |
|---|---|---|---|---|
| Épingle, lent serré | Pivoter, sortir droit | Trail braking long, corde retardée, reprise franche | Vitesse en V, peu de temps au minimum | Trop ralentir, gaz avant la corde |
| Moyen, 90° | Équilibre entrée et sortie | Trail braking court à moyen | Vitesse entre V et U | Frein lâché d'un coup au braquage |
| Rapide | Stabilité, vitesse mini | Frein fini tôt ou simple lever, corde proche du milieu | Vitesse en U, longue force latérale stable | Lever de confiance, entrée trop rapide |
| À fond | Ne pas lever | Trajectoire large, volant minimal | Accélérateur plein, vitesse qui baisse à peine | Micro-lever, trop de volant |
| Double corde | Un seul arc | Pas d'aller-retour de vitesse entre les deux cordes | Une seule vitesse mini | Accélérer puis refreiner |
| Qui se referme | Attendre | Freinage prolongé, corde très tardive | Vitesse mini tardive | Corde précoce, sortie trop large |
| Qui s'ouvre | Accélérer tôt | Corde plus précoce | Pleine charge avant la moitié du virage | Attendre pour rien |
| Enchaînement, chicane | Le dernier virage | Sacrifier le premier pour bien placer le dernier | Vitesse de sortie du dernier virage | Optimiser chaque virage seul |

- Règle de Bentley pour la forme de la vitesse : en V sous environ 65 mph (105 km/h), en U au-dessus, voitures à appui et trajectoires en losange à part. **[admis]**
- Juger un enchaînement sur sa **somme**, jamais virage par virage : perdre au premier peut être le bon choix.
- Dévers favorable : plus d'adhérence, vitesse mini plus haute. Contre-dévers et sommet de bosse : moins. Montée : freinage plus court ; descente : plus long.

## 9. Tableau des confusions

| Trace vue | Peut être | Ce qui tranche |
|---|---|---|
| Décélération en virage | Trail braking ; frein lâché mais pneus qui freinent ; lever ; montée | Pédale ; sinon niveau de la décélération comparé à ce que la voiture perd sans frein |
| Volant qui diminue en virage | Rotation, survirage naissant, courbe qui s'ouvre, fin du virage | Lacet divisé par vitesse : s'il se maintient, la voiture pivote |
| Volant qui augmente | Sous-virage, virage qui se resserre, correction de ligne | La force latérale suit ou non |
| Creux d'accélérateur | Hésitation, changement de rapport, coup de gaz, trafic, vibreur | Rapport, frein, voiture proche, durée |
| Vitesse mini basse | Trop ralenti, corde retardée voulue, trafic, faute | Vitesse de sortie et temps jusqu'au freinage suivant |
| Glisse de l'arrière | Survirage, glisse des quatre roues, rotation voulue, vibreur | Volant, durée, glisse de l'avant |
| Passage plus lent que d'habitude | Erreur, attaque, défense, économie, drapeau | Voiture proche, verdict d'iRacing, [course-et-strategie.md](course-et-strategie.md) |

## 10. Ce qui change selon la voiture

| | Sans appui ni aide (Formula Ford, MX-5) | GT3 (appui, ABS, antipatinage) | Monoplace à fort appui |
|---|---|---|---|
| Pression de frein | Plateau, même pression à toute vitesse | Plein pied puis relâchement, ABS en limite | Pic très haut puis baisse avec la vitesse |
| Trail braking | Long, outil principal de rotation | Présent, plus d'appui avant recherché | Plus court, voiture posée |
| Glisse tolérée | Un peu, visible | Peu | Très peu |
| Reprise | Franche, l'avant glisse | L'antipatinage masque les excès | Dosée en virage lent, franche avec la vitesse |
| Blocage | Fréquent, coûteux | Rare grâce à l'ABS | Fréquent en fin de freinage |
| Vitesse en courbe rapide | Limitée par le pneu seul | Augmente avec la vitesse | Augmente beaucoup avec la vitesse |

Une traction (roues avant motrices) suit les mêmes règles de trajectoire qu'une propulsion (Paradigm Shift), mais son survirage vient du lever ou du frein, pas de l'accélérateur. Détail : [voitures.md](voitures.md).

Les repères chiffrés (degrés de dérive, pression, g) ne passent pas tels quels d'une voiture à l'autre : les mesurer sur la voiture elle-même. **[admis]**

## 11. Désaccords entre sources

| Sujet | Positions | Comment s'en servir |
|---|---|---|
| La ligne droite qui suit change-t-elle la trajectoire idéale ? | Oui (Driver61, école classique) ; non, seule l'accélération possible compte (Paradigm Shift) | Ne pas affirmer. Comparer les temps jusqu'au freinage suivant |
| Où finit le frein ? | Juste avant la corde (Driver61) ; 5 à 10 % tenus jusqu'à l'accélérateur (VRS) ; cela dépend du virage (Bentley) | Comparer aux meilleurs passages du pilote |
| Reprendre l'accélérateur tôt est-il bon ? | Souvent non (Blayze) ; franchement, en Formula Ford (Esterson) | Ce n'est pas contradictoire : franchement **quand** la voiture est prête |
| Roue libre | Alarme (HP Academy) ; normale si courte (von Moltke) | Regarder la durée et la position |

## Sources

Formateurs et écoles : [Bentley, trail braking (PDF)](https://speedsecrets.com/wp-content/uploads/2021/10/RossBentley-Trail-Braking-20210928-1.pdf), [Bentley, quand l'utiliser](https://speedsecrets.com/when-should-i-trail-brake-when-shouldnt-i/), [Driver61 : trajectoire](https://driver61.com/uni/racing-line/), [trail braking](https://driver61.com/uni/trail-braking/), [survirage](https://driver61.com/uni/oversteer/), [regard](https://driver61.com/uni/vision/), [phases du virage](https://driver61.com/uni/corner-phases/), [pied gauche](https://driver61.com/uni/left-foot-braking/), [talon-pointe](https://driver61.com/uni/how-to-heel-and-toe/), [Paradigm Shift Racing](https://paradigmshiftracing.com/racing-basics/the-rules-of-the-racing-line?view=full), [VRS, freinage](https://virtualracingschool.com/academy/iracing-career-guide/second-season/braking-technique/), [Blayze](https://blayze.io/blog/car-racing/coasting-on-the-track), [Mark Hales](https://www.pistonheads.com/news/blog/mark-hales-on-technique-shifting-the-weight-about/36496).
Lecture des données : HP Academy ([freinage](https://www.hpacademy.com/courses/professional-motorsport-data-analysis/braking-performance-braking-technique), [volant](https://hpacademy.com/courses/data-analysis-fundamentals/the-data-analysis-tool-box-steering-application), [équilibre](https://hpacademy.com/courses/professional-motorsport-data-analysis/cornering-performance-steering-data-and-balance), [accélérateur](https://www.hpacademy.com/courses/data-analysis-fundamentals/the-data-analysis-tool-box-throttle-application)), [Data for Drivers](https://speedsecrets.com/wp-content/uploads/2018/01/Data-for-Drivers-PRINT-Full.pdf).
Mesures et recherche : [TU Delft, PLoS ONE 2017](https://pmc.ncbi.nlm.nih.gov/articles/PMC5679571), [TUM 2020](https://arxiv.org/pdf/2005.10044), [F3 sur simulateur 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC7857611), [entretiens d'experts 2024](https://arxiv.org/pdf/2405.02620.pdf), [Kegelman, Stanford](https://purl.stanford.edu/jh569zw7186), [Tavernini et al. 2013](https://eprints.soton.ac.uk/384111/) (résumés seulement pour les deux derniers).
Formula Ford : [Max Esterson](https://www.iracing.com/?p=265113), [Coach Dave Academy](https://coachdaveacademy.com/tutorials/iracing-guide-ray-ff1600).
