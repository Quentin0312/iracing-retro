# Base de connaissances du sim racing

Référence pour les agents du projet : ce que dit la théorie, avec ses sources, pour ne pas refaire la recherche à chaque fois. **Lire la page qui correspond à la question, pas toute la base.**

## Quelle page lire

| Je travaille sur… | Page |
|---|---|
| Une technique de pilotage : la nommer, la détecter, l'expliquer, juger si elle convient au virage | [technique-pilotage.md](technique-pilotage.md) |
| Le pilotage d'un autre pilote, sans ses pédales : position, volant, son, image | [reconnaitre-sans-telemetrie.md](reconnaitre-sans-telemetrie.md) |
| Un événement entre voitures : dépassement, défense, bataille, pression, aspiration, air libre, départ, arrêt, dégâts | [course-et-strategie.md](course-et-strategie.md) |
| Un chiffre affiché : moyenne, régularité, tour théorique, écart par virage, progression, choix d'une référence | [analyse-de-donnees.md](analyse-de-donnees.md) |
| Un point d'incident, un verdict de tour, le Safety Rating, l'iRating, la force d'un plateau, un contact bizarre | [regles-iracing.md](regles-iracing.md) |
| La raison physique d'une réaction : charge, dérive, température, usure, air | [dynamique-et-pneus.md](dynamique-et-pneus.md) |
| La météo, ou la comparaison de deux courses | [meteo-et-piste.md](meteo-et-piste.md) |
| Une autre voiture que la FF1600 | [voitures.md](voitures.md) |
| Une question « pilote ou réglage ? » | [reglages.md](reglages.md) |
| Un conseil, un objectif, une page de progression | [progression-et-mental.md](progression-et-mental.md) |
| Un doute sur le matériel, l'image ou le réseau | [materiel-et-simulateur.md](materiel-et-simulateur.md) |

## Les axes, et à quoi ils servent dans l'appli

| Axe | Contenu | Sert à |
|---|---|---|
| 1. Technique de pilotage | Trajectoires, cordes, freinage, trail braking, rotation, accélérateur, équilibre, types de virage | Techniques détectées, comparaison à un pilote plus rapide |
| 2. Lecture sans télémétrie | Ce que position, volant, son et image prouvent | Lire le pilotage des meilleurs |
| 3. Course et stratégie | Dépassement, défense, aspiration, air libre, pression, départ, arrêts, trafic | Événements, moments forts, contexte des tours |
| 4. Analyse de données | Tour propre, tour théorique, régularité, écarts, choix de la référence, pièges statistiques | Tous les chiffres affichés |
| 5. Règles et sécurité iRacing | Incidents, Safety Rating, iRating, splits, SOF, drapeaux, contact en réseau | Verdict d'iRacing, incidents, niveau du plateau |
| 6. Dynamique et pneus | Charge, dérive, température, usure, aspiration, aérodynamique | Seuils d'équilibre, perte de rythme |
| 7. Météo et piste | Température, vent, gomme, pluie, trajectoire sale | Météo des courses, comparaison d'une course à l'autre |
| 8. Voitures | Ce qui change d'une catégorie à l'autre | Seuils par catégorie |
| 9. Réglages | Effet de chaque réglage, symptôme et remède | Ne pas prendre un réglage pour une faute |
| 10. Progression et mental | Entraînement, plateau, fatigue, regard, constance | Page Progression, conseils |
| 11. Matériel et simulateur | Volant, pédales, VR, images par seconde, réseau | Ne pas prendre le matériel pour une faute |

## Degrés de certitude

Les mêmes étiquettes sur toutes les pages. Une affirmation sans étiquette est une définition ou une description courante.

| Étiquette | Sens | Peut-on bâtir un seuil dessus ? |
|---|---|---|
| **[établi]** | Physique, règlement officiel ou plusieurs sources solides | Oui |
| **[admis]** | Les formateurs sont d'accord, pas de mesure publiée | Oui, à valider sur de vraies courses |
| **[débattu]** | Des sources sérieuses se contredisent | Non : montrer les faits, ne pas juger |
| **[déduit]** | Notre calcul ou notre raisonnement | Seulement après vérification sur la télémétrie |
| **[projet]** | Choix de ce dépôt | Se change dans le projet (tableau des événements, spec), pas dans ces pages ni dans un livre |

## Règles de la base

- **Priorité** : les mots de l'écran viennent de la [spec de l'appli](https://claude.ai/artifact/4ZMRLjbkCNSVdEGx7rxv9f), les seuils du [tableau des événements détectés](https://claude.ai/artifact/Txea6JJMyAhQ2ECirP4KMo) et du code. Ces pages expliquent, elles ne décident pas. Un écart se signale, il ne se corrige pas en silence.
- **Ajouter ou corriger** : une source par affirmation importante, une étiquette, les désaccords écrits. Reformuler, jamais copier. Un chiffre lu dans un extrait de recherche n'est pas une source : ouvrir la page.
- **Public** : aucun nom de pilote amateur, aucune donnée de course de l'utilisateur.
- La théorie de la télémétrie écrite pour Quentin reste dans [Lire mon pilotage dans la télémétrie](https://claude.ai/artifact/Ld2sLuw6yZ2JzzH4ovvzKi).
