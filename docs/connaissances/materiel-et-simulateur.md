# Matériel et simulateur

Lire cette page pour ne pas prendre un effet du matériel, du réseau ou d'iRacing pour une faute de pilotage. Certitude : voir [README](README.md#degrés-de-certitude).

## Ce qui sépare un simulateur d'une vraie voiture

- Pas de forces ressenties dans le corps : l'arrière qui part se sent par le volant, l'image et le son, donc plus tard. **[admis]**
- Pas de peur ni de coût : on prend plus de risques. Une technique vue chez les meilleurs du jeu peut exploiter le modèle du jeu et n'être ni sûre ni efficace en vrai. **[admis]**
- iRacing modifie ses pneus et ses voitures au fil des saisons. Un conseil ou un record d'il y a deux ans peut ne plus valoir : dater les sources. **[établi]**

## Pédales

- **Cellule de charge** (pression) contre **capteur de position** : dans un essai sur 20 pilotes, chrono moyen 89,67 s contre 89,97 s, différence non significative ; freinage dégressif plus long avec la cellule. Les auteurs disent que la courbe de réponse pourrait expliquer l'effet ([étude 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12251626/)). **[débattu]**
- **Conséquence** : la **forme** de la trace de frein dépend de la pédale. 60 % chez l'un n'est pas 60 % chez l'autre. Comparer l'effet (décélération) plutôt que le pourcentage entre deux pilotes.
- **Zones mortes et étalonnage** : une pédale qui n'atteint jamais 100 %, ou ne revient jamais à 0, est un étalonnage, pas une technique. Le vérifier sur toute la course avant de conclure à un pied qui traîne ou à une charge partielle. **[déduit]**
- **Bruit de capteur** : petites variations rapides à pédale tenue. À filtrer avant de compter des hésitations.
- **Aides** : coup de gaz automatique, embrayage automatique, aide au freinage. Elles créent des gestes que le pilote n'a pas faits.

## Volant et retour de force

- **Saturation** (clipping) : iRacing demande plus de force que la base ne peut en donner ; au-delà, tout se ressemble et l'on perd l'information près de la limite ([Driver61](https://driver61.com/sim-racing/iracing-force-feedback-setup/)). Peut expliquer des corrections tardives. **[admis]** Le couple volant du `.ibt` d'origine pourrait l'indiquer s'il plafonne ; il n'est pas extrait aujourd'hui. **[déduit]**
- **Angle de volant** : dépend du rapport de direction de la voiture. Comparer entre pilotes n'a de sens que dans la même voiture.

## Écran, VR, fluidité

- **Fréquence d'image** : en VR, 120 images par seconde est un palier utile, avec moins de mal des simulateurs et de meilleures performances qu'à 60 ou 90 ([étude 2023](https://pubmed.ncbi.nlm.nih.gov/37027727/)). **[admis]** : une seule étude, sur d'autres scènes qu'iRacing.
- **VR ou écran** : une étude de conduite trouve des panneaux vus bien plus tard en casque, à cause de sa résolution, mais un écart à la voie plutôt plus petit qu'avec un écran ([2024](https://www.frontiersin.org/articles/10.3389/frvir.2024.1484739/full)). Rien de net sur le chrono en course. **[débattu]** Ne pas conseiller l'un ou l'autre.
- **Pertes d'images** : une saccade peut causer une faute. La fréquence d'image n'est pas extraite aujourd'hui (à chercher dans le `.ibt` d'origine) : une chute juste avant une erreur est une explication à montrer, pas à supposer. **[déduit]**
- **Pourquoi rien ne tourne pendant la course** : tout programme en plus menace cette fluidité. C'est une règle du projet. **[projet]**

## Réseau

- Les autres voitures sont prédites : positions fausses de quelques mètres quand l'autre change brusquement de trajectoire. Détail et conséquences sur les contacts : [regles-iracing.md](regles-iracing.md#contacts-et-réseau).
- Une voiture qui saute, clignote ou disparaît est un problème de connexion, ni un dépassement ni un incident. Vérifier la continuité de sa position avant de créer un événement. **[déduit]**

## Ce que le replay ne redonne pas

- Les pédales des autres, leurs réglages, leurs aides et leur matériel sont inconnus. Ce que le replay donne exactement : [format-trace.md](../format-trace.md).
- La lecture accélérée fausse les accélérations et réduit le nombre d'images : se méfier de tout ce qui se joue en moins d'un quart de seconde.

## Dans l'appli

Aucun écran ne parle du matériel, et c'est normal. Deux contrôles seraient utiles en coulisses : l'étalonnage des pédales sur la course entière, et les chutes de fluidité autour d'une erreur.
