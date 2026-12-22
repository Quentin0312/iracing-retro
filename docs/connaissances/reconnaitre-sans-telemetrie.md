# Reconnaître une technique sans télémétrie

Lire cette page pour estimer le pilotage d'une voiture dont on n'a **pas les pédales** : un autre pilote dans un replay, à partir de la position, du volant, du rapport, du son et de l'image. Les techniques elles-mêmes sont dans [technique-pilotage.md](technique-pilotage.md). Ce que le replay donne exactement : [format-trace.md](../format-trace.md).

Presque tout ici est **[déduit]** : des calculs d'ordre de grandeur pour une FF1600, avec leurs hypothèses, destinés à orienter la recherche. **Ils sont à vérifier sur une course dont on a la télémétrie.** Échelle de certitude : [README](README.md#degrés-de-certitude).

**Données nécessaires** : cette page suppose une relecture du replay en vitesse normale (x1) qui enregistre position, volant et rapport à chaque image. **Les fichiers gardés aujourd'hui ne suffisent pas** : la trace est lue en x16 (une valeur toutes les 0,27 s environ), sans volant ni rapport des autres, et le `lap_pct` de `telemetrie.json.gz` est arrondi à 5 décimales, soit 4 cm : trop grossier pour en tirer une accélération fine. Le régime d'un autre pilote (`CarIdxRPM`) est figé : il ne vient que du son.

Hypothèses des calculs : 82 kW au moteur, 88 % à la roue, 490 kg avec pilote et essence, surface de traînée 0,55 m², adhérence 1,3 g, roulement 1,8 %. Une erreur de 20 % sur l'une d'elles ne change pas les conclusions.

## Ce que chaque donnée peut prouver

| Donnée | Prouve | Ne prouve pas |
|---|---|---|
| Position sur le tour à 60 Hz | Vitesse, décélération forte, début du freinage, vitesse mini, temps | Trajectoire en largeur, courbure réelle, dérive |
| Volant | Braquage, corrections, contre-braquage, ouverture en sortie | La glisse, tant qu'on ne sait pas combien la voiture tourne vraiment |
| Rapport | Rétrogradages et leur place dans le freinage | L'usage de l'embrayage |
| Son du moteur | Régime, donc vitesse des roues arrière ; charge ou relâché | L'ouverture exacte |
| Son des pneus | Un pneu près de la limite ou au-delà | Lequel, sans autre indice |
| Image, caméra fixée à la voiture | Dérive de la voiture, rotation, roulis, plongée | Les pédales |
| Image, caméra extérieure | Dérive visible, angle des roues avant, fumée, poussière | Les petits angles |

La position sur le tour est **une seule dimension** : la courbure doit venir d'ailleurs (tracé du circuit), et la ligne exacte du pilote reste inconnue.

## La décélération sans frein

Une voiture ralentit même pied levé. Ordres de grandeur :

| Cause | Décélération |
|---|---|
| Air et roulement, à 80 / 120 / 160 km/h | 0,05 / 0,09 / 0,15 g |
| Frein moteur, rapport engagé | environ 0,05 à 0,1 g, plus en rapport court |
| Pneus en dérive au maximum d'appui | adhérence × sinus de l'angle : 1,3 g × sin(5°) ≈ 0,11 g |
| Pente | 0,01 g par pour-cent |
| **Total plausible en plein virage, pied levé** | **environ 0,2 à 0,35 g** |

Conséquences :
- Une décélération en virage **sous 0,3 g environ ne prouve pas le frein**. C'est l'explication la plus probable des freinages finis en ligne pris pour du trail braking.
- Les derniers 10 à 20 % de pression d'un trail braking (0,1 à 0,25 g) se perdent dans ce bruit : la **fin** du frein lue sur la position est floue par nature. Mieux vaut chercher la rupture de pente que le passage par zéro.
- Le seuil se mesure sur la voiture : décélération en virage quand on sait que le frein est relâché, par tranche de vitesse et de force latérale.
- Meilleur test du trail braking : au moment où le volant atteint, disons, la moitié de son maximum, la décélération est-elle nettement au-dessus de celle d'une voiture pied levé au même endroit ?

## La fausse accélération due à la trajectoire

La position est mesurée **le long du circuit**, sur sa ligne de référence (hypothèse à vérifier pour iRacing). Une voiture à l'intérieur avance plus vite sur cette ligne que sa vitesse réelle, une voiture à l'extérieur moins vite : facteur 1 / (1 − décalage / rayon).

