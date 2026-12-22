# Voitures : ce qui change d'une catégorie à l'autre

Lire cette page avant d'appliquer une règle ou un seuil à une autre voiture que la FF1600. Certitude : voir [README](README.md#degrés-de-certitude). Sauf source, les tendances sont **[admis]** et les ordres de grandeur sont à mesurer sur la voiture elle-même.

## Les questions à poser à une voiture

| Question | Pourquoi elle change tout |
|---|---|
| A-t-elle de l'appui ? | Forme du freinage, vitesse en courbe, air sale |
| ABS, antipatinage ? | Blocages, patinages et corrections masqués ou effacés |
| Quelle puissance pour son poids ? | Corde plus ou moins tardive, prix d'une sortie ratée |
| Quelles roues motrices, quel différentiel ? | D'où vient le survirage, comportement au lever |
| Quel pneu ? | Dérive au sommet, bruit, mise en température |
| Quelle boîte ? | Embrayage, talon-pointe, coup de gaz automatique, durée des coupures |
| Où est le moteur ? | Rotation facile ou tête-à-queue au lever |

## Par catégorie

| Catégorie | Traits | Ce qu'un bon pilotage montre | Piège pour la détection |
|---|---|---|---|
| **Monoplace école sans appui** (Ray FF1600) | Environ 110 ch, 400 kg à vide, différentiel ouvert, 4 rapports ([Coach Dave](https://coachdaveacademy.com/tutorials/iracing-guide-ray-ff1600)) | Élan gardé, trail braking long, petites glisses, reprise franche, aspiration | Petites glisses normales prises pour des fautes |
| **Tourisme et coupes légères** (MX-5, GR86) | Peu puissantes, plus lourdes, roulis visible | Élan, patience au volant, aspiration | Transferts plus lents : gestes étalés |
| **Traction** (roues avant motrices) | L'avant fait tout | Frein tenu pour faire pivoter, reprise volant presque droit | Survirage au lever, jamais à l'accélération ; sous-virage de puissance normal |
| **GT4, GT3** | Appui modéré, ABS et antipatinage réglables | Freinage fort puis dégressif, sortie propre | Blocage et patinage presque absents des données : cela ne prouve pas une bonne technique |
| **Monoplace à appui** (F4, F3, formules supérieures) | Appui qui domine à haute vitesse | Pic de frein très haut puis relâchement, courbes rapides à fond | Freinage dégressif **en ligne**, dû à l'appui, pris pour du trail braking |
| **Prototypes** | Appui fort, parfois hybride, trafic multiclasse | Gestion du trafic, régularité | Récupération d'énergie : ralentir sans frein ; lever voulu |
| **Ovale** | Virages à gauche, dévers, pelotons | Ligne haute ou basse, aspiration à plusieurs, gestion des pneus | Presque toutes les règles de cette base à revoir |
| **Terre, rallycross** | Glisse voulue | Contre-braquage permanent, rotation par le frein ou l'appel | Survirage et tête-à-queue à redéfinir ; barème d'incidents différent |

## ABS et antipatinage

- L'ABS relâche et reprend la pression tout seul. En GT3, l'usage conseillé n'est pas le même partout : [Fanatec](https://fanatec.com/explorer/games/gaming-tips/sim-racing-braking-technique/) conseille de s'appuyer dessus dans Assetto Corsa Competizione mais de rester juste en dessous dans iRacing. **[débattu]**, dépend du jeu et de sa version.
- Dans les données, la pédale du pilote et la pression aux roues ne sont plus la même chose. Vérifier laquelle est enregistrée.
- L'antipatinage coupe du couple : un accélérateur à 100 % ne veut plus dire pleine charge.

## Changer de voiture : que refaire dans l'outil

1. Mesurer les maxima de la voiture (freinage, latéral, à plusieurs vitesses).
2. Vérifier si l'adhérence monte avec la vitesse : si oui, seuils par tranche de vitesse.
3. Étalonner la dérive habituelle, le rapport de direction, la distance à l'essieu arrière et les écarts en degrés de `techniques.py`.
4. Revoir les règles qui supposent « sans ABS » (blocage) et « embrayage inutile » (changements de rapport).
5. Revoir air libre et pression : l'air sale compte avec de l'appui.
6. Rejouer une course connue avant de faire confiance aux étiquettes.

## Dans l'appli

Les seuils de `iretro/telemetrie/techniques.py` se calent en partie sur la voiture elle-même ; le reste sont des constantes réglées et vérifiées sur la seule FF1600. Pour toute autre voiture, les techniques affichées sont à considérer comme non validées.
