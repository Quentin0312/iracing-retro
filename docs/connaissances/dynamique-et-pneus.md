# Dynamique de la voiture et pneus

Lire cette page pour comprendre **pourquoi** la voiture réagit : charge, dérive, température, usure, aérodynamique. Pour nommer le geste ou la glisse : [technique-pilotage.md](technique-pilotage.md). Certitude : voir [README](README.md#degrés-de-certitude).

## Charge

- L'adhérence d'un pneu augmente avec la charge qui pèse dessus, mais **de moins en moins** : doubler la charge ne double pas l'adhérence (sensibilité à la charge). **[établi]** ([VRS](https://virtualracingschool.com/academy/iracing-career-guide/setups/arb-basics/))
- Conséquence : tout transfert **latéral** fait perdre un peu d'adhérence totale à l'essieu, car le pneu qui gagne de la charge gagne moins que ce que l'autre perd. En long, c'est différent : l'essieu qui reçoit la charge **gagne** de l'adhérence, et l'autre en perd ; c'est la base du trail braking.
- Freiner transfère vers l'avant, accélérer vers l'arrière, tourner vers l'extérieur. Le total dépend de l'accélération, de la hauteur du centre de gravité, de la masse et de l'empattement ou de la voie, **pas** des ressorts ni des barres ; ceux-ci changent seulement la répartition entre avant et arrière ([HP Academy](https://www.hpacademy.com/courses/suspension-tuning-and-optimization/lateral-load-transfer-basics-total-lateral-load-transfer-distribution-and-tuning)). **[établi]**
- **Ordre de grandeur FF1600** : à 1 g, environ 13 % du poids passe d'un essieu à l'autre et 20 à 25 % d'un côté à l'autre (centre de gravité à 0,32 m, empattement 2,5 m, voie 1,45 m : valeurs supposées). **[déduit]**
- **La vitesse du transfert compte** : un geste brusque fait osciller la voiture avant qu'elle se pose. D'où les gestes progressifs et l'importance du relâchement du frein. **[admis]**

## Dérive et glissement

- **Angle de dérive** (slip angle) : angle entre la direction de la roue et celle où elle va vraiment. Il en faut pour créer une force latérale : une voiture en virage à la limite glisse toujours un peu. **[établi]**
- La force monte presque en ligne droite avec la dérive, plafonne, puis baisse ou reste plate. Le sommet arrive à quelques degrés : un exemple calculé donne 3,3° et 8 % de glissement en long ([Beckman](https://miata.net/sport/Physics/Part25.html)). **[établi]** pour la forme ; toute valeur en degrés est incertaine et se mesure par voiture.
- **Glissement en long** : écart entre la vitesse de la roue et celle de la voiture. Négatif au freinage (−100 % = roue bloquée), positif au patinage.
- **Freiner et tourner à la fois** : les deux glissements se partagent la même adhérence. Près du sommet de l'un, il reste peu pour l'autre.
- **Angle de caisse et dérive d'essieu sont deux choses** : l'angle de caisse mesuré au centre de la voiture dépend aussi de la vitesse et du rayon. Une voiture peut avoir un angle de caisse nul en virage rapide sans être « neutre ». Les seuils se comparent à l'habitude au même endroit, pas à une valeur fixe. **[établi]**

## Équilibre

- **Sous-virage** : l'avant dérive plus que l'arrière. **Survirage** : l'inverse. **Neutre** : les deux pareils.
- C'est un état **du moment**, pas de la voiture : la même FF1600 peut sous-virer à l'entrée, survirer au lâcher de frein et sous-virer à l'accélération dans un même virage.
- **Différentiel ouvert** (FF1600) : la roue intérieure délestée patine, la motricité en sortie est limitée. En FF1600, l'accélération donne en général un peu de sous-virage ([Esterson](https://www.iracing.com/?p=265113)). Un **différentiel autobloquant** transmet plus en sortie et tend à faire sous-virer au lever comme à l'accélération légère ; en forte accélération, il peut faire survirer. **[admis]**

## Température

- Trop froide, la gomme est raide et accroche peu ; trop chaude, elle s'adoucit, cloque ou s'arrache. La bonne plage dépend du mélange et peut être étroite, parfois quelques degrés pour un pneu de course ([Izze Racing](https://cdn.shopify.com/s/files/1/0798/0249/files/Izze_Racing_White_Paper_Tire_Temperature.pdf)). **[établi]**
- **Surface et cœur** : la surface change en une fraction de tour (une glisse la chauffe d'un coup) ; le cœur change lentement et porte l'essentiel de l'adhérence. Une surface surchauffée par une grosse glisse se remet en quelques virages ; un cœur trop chaud, non.
- Pneus de compétition : plage souvent située vers 100 à 120 °C ([Formula Student](https://www.formulastudent.de/pr/news/details/article/pats-corner-formula-student-tyres-for-dummies)). Un pneu à sculptures de FF1600 travaille sans doute plus froid ; pas de valeur sourcée. **[déduit]**
- **Effet dans les données** : premiers tours plus lents, vitesse mini basse partout, puis progrès. **Confusion** : le pilote qui prend confiance fait le même dessin. Les températures de pneus ne sont pas extraites aujourd'hui ; si on les ajoute depuis le `.ibt`, vérifier d'abord qu'iRacing les rafraîchit en piste et pas seulement aux stands. **[déduit]**

## Pression

- Pas assez gonflé : bords plus chauds, réponse molle. Trop gonflé : centre plus chaud, moins de surface au sol. La pression monte avec la température : partir plus bas à froid ([guide iRacing Skip Barber](https://ir-core-sites.iracing.com/members/pdfs/Skippy_Tuning_Guide_2011_S3_080311.pdf), 2011 : le modèle de pneu a changé depuis, garder le principe, pas les valeurs). **[admis]**

## Usure

- Moins de gomme, donc un pneu qui garde moins la chaleur : un fabricant de capteurs estime la perte autour de 10 % d'adhérence entre un pneu neuf et un pneu au tiers, sur un cas (Izze Racing). Pas un barème.
- Une course de FF1600 de 12 à 20 minutes use peu. **Avant d'expliquer une perte de rythme par l'usure, éliminer** : trafic, faute, dégâts, soleil sur la piste, vent. **[déduit]**
- **Reconnaître l'usure** : perte progressive, régulière, dans tous les virages, plus forte dans ceux qui sollicitent le même pneu. Une perte en marche d'escalier n'est pas de l'usure.
- **Méplat** (flat spot) : blocage de roue qui use un endroit. Se sent par une vibration dont la fréquence suit la vitesse. **[établi]**

## Aérodynamique

- La traînée et l'appui croissent avec le carré de la vitesse. **[établi]** L'air prend environ 40 % de la puissance d'une FF1600 à 160 km/h, et plus de la moitié au-delà de 170 : sa vitesse de pointe dépend de l'aspiration et du vent plus que du pilotage. **[déduit]**
- **Sans ailerons** : adhérence presque indépendante de la vitesse. La limite en g est à peu près la même dans tous les virages plats ; une grosse différence entre virages rapides et lents vient du dévers, de la piste ou de la confiance. **[déduit]**
- **Avec appui** : l'adhérence croît avec la vitesse. Un virage peut être « impossible » à 180 et facile à 200 km/h ; la pression de frein doit suivre la vitesse. **[établi]**

## Relief

- Pente : 0,01 g par pour-cent, en long. Dévers : aide si la piste penche vers l'intérieur. Bosse ou sommet : la voiture s'allège, l'adhérence baisse un instant ; dans un creux, elle augmente. **[établi]**
- Un point de freinage plus tôt juste avant un sommet, ou une vitesse mini plus haute dans une compression, est normal. Comparer au même endroit suffit à l'annuler.

## Dans l'appli

- Les seuils d'équilibre se fondent sur l'habitude du pilote au même endroit : conforme à la physique, puisqu'il n'existe pas de valeur universelle.
- Ne pas écrire « pneus usés » ou « pneus froids » à partir du chrono seul.
- Sources complémentaires : [Beckman, Physics of Racing](https://miata.net/sport/Physics/10-GripAngle.html), [Wikipédia, slip angle](https://en.wikipedia.org/wiki/Slip_angle).
