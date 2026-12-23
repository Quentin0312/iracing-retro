# Règles et classements des simulateurs

Comment chaque simulateur juge la propreté, le niveau, les limites de piste, et ce que valent ses chiffres. iRacing est le plus détaillé parce qu'il publie un code complet ; les autres suivent. Le règlement général du sport automobile : [reglement-et-drapeaux.md](reglement-et-drapeaux.md). Comparer les simulateurs : [simulateurs-equipes-esport.md](simulateurs-equipes-esport.md). Certitude : voir [README](README.md#degrés-de-certitude).

Sommaire : [Vue d'ensemble](#vue-densemble) · [iRacing](#iracing) · [Assetto Corsa Competizione](#assetto-corsa-competizione) · [Le Mans Ultimate](#le-mans-ultimate) · [Gran Turismo 7](#gran-turismo-7) · [Ligues privées](#ligues-privées) · [Sources](#sources)

## Vue d'ensemble

| Simulateur | Propreté | Niveau | Sanction en course |
|---|---|---|---|
| iRacing | Safety Rating, par discipline | iRating | Points d'incident, pénalités, exclusion à la limite |
| Assetto Corsa Competizione | Note de sécurité (SA) | Rythme, duel, compétition, réunis dans un total | Avertissements, pénalités de temps ou passage aux stands selon le serveur |
| Le Mans Ultimate | Rang de sécurité (SR) | Rang de pilote (DR) | Points d'avertissement, puis passage par les stands |
| Gran Turismo 7 | Note de comportement (SR) | Note de pilote (DR) | Pénalité de temps |

- **Points communs** : la propreté compte les contacts **sans dire à qui la faute**, ou presque ; elle ouvre ou ferme l'accès à certaines courses ; le niveau est relatif aux adversaires, donc il bouge à chaque course. **[admis]**
- **Conséquence** : pour monter, éviter les contacts, même subis : laisser de la place, ne pas se battre dans le premier tour, finir la course. **[admis]**
- **Aucune conversion** d'un classement à l'autre n'est fiable. Un même chiffre ne veut rien dire hors de son jeu.

# iRacing

**Texte de référence** : [code sportif iRacing](https://ir-core-sites.iracing.com/members/pdfs/iRacing_Sporting_Code.pdf), version du 8 décembre 2026 lue ici. Il change plusieurs fois par an : vérifier la date avant de s'y appuyer. Sauf mention contraire, tout ce qui cite un article est **[établi]**.

## Points d'incident

| Fait | Bitume | Terre |
|---|---|---|
| Contact léger avec une voiture | 0x | 0x |
| Roues hors de la piste | 1x | 1x |
| Perte de contrôle | 2x | 2x |
| Contact avec un autre objet | 2x | 2x |
| Contact fort avec une voiture | 4x | 2x |

(articles 3.5.1.1 et 3.5.1.2)

- Des incidents simultanés ne s'additionnent pas : seul le plus grave compte (3.5.2). Une perte de contrôle qui finit en choc fort fait 4x, pas 6x.
- **Aucune faute n'est attribuée** : tous les pilotes impliqués prennent les points, responsables ou non.
- Un 0x n'ajoute rien au compteur, mais il est enregistré et peut annuler un tour de qualification ([assistance iRacing](https://support.iracing.com/support/solutions/articles/31000173709-incident-points)).
- Dépasser la limite de la course exclut automatiquement ; une épreuve peut aussi donner un passage par les stands à chaque palier franchi, sans exclure (3.5.5). La limite dépend de la série et de la session : la lire dans les infos de session, jamais la supposer.
- **Suivre ses progrès** : le nombre d'incidents par virages parcourus est plus juste que le total, car une course longue en a mécaniquement plus. **[déduit]**

**Ce que le compteur ne dit pas** : qui est fautif, combien de temps est perdu, si la voiture est abîmée. Un 1x peut être un tour plus rapide, un 0x peut coûter la course.

## Limites de piste et tour valable

- Couper le circuit : avertissement avec un temps pour ralentir et rendre le gain ; sinon arrêt au stand égal au temps gagné plus 15 s (8.1.1.5).
- **Ralentir après un avertissement n'est ni une erreur ni un problème de voiture** : un lever de pied long en ligne droite juste après une sortie de piste peut n'être que ça. **[déduit]**
- Seul le simulateur sait quelles limites il a appliquées : une image ou une position ne permettent ni d'annuler ni de valider un tour. **[déduit]**

## Drapeaux et pénalités

| Signal | Sens | Article |
|---|---|---|
| Bleu | Information : une voiture plus rapide arrive. Elle doit passer sans danger, l'autre garde une ligne prévisible | 7.4 |
| Noir roulé | Avertissement, il faut parfois ralentir | 7.6.2 |
| Noir déployé | Pénalité à purger dans les trois tours : passage par les stands ou arrêt, tenu ou non. Sert aussi à d'autres cas, dont la disqualification | 7.6.3, 7.6.7 |
| Noir à rond orange | Dégâts excessifs : réparer dans les trois tours, sinon disqualification | 7.6.4 |
| Croix blanche | Disqualification | 7.6.5 |

**Tant qu'une pénalité n'est pas purgée, les tours ne sont pas chronométrés** ; jamais purgée, elle devient du temps ajouté après la course (7.6.7).

Départ anticipé : un mouvement avant le vert peut être sanctionné d'un passage par les stands, plus si c'est grave (6.8.1.3). Vitesse aux stands : limite avant les cônes jaunes d'entrée, jusqu'après les cônes verts de sortie (6.10.3).

## Comportement en piste

- **Blocage** (8.1.1.3) : changer activement de ligne en réponse à la position du poursuivant. Une ligne défensive choisie avant est permise. Pas de « un seul mouvement » dans le texte.
- **Dépassement** (7.4.2) : le plus rapide est responsable de passer sans danger.
- **Retour en piste** (8.1.1.13) : sans gêner, après avoir vérifié.
- **Accrochage volontaire** (6.12.3) : interdit, y compris en réponse à une faute.
- iRacing ne définit pas le droit à l'espace au point de corde : affirmer qu'un pilote « avait la priorité » va plus loin que son règlement.

## Safety Rating et licences

- **Mesure** : virages parcourus par point d'incident, en moyenne sur un certain nombre de tours (3.7, [assistance iRacing](https://support.iracing.com/support/solutions/articles/31000156960-iracing-how-to-safety-rating)). Beaucoup de virages propres effacent un incident ; une course très courte pèse peu.
- **Échelle** : 0,00 à 4,99 par licence ; Rookie, D, C, B, A, Pro. Franchir un entier ajoute ou retire environ 0,40.
- **Poids des sessions** (3.6.1.1) : course et manche 1,00 ; essais libres, qualification ouverte et warm-up 0,50 ; contre-la-montre et qualification seul 0,35.
- **Montée** (3.9) : 3,00 en fin de saison, 4,00 à tout moment, avec un minimum de participation ; un Rookie passe en D dès 3,00. **Descente** (3.10) : sous 2,00 en fin de saison, sous 1,00 tout de suite ; pas en Rookie ni en D.
- Il mesure la propreté, **pas le niveau** : on le fait monter en roulant seul et lentement.

## iRating, plateau, splits

- **iRating** : classement par comparaison, proche du principe Elo. On prend des points à ceux qu'on bat et on en donne à ceux qui nous battent, selon ce qui était attendu ([BoxThisLap](https://boxthislap.org/how-irating-works/)). Seule la voiture de la même classe compte (13.4.3). La formule exacte n'est pas publiée. **[admis]**
- **Lecture** : seule la place compte, pas l'écart ni la manière. Finir 8e d'un plateau fort peut rapporter plus que finir 3e d'un faible. Il bouge beaucoup d'une course à l'autre : regarder une tendance sur des dizaines de courses. **[admis]**
- **SOF (force du plateau)** : iRacing le présente comme la moyenne des iRatings ([assistance](https://support.iracing.com/support/solutions/articles/31000173795-championship-points)). La communauté utilise une moyenne exponentielle (constante 1600 / ln 2), qui donne un résultat plus bas que la moyenne simple (environ 75 points pour un plateau d'écart-type 600) ; elle n'est pas confirmée officiellement à notre connaissance. **[débattu]**
- **Split** : quand il y a trop d'inscrits, iRacing les répartit par iRating. Une même place n'a pas la même valeur d'un split à l'autre.
- **Comparer deux courses** : place + SOF + nombre de partants. La place seule trompe.

## Contacts et réseau

Le décalage des positions en ligne et les contacts fantômes valent pour tous les simulateurs : [materiel-et-simulateur.md](materiel-et-simulateur.md#8-réseau). Quand deux voitures sont à 0,1 s ou moins l'une de l'autre, l'image ne permet pas de dire si elles se sont touchées : dans iRacing, un 4x peut tomber alors que l'on n'a rien vu.


## Organisation des courses

- **Séries, saisons, semaines** : une saison dure environ trois mois ; la plupart des séries changent de circuit chaque semaine. Les courses partent à heures fixes et l'on s'inscrit avant.
- **Réglages fixes ou libres** (fixed, open setup) selon la série.
- **Sessions** : essais, qualification (ouverte ou seul en piste), course, parfois warm-up. Contre-la-montre et sessions de test à part.
- **Types de licence** : cinq licences séparées : ovale, voiture de sport, monoplace, ovale sur terre, circuit sur terre, chacun avec son Safety Rating et son iRating.
- **Points de championnat** : dépendent de la force du plateau et de la place ; le classement d'une série retient en général les meilleures semaines ([assistance](https://support.iracing.com/support/solutions/articles/31000173795-championship-points)).
- **Réclamation** (protest) : déposée après la course avec le replay, pour comportement contraire au code.

# Assetto Corsa Competizione

Notes de 0 à 99, débloquées l'une après l'autre ([Traxion](https://traxion.gg/how-the-driver-ratings-in-assetto-corsa-competizione-work/)). **[admis]** : guide de presse, système pouvant changer.

| Note | Mesure |
|---|---|
| Connaissance des circuits (TR) | Tours propres d'affilée sur chaque circuit : trois médailles à 1, 2 et 4 tours. Ne se perd jamais |
| Régularité (CN) | Plus longue série de tours réguliers d'une session |
| Maîtrise (CC) | Trop ou pas assez de limite : corrections, volant excessif, voiture sous-exploitée |
| Rythme (PC) | Épreuves de tour rapide, de relais et de superpole |
| Sécurité (SA) | Duels propres et proches (confiance) contre points de contact, même subis ; moyenne glissante |
| Duel (RC) | Suivre, dépasser, défendre face à mieux ou moins bien classé |
| Compétition (CP) | Résultats sur les serveurs officiels |

- La note de sécurité demande de rouler **près** des autres sans les toucher : rouler seul ne la fait pas monter. L'inverse d'iRacing.
- Les serveurs publics peuvent exiger un minimum de sécurité, de médailles ou de licence.

# Le Mans Ultimate

([Notes](https://support.racecontrol.gg/hc/en-gb/articles/15782249061775-Safety-Rating-and-Driver-Rating-Explained), [limites de piste](https://guide.lemansultimate.com/hc/en-gb/articles/13210916162703-Understanding-track-limits), documents officiels lus en décembre 2026.) **[établi]**

- **Rangs** de bronze 1 à platine 3, pour la sécurité (SR) comme pour le niveau (DR).
- **SR** : dépend du nombre de contacts et de la distance à laquelle on se trouvait, pas seulement de qui les a causés. Ouvre les courses intermédiaires (argent), avancées (or) et l'endurance en équipe (bronze 2 et badge « bon pilote » ou « pilote de confiance »).
- **DR** : monte en battant mieux classé que soi, baisse en perdant contre moins bien classé.
- **Badges de contact** à part (débutant, bon pilote, pilote de confiance, avertissement, mise à l'épreuve).
- **Quitter en déconnectant** compte comme une panne et abîme la note : finir, ou abandonner depuis les stands.
- **Couper** : quitter la surface et y revenir **avec un avantage durable**. Par défaut, deux roues à l'intérieur des lignes ou les quatre sur le vibreur suffisent pour ne pas être examiné. En course, chaque faute donne des points d'avertissement ; au seuil, ou d'un coup au-delà de trois points, passage par les stands. En essais et en qualification, le tour est annulé, et le suivant si la faute vient après le dernier gros freinage.

# Gran Turismo 7

([DiamondLobby](https://diamondlobby.com/gran-turismo-7/how-to-increase-your-sport-mode-ratings/), guide de presse, 2022.) **[admis]** : les règles ont pu changer depuis.

- **Note de pilote (DR)** : de E à A+, puis S pour l'élite. Monte avec les bonnes places, davantage dans un grand plateau ; baisse en moitié basse du classement, à l'abandon ou à la déconnexion.
- **Note de comportement (SR)** : de E à S, départ à B. Monte secteur par secteur en roulant proprement ; baisse aux contacts, défenses dangereuses, coupures, appui sur les murs, drapeaux jaunes ignorés, abandons.
- **La seconde plafonne la première** : une conduite sale empêche de monter en niveau.

# Ligues privées

- **À lire avant de s'inscrire** : voitures et réglages, aides permises, dégâts, limites de piste, format, présence exigée, procédure de réclamation, barème.
- **Une bonne ligue** a un règlement écrit, des commissaires qui ne courent pas dans la course jugée, une décision à froid sur vidéo, une sanction publiée et la même pour tous. **[admis]**
- **Réclamer utilement** : tour et virage, vidéo des deux voitures, règle invoquée, ton neutre, après la course seulement.
- **Organiser la sienne** : commencer petit, un simulateur, une voiture, un créneau fixe, un barème simple ; prévoir remplaçants, essai du serveur et direction de course.

## Sources

iRacing : [Code sportif](https://ir-core-sites.iracing.com/members/pdfs/iRacing_Sporting_Code.pdf) ; assistance iRacing : [incidents](https://support.iracing.com/support/solutions/articles/31000173709-incident-points), [Safety Rating](https://support.iracing.com/support/solutions/articles/31000156960-iracing-how-to-safety-rating), [points de championnat](https://support.iracing.com/support/solutions/articles/31000173795-championship-points) ; [Code of uncertainty](https://www.iracing.com/code-of-uncertainty/) (réseau) ; [BoxThisLap, iRating](https://boxthislap.org/how-irating-works/). Autres : [Traxion, ACC](https://traxion.gg/how-the-driver-ratings-in-assetto-corsa-competizione-work/), [Le Mans Ultimate, notes](https://support.racecontrol.gg/hc/en-gb/articles/15782249061775-Safety-Rating-and-Driver-Rating-Explained) et [limites de piste](https://guide.lemansultimate.com/hc/en-gb/articles/13210916162703-Understanding-track-limits), [Gran Turismo 7](https://diamondlobby.com/gran-turismo-7/how-to-increase-your-sport-mode-ratings/).