| Virage | La voiture traverse | En | Fausse variation de vitesse | Fausse accélération |
|---|---|---|---|---|
| Rayon 25 m, 64 km/h | 6 m | 1,5 s | environ 24 % | environ 0,3 g |
| Rayon 50 m, 91 km/h | 8 m | 1,5 s | environ 16 % | environ 0,3 g |
| Rayon 100 m, 129 km/h | 8 m | 2 s | environ 8 % | environ 0,15 g |

(chaque rayon à sa vitesse limite, 1,3 g). Même sans traverser la piste, un décalage constant crée un saut de vitesse apparente à l'entrée et à la sortie du virage, là où la courbure change. C'est du même ordre que l'effet de l'accélérateur : **première suspecte des fausses reprises hésitantes et du flou autour de la corde**.

Parades :
- Comparer au même endroit entre pilotes ou entre tours : la trajectoire étant presque la même, l'erreur s'annule en grande partie. Les trajectoires de pilotes varient le moins au plus fort de la courbure ([Kegelman](https://ddl.stanford.edu/publications/journal/insights-vehicle-trajectories-handling-limits-analysing-open-data-race-car)).
- Séparer par la durée : l'effet de trajectoire est lent (1 à 2 s), un geste d'accélérateur plus rapide (0,1 à 0,5 s, visible à partir de 0,2 à 0,3 s).
- Corriger avec la ligne de ma voiture (latitude et longitude du `.ibt`) prise comme ligne type du virage.

## Finesse de la position

Bruit d'accélération d'une régression du second degré sur toutes les images (60 par seconde) d'une fenêtre : **[déduit]**

| Durée totale de la fenêtre | Position à 2 mm près | Position à 12 mm près (arrondi de `lap_pct`) |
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

- **Lever complet** : franc, visible à toutes les vitesses s'il dure 0,2 s ou plus.
- **Lever partiel ou hésitation de 15 points** : à la limite sur la position seule, d'où l'intérêt du son.
- **Le couple n'est pas proportionnel à la pédale** : sur un moteur atmosphérique, l'essentiel du couple est souvent déjà là à mi-ouverture, surtout à bas régime. Passer de 100 à 85 % peut ne presque rien changer à l'accélération : ce geste serait alors **invisible par la physique**, seulement lisible dans le son, et sans coût en temps. À vérifier sur `rpm`, `throttle` et l'accélération du `.ibt`.
- **Distinguer franche et hésitante** : ne pas chercher la forme de la pédale, mais un **creux d'accélération suivi d'une remontée**, après avoir retiré l'accélération habituelle au même endroit. Une montée lente sans creux est une reprise franche ou progressive.
- Exclure 0,2 à 0,3 s autour de chaque changement de rapport (`CarIdxGear`).

## Le son du moteur

- Moteur quatre temps à quatre cylindres : fréquence d'allumage = régime / 30. À 3 000 tr/min 100 Hz, à 6 000 tr/min 200 Hz, avec ses multiples et sous-multiples. **[établi]**
- Rapport engagé, régime et vitesse des roues arrière sont liés par un facteur fixe par rapport. Régime qui dépasse ce que donne la vitesse de la position : **patinage** (sortie) ; régime inférieur au freinage : **arrière qui se bloque ou rétrogradage sans coup de gaz**. Avec un différentiel ouvert, le régime suit la moyenne des deux roues.
- **Charge ou relâché** : même régime, timbre et volume différents. Comparer à régime égal, jamais en volume brut. Un classement à trois niveaux (ouvert, intermédiaire, fermé) est plus réaliste qu'un pourcentage.
- **Coup de gaz** : montée brusque du régime, 0,1 à 0,3 s, juste avant la baisse du rapport.
- **Coupure de montée** : chute de régime vers la valeur du rapport suivant. Ce n'est pas un lever de pied.
- Pièges : décalage entre son et données, à mesurer pour chaque vidéo ; son des autres voitures ; caméra extérieure (effet Doppler : à 150 km/h, environ 14 % de fréquence en plus à l'approche et 11 % en moins à l'éloignement pour un point fixe). Préférer une caméra embarquée.

## Le son des pneus

- Un pneu fait du bruit quand ses pavés accrochent et lâchent en alternance ; il change à l'approche, à la limite et au-delà ([Bentley](https://speedsecrets.com/q-how-can-i-use-tire-noise-to-learn-to-drive-faster-at-the-limit/)). Un pneu à sculptures, comme celui de la FF1600, s'entend plus qu'un slick. **[admis]**
- Le crissement prouve une forte dérive, **pas** quelle extrémité glisse. Pour trancher : volant et rotation.
- Crissement tenu une seconde ou plus, volant stable : bon candidat pour la **glisse des quatre roues**. Crissement bref avec volant qui se réduit : survirage. Crissement qui grandit avec le volant : sous-virage. Crissement en ligne au freinage : pneu près du blocage.
- iRacing calcule ce son à partir de son modèle : son seuil exact est à étalonner sur ma voiture, où la dérive est connue.

## L'image : mesurer la dérive

La dérive de la voiture est l'angle entre son axe et sa trajectoire : c'est ce que la position et le volant ne donnent pas.

- **Principe** : avec une caméra **fixée rigidement** à la voiture, tout le décor semble fuir d'un point (foyer d'expansion) qui marque la direction du mouvement. Son écart horizontal au point visé quand la voiture roule droit est la dérive.
- **Sensibilité** : avec un champ de 60° sur 1 280 pixels, 1° vaut environ 19 pixels au centre de l'image. La glisse recherchée, 2 à 4° de plus que d'habitude, en fait 40 à 75.
- **Retirer la rotation d'abord** : à 35°/s, la voiture tourne de 0,6° par image à 60 i/s, soit une douzaine de pixels, identiques pour tout ce qui est loin comme près. Seul le mouvement dû au déplacement dépend de la distance. Le décor lointain donne la rotation, le sol proche donne la translation.
- **Position de la caméra** : la dérive mesurée varie d'un point à l'autre de la voiture, d'environ 0,7 à 2° par mètre vers l'arrière ou l'avant selon le rayon (57 / rayon en mètres). Ramener à l'essieu arrière avec la vitesse de lacet.
- **Caméra vers le sol** : méthode éprouvée en recherche. Le défilement du sol donne directement vitesse avant et latérale ; l'angle ne dépend pas de la hauteur de la caméra, contrairement aux vitesses ([Padoue 2024](https://research.unipd.it/retrieve/066d407a-d5c8-4a24-94ca-4e52956113c2/Serena2024real.pdf), proche d'un capteur optique du commerce d'après ses auteurs, sans chiffre d'erreur). Leur caméra filmait à 200 images par seconde ; à 60, le sol avance de 0,7 m par image à 150 km/h, donc flou et répétitions : chercher un champ large ou un décor plus lointain. **[établi]** pour la méthode, **[déduit]** pour la limite.
- **Caméras de poursuite** (Chase) : elles suivent avec un retard et un lissage propres au jeu. L'angle apparent de la voiture à l'écran mélange dérive et retard de caméra. À étalonner ou à éviter.
- **Caméra sur la roue avant** : angle réel des roues par rapport à la caisse, fumée, déformation du flanc. Utile pour confirmer, difficile à chiffrer.
- **Roulis et plongée** : le nez plonge au freinage et remonte au lâcher. Sur une caméra fixée au châssis suspendu, le tangage date la **fin du frein** et la reprise mieux que la position. Piste à essayer.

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

Conseils de méthode :
- **Toujours battre un témoin naïf** : « ce pilote fait à cet endroit ce qu'il y fait d'habitude ». Une technique présente dans presque tous les passages donne un bon score sans rien observer.
- Compter les fausses détections autant que les oublis, et tester sur des virages et des courses jamais vus.
- Comparer par virage au même endroit, pas à un seuil unique sur le tour.
- Un modèle appris sur un seul pilote apprend ses habitudes. Sur un autre pilote, garder les règles physiques comme garde-fou et dire « probable ».
- Annoncer ce qui reste indécidable plutôt que de choisir au hasard.

## Autres signes d'une technique

- Le volant d'un autre pilote est grossier (pas de 0,47° au centre, plus gros quand le volant tourne, environ 28 changements par seconde, voir [format-trace.md](../format-trace.md)) : les petites corrections disparaissent, le contre-braquage franc reste.
- Volant habituel par virage : à construire avec **les autres tours de ce pilote**, pas avec les miens ; deux pilotes ont des lignes différentes.
- Un écart de vitesse mini de 1 km/h à 80 km/h demande environ 2,5 % d'adhérence ou de rayon en plus : souvent une trajectoire différente, pas un geste différent.
