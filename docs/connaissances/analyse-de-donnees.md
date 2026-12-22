# Analyse de données : ce que les chiffres disent vraiment

Lire cette page avant de définir, d'afficher ou d'expliquer un chiffre : tour propre, moyenne, régularité, tour théorique, écart par virage, point faible, progression, choix d'une référence. Certitude : voir [README](README.md#degrés-de-certitude).

Les calculs notés **[déduit]** supposent des temps répartis normalement, avec un écart-type de 0,4 s au tour. Les vrais temps ont une queue vers le lent : ce sont des ordres de grandeur.

## 1. Quel tour compte

| Notion | Question à laquelle elle répond | Exclure |
|---|---|---|
| Tour propre | Ce tour est-il valable ? | Premier tour, stand, sortie de piste, incident |
| Tour à l'air libre | Ce tour montre-t-il mon rythme pur ? | Voiture proche devant ou derrière |
| Tour représentatif | Est-ce ma façon normale de rouler ? | Tours gâchés par un drapeau, une pénalité ou un évitement |

- Les deux premières sont séparées dans l'appli, et c'est juste : un tour propre peut être ralenti par le trafic, un tour à l'air libre peut être sale. **[projet]**
- **Le rythme** se juge au mieux sur l'intersection : propre **et** à l'air libre. S'il en reste trop peu, garder les tours propres et le dire.
- **Sans verdict d'iRacing**, l'appli juge avec le meilleur tour d'iRacing, puis avec la surface relevée dans le replay ; `clean_source` dit laquelle a servi ([format-course.md](../format-course.md)).
- **Passage propre n'est pas tour propre** : dans l'analyse par virage (`perf/analyse.py`), un passage est propre s'il est hors premier tour, sans sortie relevée, ni stand, ni perte de contrôle restée sur la piste (vitesse mini sous la moitié de l'habituelle). **[projet]**

## 2. Résumer des tours

| Chiffre | Avantage | Piège |
|---|---|---|
| Meilleur tour | Parlant | Dépend du nombre de tours, de l'aspiration, de la chance |
| Moyenne | Correspond au temps de course | Un seul tour raté la déplace |
| Médiane | Insensible à un tour raté | Ne dit rien des erreurs |
| Meilleure moitié des tours | Bon reflet du rythme possible | Moins connu, à expliquer |

- **Le meilleur tour s'améliore tout seul avec le nombre de tours** : à niveau égal, il est sous la moyenne de 1,2 écart-type avec 5 tours, 1,5 avec 10, 1,9 avec 20. **[déduit]** Comparer le meilleur tour d'une course de 8 tours à celui d'une course de 20 favorise la seconde.
- **Combien de tours pour y croire** : l'incertitude d'une moyenne est l'écart-type divisé par √n. Avec 0,4 s et 9 tours, elle est de 0,13 s ; l'écart entre deux moyennes de ce genre est connu à ± 0,19 s (un écart-type), soit ± 0,37 s à 95 % : il faut environ 0,4 s pour conclure sur deux courses. **[déduit]**

## 3. Régularité

- **Mesure de l'appli** : écart-type des tours propres (`regularite_*_s`). Plus c'est petit, plus c'est régulier.
- **Ordre de grandeur** : la variation d'un tour à l'autre d'un bon amateur se compte en dixièmes. Aucun barème sérieux trouvé : comparer à soi-même et aux pilotes de la même course, pas à un seuil absolu.
- **Pièges** :
  - *Régulier n'est pas bon* : on peut être très régulier et lent. Toujours montrer la régularité avec le rythme.
  - *Le trafic la dégrade* sans faute du pilote. L'air sale, l'attaque et la défense aussi.
  - *Exclure les tours sales la flatte* : un pilote qui sort une fois sur trois paraît régulier sur les deux autres. Montrer aussi la part de tours propres.
  - *L'écart-type est tiré par un seul tour raté*. L'écart entre le premier et le troisième quart des tours résiste mieux.
  - *Une tendance n'est pas de l'irrégularité* : des tours qui s'améliorent peu à peu ont un grand écart-type.
  - *Moyen moins meilleur* n'est pas la même mesure que l'écart-type : il grandit avec le nombre de passages. Ne pas appeler les deux « régularité » côte à côte.
