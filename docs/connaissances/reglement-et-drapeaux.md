# Règlement et drapeaux du sport automobile

Les règles communes à la course sur circuit : drapeaux, conduite en piste, limites, neutralisations, pénalités, formats. Les règles propres à iRacing (points d'incident, licences, classements) : [regles-des-simulateurs.md](regles-des-simulateurs.md). Certitude : voir [README](README.md#degrés-de-certitude).

**Textes** : [Code sportif de la FIA, annexe H](https://api.fia.com/system/files/documents/appendix_h_2026_published_23062026.pdf) (drapeaux, sécurité, version publiée en juin 2026) et [annexe L, conduite en piste](https://www.senas.lasf.lt/wp-content/uploads/2021/05/Appendix-L-FIA-ISC-2021-Driving-conduct-LT-EN.pdf) (version 2021, copie d'une fédération nationale : vérifier la version en vigueur). Chaque championnat ajoute ses règles : **le règlement particulier prime**. Ce qui vient de ces textes est **[établi]**.

## Drapeaux et signaux

| Signal | Sens (FIA) | Réaction |
|---|---|---|
| Vert | Piste libre après un danger, départ du tour de formation, début de séance | Reprendre |
| Jaune simple, agité | Danger au bord ou sur une partie de la piste | Ralentir, ne pas dépasser, être prêt à changer de ligne |
| Jaune double, agité | Piste bloquée en tout ou partie, commissaires au travail | Ralentir fortement, ne pas dépasser, être prêt à s'arrêter |
| Jaune à bandes rouges | Adhérence dégradée : huile, eau, débris | Prudence ; reste montré au moins quatre tours, sauf si la piste redevient normale avant |
| Bleu | Une voiture plus rapide va passer (essais) ou prendre un tour (course) | Tenir compte, laisser passer dès que possible en course |
| Blanc | Véhicule nettement plus lent sur ce secteur | Prudence |
| Rouge | Séance ou course arrêtée | Ralentir, ne pas dépasser, rejoindre l'endroit prescrit |
| Noir, avec numéro | Se présenter aux stands ou à l'endroit prévu | Obéir au tour suivant |
| Noir à rond orange, avec numéro | Problème mécanique dangereux | Rentrer réparer |
| Noir et blanc en diagonale, avec numéro | Avertissement pour conduite antisportive | Un seul, puis sanction |
| Damier | Fin de séance ou de course | Finir le tour |
| Panneau SC, FCY, VSC, Code 60 | Neutralisation | Voir plus bas |

- **Amérique du Nord** : certains sens changent. En NASCAR, le blanc annonce le dernier tour et le jaune neutralise tout le peloton ([lexique NASCAR](https://www.nbcnewyork.com/news/sports/unfamiliar-with-nascar-heres-a-guide-to-all-the-unique-racing-terms/4460691/)). **[établi]**
- **Lire un secteur** : le jaune vaut du premier poste qui le montre jusqu'au vert. Une amélioration de chrono dans un secteur jaune est en général annulée ou sanctionnée.
- **En simulation**, le même drapeau peut n'être qu'une information sans obligation : vérifier jeu par jeu.

## Neutralisations

| Procédure | Principe | Effet sur la course |
|---|---|---|
| Voiture de sécurité (SC) | Peloton regroupé derrière une voiture | Écarts effacés, arrêt moins coûteux |
| Voiture de sécurité virtuelle (VSC) | Chacun suit un temps minimal imposé | Écarts à peu près conservés |
| Full Course Yellow (FCY), Code 60 | Vitesse imposée à tous, souvent 80 ou 60 km/h | Écart en mètres figé, donc plus grand en secondes tant qu'elle dure, à peu près retrouvé à la relance ; arrêt moins coûteux |
| Slow Zone | Vitesse limitée dans un secteur | Écarts légèrement modifiés |
| Jaune d'ovale (caution) | Peloton regroupé derrière la voiture de tête | Écarts effacés, arrêts groupés |
| Drapeau rouge | Arrêt ; relance selon le règlement | Parfois changement de pneus autorisé |

Conséquences stratégiques : [course-et-strategie.md](course-et-strategie.md#9-neutralisations).

## Conduite en piste

Principes de l'annexe L, version 2021 :

- **Dépassement** par la droite ou par la gauche, selon les circonstances.
- **Défense** : plus d'un changement de direction pour défendre sa place est interdit. Qui revient vers sa trajectoire après s'être décalé laisse au moins **une largeur de voiture** entre lui et le bord, à l'approche du virage.
- **Voiture qui prend un tour** : la laisser passer à la première occasion ; ignorer les drapeaux bleus est signalé aux commissaires.
- **En multiclasse**, l'usage des championnats varie : le bleu prévient la voiture lente, la rapide garde souvent la charge de passer sans danger, et la lente reste sur sa ligne. Le règlement de la série précise. **[admis]**
- **Quitter la piste** volontairement sans raison valable est interdit ; y revenir se fait sans danger et sans en tirer avantage.

### Qui a droit à l'espace ?

L'exemple le plus détaillé est celui de la F1 ([consignes 2026](https://www.autoracing1.com/wp-content/uploads/pdfs/2026/2026_f1_driving_standards_guidelines.pdf)), un guide pour les commissaires, pas une règle automatique :

| Situation | L'attaquant a droit à l'espace si… |
|---|---|
| Par l'intérieur | Son essieu avant est au moins à hauteur du rétroviseur de l'autre avant et à la corde, voiture maîtrisée, sans plongeon, dans la piste |
| Par l'extérieur | Son essieu avant est devant celui de l'autre à la corde, voiture maîtrisée de l'entrée à la sortie |
| Chicane, enchaînement | Le premier élément a en général la priorité ; l'ensemble est regardé |

- Le défenseur ne change plus de direction une fois le freinage commencé, sauf pour suivre la trajectoire ; il ne pousse pas l'autre hors de la piste.
- Garder sa place en coupant oblige en général à la rendre.
- **Ces critères ne valent que pour la F1 et changent presque chaque année.** Un autre championnat, un club ou un jeu peut exiger moins ou plus. En l'absence de règle écrite : laisser la place d'une voiture à qui est à côté, et ne pas se mettre à côté sans pouvoir tourner. **[admis]**

### Limites de piste

- **Définition FIA** : les lignes blanches font partie de la piste, les vibreurs non. Une voiture est sortie quand **plus aucune partie** n'est en contact avec la piste.
- **Sanction** : tour annulé en qualification ; en course, avertissements puis pénalité de temps (« trois fois » en F1).
- Chaque simulateur a sa définition : le plus souvent les quatre roues, parfois le centre de la voiture ou un calcul du temps gagné.
- Rendre l'avantage : ralentir franchement en lieu sûr ou rendre la place.

## Pénalités courantes

| Pénalité | Contenu | Coût type |
|---|---|---|
| Avertissement | Noté, cumulable | 0 |
| Temps ajouté | 5 ou 10 s, à l'arrêt ou à l'arrivée | Le temps annoncé |
| Passage par les stands (drive-through) | Traverser à vitesse limitée | Temps de voie des stands, **moins** celui de la même portion en piste, plus ralentissement et relance |
| Arrêt et redémarrage (stop and go) | S'arrêter, parfois plusieurs secondes, sans travail sur la voiture | Le précédent + l'arrêt |
| Places sur la grille | À la course suivante ou après la qualification | Variable |
| Tour ou chrono annulé | Limites de piste | Un tour |
| Points de permis | Cumul menant à une suspension | – |
| Disqualification (DQ) | Voiture non conforme, faute grave | Tout |

- **Sur une feuille de résultats** : DNF, abandon (n'a pas fini) ; DNS, non-partant ; NC, non classé, souvent faute d'avoir couvert la distance minimale.

- **Causes fréquentes** : départ anticipé, vitesse aux stands, sortie dangereuse des stands, avoir causé une collision, limites de piste, non-respect d'une neutralisation, ligne de sortie des stands franchie.
- **Commissaires sportifs** (stewards) : jugent pendant ou après la course, avec vidéo et données. **Commissaires de piste** (marshals) : drapeaux, secours. **Directeur de course** : lance, neutralise, arrête.
- **Incident de course** : contact sans fautif principal. Notion reconnue, pas une excuse automatique.

## Déroulement d'un week-end

- **Essais libres, qualification, course**, plus parfois warm-up et course sprint. La qualification se fait en séance commune, par éliminations, en tour isolé ou par groupes ; la grille peut aussi être inversée en partie.
- **Départ arrêté** : tour de formation, voitures immobiles, feux rouges allumés puis **éteints** en F1 ; dans d'autres séries ou jeux, passage au vert. **Départ lancé** : peloton en files, sans dépasser avant le signal ou la ligne.
- **Durée** : en tours, en temps, ou en temps plus un tour. Au temps, le vainqueur est le premier à franchir la ligne après la fin du chrono, selon la règle de la série.
- **Classement** : tours couverts puis ordre d'arrivée ; un minimum de distance est souvent demandé (90 % de celle du vainqueur en F1).
- **Parc fermé** : réglages figés entre deux séances.
- **Équivalence des performances** (BoP) : poids, puissance ou essence ajustés pour rapprocher des voitures différentes. Un chrono de GT3 ne se compare donc pas d'une saison à l'autre sans connaître la BoP. **[établi]**
- **Lest, handicap de succès** : poids ajouté selon les résultats, dans certaines séries.

## Bonnes manières

- Se présenter aux voitures lentes sans les bousculer ; annoncer sa rentrée aux stands ; ne pas gêner un tour lancé en qualification ; revenir en piste quand la voie est libre ; rendre une place prise par un contact même sans obligation. **[admis]**
- En simulation : ne pas revenir en travers, tenir le frein quand on est en tête-à-queue pour rester prévisible, régler les litiges par la procédure de réclamation et non en piste.

## Sources

FIA : [annexe H 2026](https://api.fia.com/system/files/documents/appendix_h_2026_published_23062026.pdf), [annexe L 2021](https://www.senas.lasf.lt/wp-content/uploads/2021/05/Appendix-L-FIA-ISC-2021-Driving-conduct-LT-EN.pdf), [consignes de pilotage F1 2026](https://www.autoracing1.com/wp-content/uploads/pdfs/2026/2026_f1_driving_standards_guidelines.pdf), [explication de F1.com](https://www.formula1.com/en/latest/article/explained-everything-you-need-to-know-about-f1s-driving-standards-guidelines.6VnN5LyImVruJmzaq7kZbh). Amérique du Nord : [termes NASCAR](https://www.nbcnewyork.com/news/sports/unfamiliar-with-nascar-heres-a-guide-to-all-the-unique-racing-terms/4460691/).
