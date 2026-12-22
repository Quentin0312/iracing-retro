# Base de connaissances du sim racing

Référence pour les agents du projet : ce que dit la théorie, avec ses sources, pour ne pas refaire la recherche à chaque fois. **Lire la page qui correspond à la question, pas toute la base.**

## Quelle page lire

| Je travaille sur… | Page |
|---|---|
| Une technique de pilotage : la nommer, la détecter, l'expliquer, juger si elle convient au virage | [technique-pilotage.md](technique-pilotage.md) |
| Le pilotage d'un autre pilote, sans ses pédales : position, son, image | [reconnaitre-sans-telemetrie.md](reconnaitre-sans-telemetrie.md) |

## Les axes, et à quoi ils servent dans l'appli

| Axe | Contenu | Sert à | État |
|---|---|---|---|
| 1. Technique de pilotage | Trajectoires, cordes, freinage, trail braking, rotation, accélérateur, équilibre, types de virage | Techniques détectées, comparaison à un pilote plus rapide | Écrit |
| 2. Lecture sans télémétrie | Ce que position, son et image prouvent | Lire le pilotage des meilleurs | Écrit |
| 3. Course et stratégie | Dépassement, défense, aspiration, air libre, pression, départ, arrêts, trafic | Événements, moments forts, contexte des tours | À écrire |
| 4. Analyse de données | Tour propre, tour théorique, régularité, écarts, choix de la référence, pièges statistiques | Tous les chiffres affichés | À écrire |
| 5. Règles et sécurité iRacing | Incidents, Safety Rating, iRating, splits, SOF, drapeaux, contact en réseau | Verdict d'iRacing, incidents, niveau du plateau | À écrire |
| 6. Dynamique et pneus | Charge, dérive, température, usure, aspiration, aérodynamique | Seuils d'équilibre, perte de rythme | À écrire |
| 7. Météo et piste | Température, vent, gomme, pluie, trajectoire sale | Météo des courses, comparaison d'une course à l'autre | À écrire |
| 8. Voitures | Ce qui change d'une catégorie à l'autre | Seuils par catégorie | À écrire |
| 9. Réglages | Effet de chaque réglage, symptôme et remède | Ne pas prendre un réglage pour une faute | À écrire |
| 10. Progression et mental | Entraînement, plateau, fatigue, regard, constance | Page Progression, conseils | À écrire |
| 11. Matériel et simulateur | Volant, pédales, VR, images par seconde, réseau | Ne pas prendre le matériel pour une faute | À écrire |

## Degrés de certitude

Les mêmes étiquettes sur toutes les pages. Une affirmation sans étiquette est une définition ou une description courante.

| Étiquette | Sens | Peut-on bâtir un seuil dessus ? |
|---|---|---|
| **[établi]** | Physique, règlement officiel ou plusieurs sources solides | Oui |
| **[admis]** | Les formateurs sont d'accord, pas de mesure publiée | Oui, à valider sur de vraies courses |
| **[débattu]** | Des sources sérieuses se contredisent | Non : montrer les faits, ne pas juger |
| **[déduit]** | Notre calcul ou notre raisonnement | Seulement après vérification sur la télémétrie |
| **[projet]** | Choix de ce dépôt | Le changer se décide ici, pas dans un livre |

## Règles de la base

- **Priorité** : les mots de l'écran viennent de la [spec de l'appli](https://claude.ai/artifact/4ZMRLjbkCNSVdEGx7rxv9f), les seuils du [tableau des événements détectés](https://claude.ai/artifact/Txea6JJMyAhQ2ECirP4KMo) et du code. Ces pages expliquent, elles ne décident pas. Un écart se signale, il ne se corrige pas en silence.
- **Ajouter ou corriger** : une source par affirmation importante, une étiquette, les désaccords écrits. Reformuler, jamais copier. Un chiffre lu dans un extrait de recherche n'est pas une source : ouvrir la page.
- **Public** : aucun nom de pilote amateur, aucune donnée de course de l'utilisateur.
- La théorie de la télémétrie écrite pour Quentin reste dans [Lire mon pilotage dans la télémétrie](https://claude.ai/artifact/Ld2sLuw6yZ2JzzH4ovvzKi).
