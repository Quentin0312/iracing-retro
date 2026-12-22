# Réglages de la voiture

Ce que fait chaque réglage, comment passer d'un symptôme à un essai, et comment savoir si le problème vient du pilote. La physique derrière : [dynamique-et-pneus.md](dynamique-et-pneus.md). Réglages d'ovale : [disciplines.md](disciplines.md#réglages-propres-à-lovale) ; de pluie : [meteo-et-piste.md](meteo-et-piste.md#réglage-pluie). Certitude : voir [README](README.md#degrés-de-certitude).

Sommaire : [1. Pilote ou voiture](#1-pilote-ou-voiture-) · [2. Méthode](#2-méthode) · [3. Phase et vitesse](#3-où-agit-un-réglage) · [4. Du symptôme au remède](#4-du-symptôme-au-remède) · [5. Chaque réglage](#5-chaque-réglage) · [6. Ordre de travail](#6-ordre-de-travail-dun-réglage-complet) · [7. Selon le circuit et la course](#7-selon-le-circuit-et-la-course) · [8. Erreurs](#8-erreurs-fréquentes) · [Sources](#sources)

## 1. Pilote ou voiture ?

- **Réglages fixes** : tout le monde part avec la même voiture, sauf ce qui se règle en roulant. Un écart vient surtout du pilote, du trafic, de l'aspiration, de l'état de la voiture ou des conditions. **[établi]**
- **Réglages libres** : un défaut constant, dans tous les virages d'un même type et à tous les tours, peut venir du réglage. Présent seulement à certains passages, il vient du geste. **[déduit]**
- Beaucoup de sous-virages de réglage sont des sous-virages de pilotage : trop vite à l'entrée, frein lâché d'un coup, trop de volant, gaz trop tôt. Le [guide Skip Barber](https://ir-core-sites.iracing.com/members/pdfs/Skippy_Tuning_Guide_2011_S3_080311.pdf) traite d'abord les corrections de pilotage, et rappelle qu'il n'existe pas de réglage magique. **[admis]**
- **Contre-épreuve** : si plusieurs pilotes de bon niveau décrivent le même défaut dans la même voiture, c'est la voiture.
- **Un réglage rapide pour un autre n'est pas forcément rapide pour soi** : une voiture vive demande une main sûre. La confiance vaut souvent plus que le dernier dixième. **[admis]**

## 2. Méthode

1. **Régularité d'abord** : sans une dispersion de quelques dixièmes, un petit changement ne se mesure pas ([analyse-de-donnees.md](analyse-de-donnees.md#2-résumer-des-tours)).
2. **Décrire** : quel virage, quelle phase, quelle vitesse, quel bout glisse.
3. **Un seul changement à la fois**, assez grand pour se sentir, puis affiner.
4. **A, B, A** : réglage de départ, changement, retour ([entretiens d'experts](https://arxiv.org/pdf/2405.02620.pdf)). Sans le retour, on mesure aussi la piste, l'essence et le pilote. **[admis]**
5. **Mêmes conditions** : pneus du même âge, même essence, air libre.
6. **Juger** sur le temps, la facilité et l'usure en fin de relais, pas sur un seul tour.
7. **Noter** chaque essai, y compris les échecs.

## 3. Où agit un réglage

| Phase | Réglages qui comptent le plus |
|---|---|
| Freinage | Répartition, hauteurs, amortisseurs, différentiel au lever |
| Mise en virage | Pincement, amortisseurs, barres, différentiel au lever |
| Milieu, stabilisé | Ressorts, barres, carrossage, pression ; ailerons si rapide |
| Sortie | Différentiel à l'accélération, arrière (ressorts, barre, amortisseurs), rapports, antipatinage |

- **Lent contre rapide** : un défaut à basse vitesse seulement est mécanique ; à haute vitesse seulement, aérodynamique ; partout, commencer par la mécanique. **[admis]**
- Les amortisseurs n'agissent que pendant que la voiture bouge ; ils ne changent pas l'équilibre une fois stabilisée. **[établi]**

## 4. Du symptôme au remède

Dans l'ordre d'essai habituel. Le premier remède est toujours le pilotage. **[admis]**, sens habituels ; certaines voitures inversent.

**Ce tableau vaut pour une propulsion.** Sur une traction, l'essieu avant freine, tourne et tire : le sous-virage à l'accélération se traite d'abord par les gaz, l'adhérence avant, un arrière plus dur, et souvent un différentiel **plus** bloquant ; le survirage vient au lever ou au frein, et se rattrape en remettant des gaz. En quatre roues motrices, regarder aussi la répartition du couple et les différentiels avant et central.

| Symptôme | Pilotage d'abord | Puis la voiture |
|---|---|---|
| **Sous-virage au braquage** | Garder du frein, tourner plus doucement, entrer moins vite | Répartition vers l'arrière ; barre avant plus souple ; un peu d'ouverture avant ; amortissement avant plus souple, ou arrière plus ferme |
| **Sous-virage au milieu, lent** | Attendre la rotation avant les gaz | Barre ou ressorts avant plus souples ; barre arrière plus dure ; carrossage avant plus négatif ; différentiel moins bloquant |
| **Sous-virage au milieu, rapide** | Placer un lever bref | Aileron avant plus fort ou arrière moins ; avant plus bas |
| **Sous-virage à l'accélération** | Redresser plus tôt, ouvrir plus tard | Différentiel moins bloquant à l'accélération ; arrière plus dur |
| **Survirage au freinage** | Moins de frein au braquage, coup de gaz mieux fait | Répartition vers l'avant ; plus de blocage au lever ; pincement arrière plus fermé |
| **Survirage au lever** | Lever plus lentement | Plus de blocage au lever ou de précharge ; barre arrière plus souple |
| **Survirage au milieu, lent** | Moins de volant d'un coup | Barre ou ressorts arrière plus souples ; barre avant plus dure |
| **Survirage au milieu, rapide** | Reprendre un filet de gaz | Aileron arrière plus fort ; arrière plus bas |
| **Survirage à l'accélération** | Ouvrir plus progressivement, volant plus droit | Arrière plus souple ; pression arrière un peu plus basse, dans la plage ; pincement arrière plus fermé ; différentiel plus bloquant si une seule roue patine, moins si les deux patinent ; antipatinage plus fort |
| **Voiture qui flotte, lente à répondre** | – | Barres et amortisseurs plus fermes, pressions plus hautes |
| **Voiture qui saute sur les bosses** | Éviter les vibreurs | Amortisseurs plus souples à haute vitesse, ressorts plus souples, plus de hauteur |
| **Talonne en ligne droite** | – | Plus de hauteur, ressorts plus durs, butées |
| **Roue avant qui se bloque** | Pic moins fort, relâcher plus tôt | Répartition vers l'arrière |
| **Roues arrière qui se bloquent** | Coup de gaz au rétrogradage, rétrograder plus tard | Répartition vers l'avant ; moins de frein moteur |
| **Instable en ligne à haute vitesse** | – | Plus d'appui arrière, pincement arrière plus fermé, avant moins ouvert |
| **Pneus avant qui meurent** | Moins de volant, moins d'entrée | Tout ce qui réduit le sous-virage |
| **Pneus arrière qui meurent** | Gaz plus doux | Arrière plus souple, plus d'appui arrière, différentiel selon la roue qui patine |

**Règle de fond** : pour redonner de l'adhérence à un essieu, l'assouplir ou charger moins son pneu extérieur ; pour en retirer, le durcir ([VRS](https://virtualracingschool.com/academy/iracing-career-guide/setups/arb-basics/), [Autosport](https://www.autosport.com/f1/news/149806/how-do-you-set-up-a-racing-car)). Corriger de préférence l'essieu qui manque d'adhérence plutôt que d'en retirer à l'autre. **[admis]**

## 5. Chaque réglage

### Pressions

- Premier réglage à faire : il conditionne tous les autres. Viser la pression **à chaud** recommandée ; ajuster par petits pas, après avoir stabilisé les pneus ([VRS](https://virtualracingschool.com/academy/iracing-career-guide/setups/tyre-pressures-basics/)). **[admis]**
- Un essieu un peu moins gonflé, dans la plage utile, accroche mieux et répond plus mollement. Un circuit rapide avec de l'appui demande plus de pression qu'un circuit lent.
- Lecture par les températures : [dynamique-et-pneus.md](dynamique-et-pneus.md#6-pression-et-carrossage).

### Barres antiroulis

- Outil le plus simple pour l'équilibre en virage stabilisé, souvent réglable en roulant. Avant plus dure : sous-virage ; arrière plus dure : survirage. **[établi]**
- Réserve : assouplir l'avant laisse la voiture rouler davantage et peut dégrader l'angle des pneus, donc parfois ne rien gagner ([HP Academy](https://www.hpacademy.com/courses/suspension-tuning-and-optimization/lateral-load-transfer-basics-total-lateral-load-transfer-distribution-and-tuning)).
- Une barre très dure lie les deux roues : une bosse d'un côté agit sur l'autre, et la roue intérieure se déleste, donc patine.

### Ressorts

- Souples : adhérence mécanique, vibreurs, motricité. Durs : caisse stable, appui constant, réponses vives. **[admis]**
- Ils changent aussi le roulis, le tangage, la hauteur et l'appui ([VRS](https://virtualracingschool.com/academy/iracing-career-guide/setups/spring-rates-formula-renault-2-0/)). Sur une voiture à fort appui, on commence par la raideur qui tient la hauteur, puis on équilibre avec les barres.
- Selon l'architecture, un ressort n'agit pas partout : avec un ressort avant unique et central (monoshock), il règle le tangage et non le roulis (exemple de la Formula Renault, même source). Lire la fiche de la voiture.

### Hauteurs de caisse

- Plus bas : centre de gravité plus bas, moins de transfert, plus d'effet de sol. Trop bas : talonne, décroche. **[établi]**
- Chaque voiture à appui a une plage idéale, et les pressions, les ressorts et l'essence la déplacent ([VRS](https://virtualracingschool.com/academy/iracing-career-guide/setups/ride-heights/)). Régler la hauteur **en roulant**, pas à l'arrêt.
- Avant plus bas ou arrière plus haut (rake) : plus de mordant à l'avant, surtout avec appui. **[admis]** Changer une hauteur change aussi carrossage et pincement.

### Butées et troisième ressort

- **Butée** (packer, bump stop) : ressort très dur qui n'agit qu'en fin de course. Elle tient la hauteur à haute vitesse sans durcir la voiture en virage lent ; touchée en virage sur un seul essieu, elle y retire brusquement de l'adhérence. **[admis]**
- **Troisième ressort** (heave) : agit quand les deux roues s'enfoncent ensemble. Il porte l'appui et laisse les ressorts de coin plus souples. **[admis]**
- **Poids en croix** (corner weights) : sur circuit routier, viser l'égalité des diagonales ; un écart fait tourner la voiture mieux d'un côté que de l'autre. **[établi]**
- **Centre de roulis** (géométrie) : plus haut, une plus grande part du transfert passe directement par les bras, vite et sans roulis ; l'essieu répond plus vif et perd plus tôt. Rarement réglable en simulation. **[admis]**

### Amortisseurs

- Deux domaines : basse vitesse de tige (mouvements de caisse dus au pilote) et haute vitesse (bosses, vibreurs). La bascule se place vers 3 pouces par seconde, soit 75 mm/s environ ([iRacing](https://www.iracing.com/commodores-garage-22-shocks/)) ; le seuil exact dépend de l'amortisseur. **[admis]**
- **Compression** : freine l'écrasement ; ferme, elle charge vite le pneu. **Détente** : freine le retour ; ferme, elle garde la caisse basse, et agit sur les pneus des autres coins (même source).
- **Effet par phase** : plus d'amortissement avant, ou moins à l'arrière, donne plus de sous-virage au braquage **et** plus de survirage en sortie : c'est un compromis entre les deux phases. En ligne droite, sans roulis, les amortisseurs ne changent pas la répartition des charges en diagonale ([F1technical](https://f1technical.net/features/10696)). **[débattu]** : le détail dépend de la voiture ; essayer par paires.
- Trop ferme : la roue ne suit plus la route ; trop souple : la caisse rebondit. Les régler **après** ressorts et barres.

### Carrossage, pincement, chasse

| Réglage | Dans ce sens | Effet |
|---|---|---|
| Carrossage | Plus négatif | Mieux en virage jusqu'à un point ; moins bien au freinage et à l'accélération ; intérieur plus chaud |
| Pincement avant | Ouvert | Mise en virage plus vive, moins stable en ligne ; use et freine un peu |
| Pincement arrière | Fermé (vers l'intérieur) | Arrière plus stable, surtout à l'accélération |
| Pincement arrière | Ouvert | Presque toujours à éviter |
| Chasse | Plus | Volant plus lourd et plus d'autocentrage, carrossage qui aide quand on braque |

([VRS, carrossage et pincement](https://virtualracingschool.com/academy/iracing-career-guide/setups/camber-toe/)) **[admis]**

### Différentiel

- **Blocage au lever** (coast) : plus fort, plus stable, plus de sous-virage à l'entrée. **À l'accélération** (power) : plus fort, meilleure motricité, sous-virage au début puis survirage possible quand les deux roues patinent ensemble ([learnsetup](https://learnsetup.gitbook.io/learn-car-setup-for-iracing/setup-changes/differentials)). **Précharge** : blocage minimal présent partout, surtout sensible dans la transition. **[admis]**
- **Rampes** : l'angle fixe le blocage pour l'accélération et la décélération séparément ; le nombre de disques multiplie l'ensemble ([VRS](https://virtualracingschool.com/academy/tag/diff/)). Le sens des chiffres (45° ou 85° plus bloquant) change d'une fiche à l'autre : le vérifier.
- **Survirage à l'accélération** : avec une seule roue qui patine, bloquer plus ; avec les deux ensemble, bloquer moins.

### Freins

- Vers l'avant : plus stable, bloque l'avant, tourne moins. Vers l'arrière : pivote, risque de tête-à-queue. **[établi]** Souvent réglable en roulant, pour suivre l'essence qui baisse et l'usure ; sous la pluie, le transfert est plus faible : reculer un peu. **[admis]**
- Conduits de refroidissement : juste assez ; trop ouverts, ils coûtent de l'appui ou de la traînée et laissent les freins froids.
- Dureté de pédale, taille des maîtres-cylindres : dosage, pas efficacité maximale.

### Ailerons et appui

- Arrière plus fort : stable, plus de traînée. Avant plus fort : moins de sous-virage rapide, presque rien en virage lent. **[établi]**
- **Choisir le niveau** au chrono sur le tour entier, puis vérifier qu'on peut dépasser et se défendre. Pour la course, moins de traînée aide à dépasser et à se défendre en ligne droite, plus d'appui aide à suivre et ménage les pneus. **[débattu]**
- Changer l'arrière oblige à rééquilibrer l'avant. Un réglage qui change la hauteur change aussi l'appui.

### Rapports de boîte

- **Dernier rapport** : atteindre le régime maximal utile au bout de la plus longue ligne droite, avec une marge pour l'aspiration.
- **Premier utile** : le plus long qui sort bien du virage le plus lent. **Entre les deux** : écarts de régime décroissants vers le haut. **[admis]**
- Éviter un passage de rapport au milieu d'un virage rapide.

### Aides et électronique

Antipatinage, ABS, cartographies, énergie : [voitures.md](voitures.md#4-abs-et-antipatinage).

## 6. Ordre de travail d'un réglage complet

1. Réglage de base du constructeur ou d'un pilote rapide.
2. Pressions à chaud.
3. Niveau d'appui, puis hauteurs avec les ressorts qui les tiennent.
4. Rapports.
5. Équilibre au milieu : barres, puis ressorts (recontrôler les hauteurs).
6. Freinage : répartition ; sortie : différentiel.
7. Transitions : amortisseurs, pincement.
8. Vérification sur un relais entier, plein d'essence, puis en trafic.

**[admis]** L'ordre va de ce qui change tout vers ce qui affine.

## 7. Selon le circuit et la course

| Contexte | Tendance |
|---|---|
| Longues lignes droites | Moins d'appui, rapports longs |
| Lent et serré | Appui maximal, souplesse, motricité, rapports courts |
| Bosselé, vibreurs | Souple, plus haut |
| Lisse et rapide | Bas et ferme |
| Qualification | Vif, peu d'essence |
| Course | Un peu de sous-virage de sécurité, tenue des pneus en fin de relais |
| Relais long | Prévoir la dérive de l'équilibre : l'essence et l'usure le déplacent ; garder un réglage en roulant de réserve |
| Équipe | Compromis que tous savent conduire |

## 8. Erreurs fréquentes

- Changer trois choses à la fois ; juger sur un tour ; copier un réglage d'une autre version du jeu ou de la voiture ; corriger un pilotage ; masquer un défaut par un autre ; chercher le réglage avant de connaître le circuit.
- Croire qu'un tableau comme celui du § 4 est une loi : il donne le **premier essai**, pas la réponse.

## Sources

VRS : [barres](https://virtualracingschool.com/academy/iracing-career-guide/setups/arb-basics/), [hauteurs](https://virtualracingschool.com/academy/iracing-career-guide/setups/ride-heights/), [carrossage et pincement](https://virtualracingschool.com/academy/iracing-career-guide/setups/camber-toe/), [ressorts](https://virtualracingschool.com/academy/iracing-career-guide/setups/spring-rates-formula-renault-2-0/), [pressions](https://virtualracingschool.com/academy/iracing-career-guide/setups/tyre-pressures-basics/), [différentiel](https://virtualracingschool.com/academy/tag/diff/). [HP Academy](https://www.hpacademy.com/courses/suspension-tuning-and-optimization/lateral-load-transfer-basics-total-lateral-load-transfer-distribution-and-tuning), [learnsetup](https://learnsetup.gitbook.io/learn-car-setup-for-iracing/setup-changes/differentials), [F1technical, amortisseurs](https://f1technical.net/features/10696), [iRacing, amortisseurs](https://www.iracing.com/commodores-garage-22-shocks/), [guide Skip Barber 2011](https://ir-core-sites.iracing.com/members/pdfs/Skippy_Tuning_Guide_2011_S3_080311.pdf), [Autosport](https://www.autosport.com/f1/news/149806/how-do-you-set-up-a-racing-car), [Wikipédia](https://en.wikipedia.org/wiki/Car_setup).