- **Dans un virage** : la régularité du point de freinage et de la vitesse mini se lit mieux que celle du temps. Superposer environ cinq des meilleurs tours montre où l'on n'est pas constant ([Bentley](https://speedsecrets.com/q-how-close-should-my-lap-time-be-to-the-data-systems-theoretical-best/)). **[admis]**

## 4. Tour théorique

- **Définition** : somme des meilleurs morceaux du pilote. L'idée est qu'il a déjà réussi chacun d'eux.
- **Repère** : être à moins de 0,5 s de son théorique est un bon but, 1 s ou plus trahit trop d'inconstance ; cela dépend du nombre de tours et du trafic ([Bentley](https://speedsecrets.com/q-how-close-should-my-lap-time-be-to-the-data-systems-theoretical-best/)). **[admis]**
- **Il est toujours trop optimiste**, pour deux raisons :
  1. *Les morceaux dépendent les uns des autres.* Freiner très tard donne un excellent temps d'entrée et une mauvaise ligne droite ; le théorique prend la bonne moitié de chaque tour. Dans un enchaînement, il additionne le sacrifice et son contraire.
  2. *Il ramasse la chance.* Plus il y a de morceaux et de tours, plus il baisse sans aucun progrès. Bentley écrit l'inverse pour les tours : plus on roule, plus le meilleur tour s'en approche. Les deux jouent : le pilote apprend, le hasard s'accumule. **[débattu]**

Gain théorique produit **par le seul hasard**, sans rien à améliorer (écart-type 0,4 s, morceaux supposés indépendants) : **[déduit]**

| Morceaux | 5 tours | 10 tours | 20 tours |
|---|---|---|---|
| 3 secteurs | 0,3 s | 0,45 s | 0,55 s |
| 6 | 0,7 s | 0,9 s | 1,1 s |
| 12 virages | 1,1 s | 1,5 s | 1,8 s |

- **Conséquences** : ne comparer deux gains théoriques que s'ils ont le même découpage et à peu près le même nombre de tours. Le repère de Bentley ne précise pas le découpage ; il ne tient sans doute pas avec douze virages. **[déduit]** Ne jamais le présenter comme « le temps que tu peux faire ».
- **Plus honnête** : le meilleur **enchaînement continu** (suite de 2 ou 3 virages réellement faite d'un seul tenant), ou la médiane des trois meilleurs passages par virage au lieu du meilleur.

## 5. Écart par virage

- **Où couper** : du freinage à la fin de la ligne droite qui suit. Une coupe à la corde donne raison à celui qui entre trop vite. Le temps d'un virage inclut la qualité de la sortie du précédent. **[admis]**
- **Temps ou vitesse** : le temps est le juge ; la vitesse mini et la vitesse de sortie expliquent.
- **Somme** : pour un tour, ou pour des moyennes sur les mêmes tours, les écarts de tous les morceaux redonnent l'écart au tour. **Pas pour des médianes** : la somme des médianes n'est pas la médiane des sommes. Ne pas additionner les écarts affichés par virage.
- **Le pire virage existe toujours.** Avec 12 virages et du bruit, l'un sera en tête même entre deux pilotes identiques. Un point faible demande un écart net **et** répété d'une course à l'autre. **[déduit]**
- **Incertitude** : avec un écart-type de 0,15 s dans un virage et 8 passages, une médiane est connue à ± 0,07 s (un écart-type) ; avec 2 passages, à ± 0,1 s. Entre deux pilotes identiques, un seuil de 0,1 s donne alors au moins un faux virage sur douze dans près de trois courses sur quatre avec 8 passages, et encore une sur deux avec 10. **Une seule course ne prouve pas un point faible : exiger la répétition.** **[déduit]**
- **Deux façons de neutraliser le rythme**, à ne pas confondre : **[projet]**
  - *À rythme égal* (`ecart_a_rythme_egal_s`) : toute la classe, ramenée à mon rythme par un rapport médian. Les virages se répartissent alors en gains et pertes autour de zéro.
  - *Pilotes de mon niveau* (`race_view.level_drivers`) : ceux dont le tour moyen est à moins de 0,5 s du mien, sans correction. S'ils sont tous un peu plus rapides, tous mes virages peuvent être en perte.
  - Les deux montrent surtout **la forme** de mon pilotage (où je suis relativement fort), pas mon niveau. **[déduit]**

## 6. Choisir une référence

| Référence | Bonne pour | Défaut |
|---|---|---|
| Mes meilleurs passages | Constance, ce que je sais déjà faire | Ne montre pas ce que je ne sais pas faire |
| Pilotes de mon niveau | Forces et faiblesses relatives | Ne montre pas comment aller nettement plus vite |
| Pilote un peu plus rapide (environ 1 s) | Une étape atteignable, technique visible | Peut avoir profité de l'aspiration ; un autre style |
| Vainqueur ou record | L'objectif lointain | Écart trop grand pour savoir quoi changer |

- Même voiture, même course (donc mêmes conditions), plusieurs passages : une bonne référence remplit les trois. **[admis]**
- Un pilote plus rapide au tour n'est pas plus rapide partout : le comparer virage par virage et garder les virages où il gagne vraiment.
- Une différence de geste n'est pas une cause. Elle ne mérite un conseil que si elle va avec un temps gagné, chez lui de façon répétée.
- **Un pilote, ou plusieurs ?** Si trois pilotes plus rapides font tous la même chose différemment de moi, l'indice est bien plus fort qu'avec un seul. **[déduit]**

## 7. Progresser d'une course à l'autre

- Température, vent, gomme, aspiration, niveau du plateau et nombre de tours changent en même temps que le pilote ([meteo-et-piste.md](meteo-et-piste.md)).
- **Correction simple** : regarder l'**écart à la course** (à la médiane du plateau, au meilleur, aux mêmes pilotes) plutôt que le chrono brut. Les conditions s'y annulent en grande partie. Mais le plateau change aussi : un plateau plus fort fait paraître un progrès comme un recul.
- **Retour à la moyenne** : après une course exceptionnelle, la suivante est en général moins bonne, et l'inverse, sans cause à chercher. **[établi]**
- **Tendance** : au moins 5 ou 6 points avant de parler de tendance. Deux courses donnent une différence, pas une progression. **[déduit]**

## 8. Pièges fréquents

| Piège | Exemple | Parade |
|---|---|---|
| Moyenne sur tout un groupe | Moins de survirage en moyenne, parce que les virages lents ont été ratés | Comparer virage par virage |
| Survivants | Ne garder que les tours propres cache les virages où l'on sort | Donner le nombre de tours écartés, et où |
| Chiffre trop fin | « 0,013 s » sur trois passages | Arrondir au dixième ou au centième, selon l'incertitude |
| Corrélation prise pour une cause | « Il freine plus tard, donc il est plus rapide » | Chercher si le gain est là où est la différence |
| Habitude prise pour une norme | « Plus que d'habitude » ne voit pas un défaut constant | Comparer aussi à un autre pilote |
| Mesure devenue but | Optimiser la régularité en roulant lentement | Toujours deux chiffres ensemble |
| Vocabulaire double | Deux calculs sous un même mot | Un mot, un calcul, une fonction |

## 9. Ce qui prédit un bon chrono

Sur 174 joueurs et 1 327 tours d'un même circuit (Assetto Corsa Competizione), les données les plus liées au chrono étaient la vitesse moyenne, l'accélération latérale, l'angle de volant et l'écart à la ligne ([université de Limerick](https://pure.ul.ie/en/publications/ai-enabled-prediction-of-sim-racing-performance-using-telemetry-d/), résumé seulement). **[établi]** pour ce jeu et ce groupe. La vitesse moyenne ne fait que répéter le chrono. Hypothèse pour le reste : l'adhérence utilisée en virage et la ligne comptent beaucoup. C'est une corrélation, pas une cause. **[déduit]**

## 10. Dans l'appli

- **Tour théorique** : deux calculs portent ce nom, la somme des meilleurs **secteurs** (page Une course) et la somme des meilleurs **virages** (`analyse.json`, `semaine.json`). Le second est bien plus optimiste (tableau du § 4). `semaine/calculs.py` prend le premier quand le second manque : dans une même série, un saut peut ne venir que de là.
- **Régularité** : écart-type dans les fichiers, points et zone à l'écran. Montrer les points est le bon choix : on voit la tendance et le tour raté.
- **Mon tour moyen face au vainqueur** : moyennes sur des tours propres, mais pas à l'air libre. Écart réel sur la course, pas mesure pure du niveau.
- **Mes virages face aux pilotes de mon niveau** : la page Une course compare aux pilotes à moins de 0,5 s ; la page La semaine montre sous les mêmes mots l'écart *à rythme égal* face à toute la classe. Deux calculs, un seul nom.
- **Couleur d'un virage** : dès 0,05 s, et « Pire virage » s'affiche dès ce seuil. Avec 8 passages, le hasard seul colore environ 4 virages sur 10. À lire comme une piste, pas comme un constat. **[déduit]**
- **Points forts et faibles** (fichiers d'analyse) : 0,1 s et 2 % du virage. Solide seulement si cela se répète sur plusieurs courses.
- **Progression** (`perf/progression.py`) : conclut « progrès » ou « recul » dès 0,05 s, bien sous le bruit du § 2. À revoir avant de l'afficher.
