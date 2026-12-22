# Règles, sécurité et classements iRacing

Lire cette page pour interpréter un point d'incident, un verdict de tour, un Safety Rating, un iRating, la force d'un plateau ou un contact bizarre. Certitude : voir [README](README.md#degrés-de-certitude).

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

**Ce que le compteur ne dit pas** : qui est fautif, combien de temps est perdu, si la voiture est abîmée. Un 1x peut être un tour plus rapide, un 0x peut coûter la course.

## Limites de piste et tour valable

- Couper le circuit : avertissement avec un temps pour ralentir et rendre le gain ; sinon arrêt au stand égal au temps gagné plus 15 s (8.1.1.5).
- **Ralentir après un avertissement n'est ni une erreur ni un problème de voiture** : un lever de pied long en ligne droite juste après une sortie de piste peut n'être que ça. **[déduit]** Piège pour la détection des dégâts et des levers.
- Un tour touché par un incident n'est pas un « tour propre » dans l'appli, même à 0x, **si le verdict d'iRacing tour par tour est disponible** (`clean_source` vaut `iracing`). Sinon l'appli juge avec le meilleur tour d'iRacing, puis avec la surface relevée dans le replay, qui ne voit pas un contact sans sortie ([format-course.md](../format-course.md)). **[projet]**

## Drapeaux et pénalités

| Signal | Sens | Article |
|---|---|---|
| Bleu | Information : une voiture plus rapide arrive. Elle doit passer sans danger, l'autre garde une ligne prévisible | 7.4 |
| Noir roulé | Avertissement, il faut parfois ralentir | 7.6.2 |
| Noir déployé | Pénalité : passage par les stands, dans les trois tours | 7.6.3, 7.6.7 |
| Noir à rond orange | Dégâts excessifs : réparer dans les trois tours, sinon disqualification | 7.6.4 |
| Croix blanche | Disqualification | 7.6.5 |

**Tant qu'une pénalité n'est pas purgée, les tours ne sont pas chronométrés** ; jamais purgée, elle devient du temps ajouté après la course (7.6.7). Un trou dans les chronos ou une place perdue après l'arrivée peut venir de là.

Départ anticipé : un mouvement avant le vert peut être sanctionné d'un passage par les stands, plus si c'est grave (6.8.1.3). Vitesse aux stands : limite avant les cônes jaunes d'entrée, jusqu'après les cônes verts de sortie (6.10.3).

## Comportement en piste

- **Blocage** (8.1.1.3) : changer activement de ligne en réponse à la position du poursuivant. Une ligne défensive choisie avant est permise. Pas de « un seul mouvement » dans le texte.
- **Dépassement** (7.4.2) : le plus rapide est responsable de passer sans danger.
- **Retour en piste** (8.1.1.13) : sans gêner, après avoir vérifié.
- **Accrochage volontaire** (6.12.3) : interdit, y compris en réponse à une faute.
- iRacing ne définit pas le droit à l'espace au point de corde. Une page qui dirait « tu avais la priorité » irait plus loin que le règlement.

## Safety Rating et licences

- **Mesure** : virages parcourus par point d'incident, en moyenne sur un certain nombre de tours (3.7, [assistance iRacing](https://support.iracing.com/support/solutions/articles/31000156960-iracing-how-to-safety-rating)). Beaucoup de virages propres effacent un incident ; une course très courte pèse peu.
- **Échelle** : 0,00 à 4,99 par licence ; Rookie, D, C, B, A, Pro. Franchir un entier ajoute ou retire environ 0,40.
- **Poids des sessions** (3.6.1.1) : course et manche 1,00 ; essais libres, qualification ouverte et warm-up 0,50 ; contre-la-montre et qualification seul 0,35.
- **Montée** (3.9) : 3,00 en fin de saison, 4,00 à tout moment, avec un minimum de participation ; un Rookie passe en D dès 3,00. **Descente** (3.10) : sous 2,00 en fin de saison, sous 1,00 tout de suite ; pas en Rookie ni en D.
- Il mesure la propreté, **pas le niveau** : on le fait monter en roulant seul et lentement.

## iRating, plateau, splits

- **iRating** : classement par comparaison, proche du principe Elo. On prend des points à ceux qu'on bat et on en donne à ceux qui nous battent, selon ce qui était attendu ([BoxThisLap](https://boxthislap.org/how-irating-works/)). Seule la voiture de la même classe compte (13.4.3). La formule exacte n'est pas publiée. **[admis]**
- **Lecture** : seule la place compte, pas l'écart ni la manière. Finir 8e d'un plateau fort peut rapporter plus que finir 3e d'un faible. Il bouge beaucoup d'une course à l'autre : regarder une tendance sur des dizaines de courses. **[admis]**
- **SOF (force du plateau)** : iRacing le présente comme la moyenne des iRatings ([assistance](https://support.iracing.com/support/solutions/articles/31000173795-championship-points)). La communauté utilise une moyenne exponentielle (constante 1600 / ln 2), qui donne un résultat plus bas que la moyenne simple (environ 75 points pour un plateau d'écart-type 600) ; elle n'est pas confirmée officiellement à notre connaissance. **[débattu]** `course_data.sof` l'applique : garder le mot « estimé », ou comparer un jour au SOF officiel du résultat.
- **Split** : quand il y a trop d'inscrits, iRacing les répartit par iRating. Une même place n'a pas la même valeur d'un split à l'autre.
- **Comparer deux courses** : place + SOF + nombre de partants. La place seule trompe.

## Contacts et réseau

- Chaque PC affiche les autres voitures **prédites** à partir de données déjà vieilles. Avec 50 ms de latence chacun, le décalage est d'environ 0,1 s, soit 4 m à 150 km/h ([iRacing, Code of uncertainty](https://www.iracing.com/code-of-uncertainty/), article ancien). **[établi]**
- Un choc peut donc avoir lieu chez l'un et pas chez l'autre (« netcode »), surtout roue contre roue ou si une voiture change brusquement de ligne : la prédiction se trompe quand le mouvement est imprévu.
- **Dans un replay**, on voit la version enregistrée sur ce PC. Un écart visible entre deux voitures au moment d'un 4x n'est pas une erreur de l'outil. **[déduit]**
- À 0,1 s près, l'écart entre deux voitures est de l'ordre du décalage réseau : ne pas conclure à un contact sur l'écart seul.

## Dans l'appli

- Le **verdict d'iRacing** fait foi pour le tour propre quand il est disponible : c'est le bon choix, car c'est la seule source qui connaît les limites de piste réelles. Sinon, `clean_source` dit quelle source de repli a servi.
- **« Contact avec… »** : la détection accepte une voiture à 0,15 s ou moins au moment où je perds le contrôle, sans autre preuve. Vu le décalage du réseau, c'est « probable », pas certain.
- « Incident » n'accuse personne. Éviter tout mot qui désigne un coupable, sauf si la chronologie le montre.
- **Points d'incident** : les montrer comme contexte. Pour progresser, le nombre d'incidents par virages parcourus est plus juste que le total, car une course longue en a mécaniquement plus. **[déduit]**
- Le Safety Rating et l'iRating ne sont pas des mesures de pilotage ; le projet ne s'appuie pas sur l'iRating pour ses chiffres. **[projet]**
