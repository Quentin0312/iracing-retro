# La théorie appliquée à l'appli

La [base de connaissances](connaissances/README.md) décrit le sim racing sans parler de l'appli. Cette page fait le lien : ce que la théorie implique pour les seuils, les mots et les calculs de ce dépôt. **Tout ce qui parle du code, d'un seuil ou d'un écran va ici, jamais dans la base** (`tests/test_connaissances.py` le vérifie).

- Les mots de l'écran viennent de la [spec de l'appli](https://claude.ai/artifact/4ZMRLjbkCNSVdEGx7rxv9f), les seuils du [tableau des événements détectés](https://claude.ai/artifact/Txea6JJMyAhQ2ECirP4KMo) et du code. Cette page explique, elle ne décide pas. Un écart se signale au coordinateur, il ne se corrige pas en silence.
- Peut-on bâtir un seuil sur une affirmation de la base ? **[établi]** : oui. **[admis]** : oui, à valider sur de vraies courses. **[débattu]** : non, montrer les faits sans juger. **[déduit]** : seulement après vérification sur la télémétrie.
- La théorie de la télémétrie écrite pour Quentin : [Lire mon pilotage dans la télémétrie](https://claude.ai/artifact/Ld2sLuw6yZ2JzzH4ovvzKi).

## Techniques de pilotage

Théorie : [technique-pilotage.md](connaissances/technique-pilotage.md). Code : `iretro/telemetrie/techniques.py` ([format-telemetrie.md](format-telemetrie.md#techniques--ce-que-je-fais-moment-par-moment)).

- Noms affichés, à employer tels quels : Freinage en ligne, Trail braking, Freinage en virage, Petit freinage, Reprise franche, Reprise hésitante, Lever de pied, Roue libre, Sous-virage, Survirage, Glisse des quatre roues, Rotation au lâcher de frein, Tête-à-queue, Blocage de roue. L'accélérateur de maintien n'a pas de nom dans l'appli.
- Le moteur nomme sans juger, et c'est conforme à la théorie : aucune technique n'est bonne ou mauvaise hors de son virage.
- « Plus que d'habitude » n'est pas « trop » : un défaut constant devient l'habitude.
- Un conseil se donne avec son coût en temps, mesuré sur des tours propres et à l'air libre.
- `apex_pct` du découpage est le point le plus lent du profil de vitesse, **pas** le point de corde géométrique.
- La glisse se juge à l'essieu arrière (vitesse latérale − distance × lacet), jamais sur l'angle brut au centre de la voiture : `techniques.py` le fait.
- Les seuils se fondent sur l'habitude du pilote au même endroit : conforme à la physique, puisqu'il n'existe pas de valeur universelle.

### Changer de voiture : que refaire dans l'outil

Les références (décélération maximale, dérive et volant habituels) se mesurent sur la voiture elle-même. Les **écarts** à ces références (degrés de glisse, de contre-braquage, rapport de direction) sont des constantes réglées et vérifiées sur la seule Ray FF1600. Pour toute autre voiture, les techniques affichées sont à considérer comme non validées.

1. Mesurer les maxima de la voiture (freinage, latéral, à plusieurs vitesses).
2. Vérifier si l'adhérence monte avec la vitesse : si oui, seuils par tranche de vitesse.
3. Étalonner la dérive habituelle, le rapport de direction, la distance à l'essieu arrière et les écarts en degrés.
4. Revoir les règles qui supposent « sans ABS » (blocage) et « embrayage inutile » (changements de rapport).
5. Revoir air libre et pression : l'air sale compte avec de l'appui.
6. Rejouer une course connue avant de faire confiance aux étiquettes.

## Lire un autre pilote dans le replay

Théorie : [reconnaitre-sans-telemetrie.md](connaissances/reconnaitre-sans-telemetrie.md). Données : [format-trace.md](format-trace.md).

- **Les fichiers gardés aujourd'hui ne suffisent pas** : la trace est lue en x16 (une valeur toutes les 0,27 s environ), sans volant ni rapport des autres, et le `lap_pct` de `telemetrie.json.gz` est arrondi à 5 décimales, soit 4 cm : trop grossier pour en tirer une accélération fine. Il faut une relecture en vitesse normale pour les pédales. **Deux choses y sont quand même** : la vitesse partout sur le tour, et le début de chaque vrai freinage de chaque voiture, à 1 ou 2 m près (`iretro/perf/driving.py`, mesuré dans [format-reference.md](format-reference.md#ce-que-valent-ces-mesures)).
- Le régime d'un autre pilote (`CarIdxRPM`) est figé : il ne vient que du son.
- Le volant d'un autre pilote est grossier (pas de 0,47° au centre, plus gros quand le volant tourne, environ 28 changements par seconde) : les petites corrections disparaissent, le contre-braquage franc reste.
- Les calculs d'ordre de grandeur de la base se vérifient sur ma voiture, dont le `.ibt` donne la vérité (`rpm`, `throttle`, accélération, latitude et longitude).
- Exclure 0,2 à 0,3 s autour de chaque changement de rapport (`CarIdxGear`).

## Événements de course

Théorie : [course-et-strategie.md](connaissances/course-et-strategie.md).

| Notion affichée | Ce que dit la théorie | À garder en tête |
|---|---|---|
| Côte à côte (4 m, 0,5 s, au-dessus de 40 km/h ; montré dans Mes moments) | Un chevauchement se mesure en longueur, pas en secondes | Même longueur pour toutes les voitures ; le décalage réseau est du même ordre |
| Dépassement (tenu 2 s, écart d'au plus 3 s autour du croisement) | Pas de définition universelle | Un repassage au bout de 3 s donne deux dépassements ; un croisement repris en 1,5 s n'en donne aucun |
| Incident avec dégâts (rythme sous 93 % pendant 20 s) | Pneus sales, prudence ou avertissement à purger donnent le même signe | Un indice, pas une preuve |
| J'attaque, Je défends (probable) | Du temps perdu près d'une voiture n'est pas une intention | Le mot « probable » doit rester. Le placement latéral le prouverait |
| Pression (moins de 1 s pendant la moitié du tour) | Aucune mesure solide d'un seuil | Un choix raisonnable, pas une vérité |
| Bataille (au plus 1 s pendant au moins 10 s) | Une bataille suppose une place disputée | Rouler longtemps à 0,9 s sans rien tenter remplit le critère |
| Air libre (1 s) | L'aspiration peut agir plus loin | Un tour « à l'air libre » peut encore être un peu aidé en ligne droite |
| Mon tour moyen face au vainqueur | Le vainqueur roule souvent seul devant, ou au contraire dans un peloton | L'écart mélange niveau, trafic et aspiration |
| Meilleur tour | Peut avoir été fait dans l'aspiration | Le dire si une voiture précédait de près |

L'événement *Incident* de l'appli n'est pas le *point d'incident* d'iRacing : il exclut la sortie de piste seule et ajoute les dégâts.

## Chiffres affichés

Théorie : [analyse-de-donnees.md](connaissances/analyse-de-donnees.md).

- **Tour propre et tour à l'air libre** sont séparés dans l'appli, et c'est juste.
- **Sans verdict d'iRacing**, l'appli juge avec le meilleur tour d'iRacing, puis avec la surface relevée dans le replay, qui ne voit pas un contact sans sortie ; `clean_source` dit laquelle a servi ([format-course.md](format-course.md)).
- **Passage propre n'est pas tour propre** : dans l'analyse par virage (`perf/analyse.py`), un passage est propre s'il est hors premier tour, sans sortie relevée, ni stand, ni perte de contrôle restée sur la piste (vitesse mini sous la moitié de l'habituelle).
- **Tour théorique** : un seul calcul, la somme des meilleurs **secteurs**, faite à l'extraction (`course.json`) et reprise par `analyse.json` et `semaine.json` ; la page Une course additionne encore elle-même les mêmes secteurs. La somme des meilleurs **virages**, bien plus optimiste, a été retirée le 22/12.
- **Régularité** : écart-type des tours propres (`regularite_*_s`) dans les fichiers, points et zone à l'écran. Montrer les points est le bon choix : on voit la tendance et le tour raté.
- **Mon tour moyen face au vainqueur** : moyennes sur des tours propres, mais pas à l'air libre. Écart réel sur la course, pas mesure pure du niveau.
- **Mes virages face aux pilotes de mon niveau** : l'écart *à rythme égal* (`ecart_a_rythme_egal_s`, toute la classe ramenée à mon rythme par un rapport médian), le même calcul dans Une course et La semaine.
- **Couleur d'un virage** : dès 0,15 s sur une course, 0,1 s sur la semaine (médiane de plusieurs courses). Mesuré sur 10 courses d'Oulton Park : le hasard seul colore environ 22 % des virages d'une course, presque aucun sur la semaine. Pas de « pire virage » sur une seule course.
- **Points forts et faibles** (fichiers d'analyse) : 0,1 s et 2 % du virage. Solide seulement si cela se répète sur plusieurs courses.
- **Progression** (`perf/progression.py`) : conclut « progrès » ou « recul » dès 0,05 s, bien sous le bruit d'une course à l'autre. À revoir avant de l'afficher.

## Règles iRacing

Théorie : [regles-des-simulateurs.md](connaissances/regles-des-simulateurs.md).

- Le **verdict d'iRacing** fait foi pour le tour propre quand il est disponible : c'est la seule source qui connaît les limites de piste réelles.
- **« Contact avec… »** : la détection accepte une voiture à 0,15 s ou moins au moment où je perds le contrôle, sans autre preuve. Vu le décalage du réseau, c'est « probable », pas certain.
- « Incident » n'accuse personne. Éviter tout mot qui désigne un coupable, sauf si la chronologie le montre.
- Un lever long en ligne droite juste après une sortie de piste peut être un avertissement à purger : piège pour la détection des dégâts et des levers.
- `course_data.sof` applique la moyenne exponentielle de la communauté, non confirmée par iRacing : garder le mot « estimé ».
- Le Safety Rating et l'iRating ne mesurent pas le pilotage ; le projet ne s'appuie pas sur l'iRating pour ses chiffres.

## Conditions, matériel, réglages

- **Météo** : affichée comme contexte, sans conclusion. Le vent est celui **annoncé** pour la session, pas une mesure ; il n'a d'intérêt que rapporté à l'orientation du circuit. Écrire « piste plus chaude de 12 °C » (un fait), pas « à cause de la chaleur » (une cause).
- **Pneus** : ne pas écrire « pneus usés » ou « pneus froids » à partir du chrono seul. Les températures ne sont pas extraites ; si on les ajoute depuis le `.ibt`, vérifier d'abord qu'iRacing les rafraîchit en piste et pas seulement aux stands.
- **Réglages** : aucun n'est lu ni conseillé. Un texte sur l'équilibre décrit la voiture à cet instant, jamais sa cause. Celui d'un autre pilote est inconnu.
- **Matériel** : deux contrôles seraient utiles en coulisses, l'étalonnage des pédales sur la course entière et les chutes de fluidité autour d'une erreur. Couple volant et fréquence d'image sont à chercher dans le `.ibt` d'origine.
- **Rien ne tourne pendant la course** : tout programme en plus menace la fluidité.

## Conseils et progression

Théorie : [progression-et-mental.md](connaissances/progression-et-mental.md).

- Montrer un petit nombre de virages, avec le temps et la vidéo du passage, est conforme à la théorie du retour utile. Le bon passage du pilote lui-même est un support au moins aussi utile que celui d'un pilote plus rapide.
- Rien n'invite encore à **revoir** un point travaillé la semaine d'avant : « le virage que je voulais améliorer, où en est-il ? ».
- **Ne jamais afficher un état mental** (« tu as paniqué », « déconcentré ») : on ne mesure que des gestes et des temps.
