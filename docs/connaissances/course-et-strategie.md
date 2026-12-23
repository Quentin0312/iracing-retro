# Course et stratégie

Ce qui se passe **entre les voitures** et sur la durée : écarts, aspiration, dépassement, défense, départ, rythme, essence, pneus, arrêts, neutralisations. Le geste de pilotage est dans [technique-pilotage.md](technique-pilotage.md) ; le droit à l'espace dans [reglement-et-drapeaux.md](reglement-et-drapeaux.md) ; ovale, endurance et multiclasse dans [disciplines.md](disciplines.md).

Certitude : voir [README](README.md#degrés-de-certitude).

Sommaire : [1. Mesurer un écart](#1-mesurer-un-écart) · [2. Aspiration et air sale](#2-aspiration-et-air-sale) · [3. Dépasser](#3-dépasser) · [4. Se défendre](#4-se-défendre) · [5. Pression, bataille, train](#5-pression-bataille-train) · [6. Départ et premier tour](#6-départ-et-premier-tour) · [7. Rythme et gestion](#7-rythme-et-gestion) · [8. Arrêts](#8-arrêts) · [9. Neutralisations](#9-neutralisations) · [10. Erreur, contact, dégâts](#10-erreur-contact-dégâts) · [11. Tableau des confusions](#11-tableau-des-confusions) · [Sources](#sources)

## 1. Mesurer un écart

- **En secondes** : temps entre le passage de la voiture de devant et le mien au même endroit. C'est l'unité du pilote, stable quand le peloton ralentit et se resserre en mètres.
- **En mètres** : ce qui compte pour l'aspiration, le contact et le côte à côte.

| Vitesse | 1 s | 0,1 s | Une voiture de 4 m |
|---|---|---|---|
| 60 km/h | 17 m | 1,7 m | 0,24 s |
| 100 km/h | 28 m | 2,8 m | 0,14 s |
| 150 km/h | 42 m | 4,2 m | 0,10 s |
| 180 km/h | 50 m | 5,0 m | 0,08 s |

(arithmétique ; longueur de 4 m prise comme ordre de grandeur) **[déduit]**

Conséquence : deux voitures se chevauchent dès que leur écart est plus petit qu'une longueur, soit 0,1 s à 150 km/h mais 0,24 s à 60 km/h. Le côte à côte se mesure donc en mètres ; un seuil en secondes en manque une partie dans les virages lents.

L'accordéon : au freinage, l'écart en mètres fond alors que l'écart en secondes ne bouge pas. Se rapprocher en mètres dans un virage lent n'est donc pas « revenir » sur quelqu'un.

## 2. Aspiration et air sale

### Aspiration (draft, tow, slipstream)

- **Définition** : derrière une voiture, l'air est déjà en mouvement ; la traînée baisse, on roule plus vite à puissance égale. La voiture de devant y gagne aussi un peu ([Wikipédia](https://en.wikipedia.org/wiki/Drafting_(aerodynamics))). **[établi]**
- **Grandeur mesurée** : pour une F1 de 2019 simulée à environ 3,5 m, −22 % de traînée derrière, −8 % devant, mais aussi −53 % d'appui derrière ([SimScale](https://www.simscale.com/blog/drafting-slipstreaming-in-racing/)). **[mesuré]** par une seule simulation, pas transposable en chiffres à une autre voiture.
- **Selon la voiture**, gain calculé pour une traînée réduite de 20 % tout au long de 600 m, sortie de virage à 108 km/h (hypothèses dans [voitures.md](voitures.md#3-ordres-de-grandeur-comparés)) : **[déduit]**

| Voiture | Gain de temps | Gain en bout de ligne droite |
|---|---|---|
| Formula Ford | 0,25 s | 7 km/h |
| F3 | 0,21 s | 10 km/h |
| Coupé de tourisme léger | 0,15 s | 4 km/h |
| GT3 | 0,13 s | 6 km/h |

L'aspiration compte le plus quand l'air prend une grande part de la puissance : voiture légère et peu puissante, ou très grande vitesse. L'effet croît vite avec la longueur : en Formula Ford, 0,08 s sur 300 m et 0,47 s sur 900 m.

Ces gains supposent la réduction tenue sur toute la ligne droite, ce qui demande de suivre de près : c'est un maximum, pas une mesure. L'aspiration **peut** ainsi valoir quelques dixièmes par tour, autant que l'écart de niveau que l'on cherche à mesurer. Un meilleur tour fait dans l'aspiration n'est pas une preuve de rythme.

- **Jusqu'où** : l'effet diminue avec la distance, sans limite nette, et porte plus loin derrière une voiture à forte traînée.
- **Slingshot** : rester dans le sillage, puis se décaler au dernier moment avec la vitesse accumulée. L'élan se perd vite une fois sorti. **[admis]**
- **Mener n'est pas toujours un avantage** : dans les pelotons de Formula Ford, la place recherchée au début du dernier tour était la deuxième ou la troisième ([un spécialiste des années 1970](https://formulascout.com/jim-walsh-the-unassuming-master-of-slipstreaming-in-1970s-ff1600/127934)). **[admis]** Une place perdue en ligne droite dans un peloton n'est donc pas forcément une erreur.
- **Casser l'aspiration** : le même pilote gagnait en creusant l'écart dès le premier virage. Deux voitures qui se battent perdent du temps toutes les deux ; coopérer jusqu'aux derniers tours en fait gagner aux deux. **[admis]**

### Air sale

- Avec de l'appui, suivre de près fait perdre de l'adhérence, surtout à l'avant : sous-virage, pneus qui chauffent, freins moins refroidis. **[établi]**
- Sans ailerons, l'effet est faible et les voitures peuvent se suivre de près en virage ([exemple de la Formula Ford](https://www.iracing.com/?p=265113)). **[admis]**
- **Selon la voiture** : « suivre coûte du temps en virage » est vrai en monoplace à appui, un peu moins en GT, presque faux sans ailerons, où l'on perd du temps parce qu'on ne peut pas prendre sa ligne ou sa vitesse.
- **Avec l'effet de sol** (fond de voiture profilé), une part de l'appui vient de sous la voiture et souffre moins du sillage que des ailerons ; c'était le but des F1 de 2022. À 20 m derrière, une F1 gardait 65 % de l'appui de la voiture de devant en 2019, 95 % avec le règlement de 2022 à ses débuts, 80 % en 2025, et 90 % attendus avec celui de 2026 ([The Race](https://www.the-race.com/formula-1/exclusive-new-data-f1-aero-losses-ruining-close-racing), calculs de la FIA en ligne droite). **[admis]**
- **Conséquences** : pneus avant qui surchauffent à suivre trop longtemps ; il vaut mieux attaquer vite ou se laisser glisser à une ou deux secondes pour refroidir, puis revenir. **[admis]**
- **Aides au dépassement** : aileron arrière mobile réservé au poursuivant (DRS), surplus de puissance (push-to-pass), énergie électrique. En F1, le DRS a laissé place en 2026 à des ailerons mobiles pour tous et à un surplus d'énergie pour le poursuivant ; il subsiste ailleurs. Chacune a sa règle de déclenchement ; la meilleure utilisation est à la sortie du virage, quand la vitesse est encore basse, pour la puissance, et à pleine vitesse pour l'aileron. **[déduit]**

### Air libre

- **Notion** : un tour où aucune voiture n'a gêné ni aidé. C'est la condition pour juger le rythme pur.
- **Quel écart ?** Pas de valeur universelle. Une seconde protège bien de la gêne en virage lent, moins du bénéfice de l'aspiration : à 150 km/h, 1 s fait 42 m, une aspiration légère peut subsister. Avec beaucoup d'appui, deux à trois secondes sont plus sûres. **[déduit]**

## 3. Dépasser

### Les manœuvres

| Manœuvre | Principe | Quand, et quel risque | Signe après coup |
|---|---|---|---|
| Aspiration puis freinage par l'intérieur | Gagner de la vitesse derrière, se décaler, freiner côte à côte à l'intérieur | La plus sûre : longue ligne droite puis gros freinage. Risque faible si l'on est à hauteur avant le braquage | Écart qui fond en ligne droite, vitesse de pointe au-dessus de l'habitude, passage devant avant ou pendant le freinage |
| Freinage tardif (late braking, dive) | Freiner après l'autre, à l'intérieur | Écart déjà court et corde intérieure libre. Risque de sortir large ou de toucher | Freinage plus tard que d'habitude, vitesse mini plus basse ou corde manquée |
| Croisement (over-under, cutback, switchback) | Laisser l'autre entrer trop vite, prendre une corde tardive, repasser à l'accélération | Quand l'autre défend l'intérieur ou plonge. Peu risqué, demande de la patience | Entrée plus lente, accélération plus tôt ; deux changements de place en quelques secondes |
| Meilleure sortie | Préparer le virage d'avant pour arriver plus vite au suivant | Partout où une ligne droite suit. Aucun risque, mais il faut laisser un petit écart à l'entrée | Vitesse de sortie au-dessus de l'habitude, passage devant en ligne droite |
| Par l'extérieur | Tenir côte à côte, puis profiter de l'intérieur du virage suivant | Virage long ou enchaînement favorable. Risque d'être poussé dehors ; piste sale | Côte à côte long sur deux virages |
| Après une faute adverse | L'autre sort large ou glisse | Rester assez près pour en profiter. Risque : l'autre revient en piste sans voir | Vitesse de l'autre sous son habitude juste avant |

- Le freinage tardif de loin est le plus risqué : l'autre ne le voit pas venir, et celui qui plonge sort souvent large et se fait reprendre ([Driver61](https://driver61.com/uni/how-not-to-overtake/), [iRacing](https://www.iracing.com/the-art-of-racecraft/)). **[admis]**
- Réponse conseillée face à un plongeon : ne pas refermer, laisser déborder et repasser en sortie ([iRacing](https://www.iracing.com/the-art-of-racecraft/)). **[admis]**
- Un bon dépassement se prépare un ou deux virages plus tôt. L'instant où l'on passe devant n'en montre pas la cause. **[admis]**
- L'intérieur coûte : trajectoire serrée, piste moins gommée, sortie plus lente. Le dépasseur est vulnérable juste après, d'où les repassages immédiats. **[admis]**

### Quand un dépassement est-il fait ?

- Pas de définition universelle. Le classement officiel ne compte que les passages à la ligne ou aux points de chronométrage ; un pilote compte la place prise **et gardée** jusqu'au virage suivant. **[déduit]**
- Le droit à l'espace pendant la manœuvre est une autre question, traitée par le règlement : [reglement-et-drapeaux.md](reglement-et-drapeaux.md#qui-a-droit-à-lespace-).
- **Statistiques** : dire ce qu'on compte. Un repassage immédiat, une place prise au départ, un tour pris à un retardataire ou une place gagnée aux stands ne se mélangent pas.
- **Ne sont pas des dépassements** au sens du pilote : passer une voiture en perdition, arrêtée, au stand, retardataire ou qui s'écarte.

## 4. Se défendre

- **Ligne défensive** : se placer à l'intérieur tôt, avant que l'autre se décale, pour lui laisser l'extérieur. Permise si elle est choisie avant ; ce qui est interdit dépend du règlement : plus d'un changement de direction pour la FIA, changer de ligne **en réponse** au poursuivant pour iRacing ([regles-des-simulateurs.md](regles-des-simulateurs.md#comportement-en-piste)). **[établi]**
- **Coût** : entrer à l'intérieur impose un rayon plus petit, donc une vitesse mini plus basse et une sortie plus lente. Défendre fait perdre du temps par nature. **[admis]**
- **Bonne défense** : placer la voiture, freiner au plus tard sur la ligne intérieure, ralentir assez pour une corde tardive qui empêche le croisement.
- **Mauvaise défense** : regarder ses rétroviseurs, freiner trop tard, sortir large et se faire repasser.
- **Céder** : laisser passer un pilote nettement plus rapide coûte moins que se battre à chaque virage, sauf en fin de course. **[admis]**

**Reconnaître une défense** : un voisin tout près derrière **et** un passage différent de l'habitude (entrée plus lente, temps perdu). Le signe vraiment caractéristique est le **placement latéral** à l'entrée, mesurable par l'écart latéral à la ligne habituelle du pilote à l'entrée du virage. Sans position latérale, une défense se suppose, elle ne se prouve pas. **[déduit]**

## 5. Pression, bataille, train

- **Pression** : être assez près pour que l'autre pense à vous. Elle provoque des erreurs, mais aucune mesure solide d'un seuil n'a été trouvée. L'usage parle de pression sous une seconde environ. **[admis]**
- **Bataille** : deux voitures qui se disputent une place, durée et incertitude comprises. L'écart ne suffit pas : rouler cinq tours à 0,9 s sans rien tenter n'est pas une bataille pour le pilote. L'intensité vient des changements de place, du côte à côte, des feintes et de l'écart minimum. **[déduit]**
- **Train** : file de voitures à moins d'une seconde. Celui du milieu presse et est pressé. Le chrono y est celui de la voiture de tête, plus l'aspiration.
- **Suivre sans attaquer** : se tenir à 0,5–1 s pour observer, économiser ou attendre une faute est un choix, pas un manque.

## 6. Départ et premier tour

- **Procédures** : arrêté (F1, la plupart des monoplaces de formation, une partie du tourisme) ou lancé (endurance, la plupart des GT, ovale, IndyCar) : le règlement de la série décide. Déroulement et sanctions dans [reglement-et-drapeaux.md](reglement-et-drapeaux.md#déroulement-dun-week-end). iRacing : quatre feux rouges puis vert à l'arrêt (article 6.8.1 de son code). **[établi]**
- **Départ arrêté** : embrayage au point de patinage, relâché progressivement, régime stable, puis pleine charge quand les roues accrochent. Trop vite : patinage ou calage ; trop lentement : du temps perdu ([BoxThisLap](https://boxthislap.org/learn-how-to-get-the-most-out-of-the-toyota-gr86-in-iracing-with-these-tips-for-standing-starts/)). **[admis]**
- **Premier virage** : l'endroit où l'on perd le plus souvent sa course ([Speed Secrets](https://windingroad.com/?p=467)). **[admis]** Y freiner plus tôt que d'habitude est normal : pneus froids, voitures devant qui freinent plus tôt, visibilité réduite. **[déduit]**
- **Départ lancé** : garder l'écart demandé, être au bon rapport et au bon régime avant le signal, anticiper l'accélération du meneur sans la devancer. Celui qui mène choisit le moment dans la zone prévue. **[admis]**
- **Choisir sa file** : l'intérieur protège mais se coince au premier virage ; l'extérieur garde de l'élan mais peut être poussé dehors. Regarder deux voitures devant, pas le pare-chocs de la première. **[admis]**
- **Le premier tour ne se compare pas** : départ arrêté, trafic, pneus froids. **[admis]**
- **Bon départ** : à juger sur les places gagnées ou perdues **à l'entrée du premier virage** et **à la fin du premier tour**, séparément. Les places gagnées par un accident devant ne disent rien du départ.

## 7. Rythme et gestion

- **Rythme** : le temps au tour tenu dans la durée, à distinguer du meilleur tour. En course, un pilote régulier un peu plus lent bat souvent un pilote rapide qui se trompe. **[admis]**
- **Tours de fin de relais** : l'essence en moins accélère la voiture, l'usure la ralentit. Le signe du total dépend de la voiture : pneu résistant et gros réservoir, les chronos baissent ; pneu fragile, ils montent. Dans un sprint de 20 minutes en voiture école, l'essence brûlée se compte en quelques kilos. **[déduit]**
- **Gestion des pneus** : moins glisser, freiner sans pic, rouvrir le volant avant d'accélérer, ménager le pneu le plus chargé (souvent l'avant ou l'arrière extérieur du côté des virages rapides), surtout dans les premiers tours, quand une surchauffe marque le pneu pour tout le relais. Peu utile dans une course courte. **[admis]**
- **Trafic et position** : dépenser ses pneus pour passer devant un groupe lent peut valoir plus que les garder dans son sillage.
- **Prise de risque** : tenter en début de course laisse le temps de se faire reprendre ; tard, l'autre n'a plus le temps de répondre, mais une faute ne se rattrape pas.
- **Finir est une stratégie** : un incident coûte plusieurs places d'un coup, une bonne manœuvre n'en rapporte qu'une.
- **Risque et championnat** : le leader au classement assure, celui qui poursuit tente. Le même dépassement n'a pas la même valeur pour les deux.

## 8. Arrêts

- **Undercut** : s'arrêter avant l'autre pour rouler en pneus neufs pendant qu'il use les siens. Marche si le pneu neuf est tout de suite plus rapide et si la sortie se fait en piste dégagée. **Overcut** : s'arrêter après, quand le pneu neuf chauffe lentement ou que l'autre ressort dans le trafic ([Racer](https://racer.com/racerpedia/racing-101/what-are-undercut-and-overcut)). **[établi]** Une forte dégradation favorise l'undercut, une faible l'overcut ([Catapult](https://www.catapult.com/blog/how-tyre-degradation-affects-race-strategy)) ; le temps de chauffe et le trafic peuvent inverser la règle. **[admis]**
- **Place réelle pendant les arrêts** : une place gagnée parce que l'autre est au stand n'est pas un dépassement. Elle se confirme quand tout le monde s'est arrêté.
- **Coût d'un arrêt** : temps de voie des stands à vitesse limitée, moins le temps de la même portion en piste, plus l'arrêt, plus la perte du tour de rentrée et du tour de sortie. Il varie beaucoup d'un circuit à l'autre : le mesurer.
- **Tour de rentrée et tour de sortie** (in lap, out lap) : freiner au plus tard avant la ligne de vitesse, s'arrêter juste, repartir sans patiner, attaquer aussitôt. Plusieurs secondes s'y gagnent sans dépasser personne. **[admis]**

- **Ravitaillement** : quand il est permis, l'essence fixe souvent la durée de l'arrêt. Mettre 60 litres à 2,5 l/s prend 24 s : changer les quatre pneus pendant ce temps est gratuit si le règlement autorise les deux à la fois, coûteux s'il l'interdit. Un petit plein (splash) en fin de course coûte surtout la voie des stands. **[déduit]**
- **Contraintes à lire d'abord** : arrêt ou mélange obligatoire, trains de pneus comptés, fenêtre d'arrêt, nombre de mécaniciens, temps minimum d'arrêt, durée de conduite par pilote. Elles décident souvent avant le calcul.

### Undercut, exemple complet

A est devant B de 1,5 s ; l'arrêt coûte autant aux deux ; un pneu neuf et chaud gagne 2 s par tour sur un usé, mais perd 0,8 s à son premier tour, le temps de chauffer. **[déduit]**

| | B s'arrête au tour 20 | A s'arrête au tour 21 |
|---|---|---|
| Tour 21 | B en pneus neufs : gagne 2 − 0,8 = 1,2 s | A encore en pneus usés |
| Retour de A | B revient à 0,3 s | A ressort juste devant, pneus froids |
| Tour 22 | B à température | A perd 0,8 s à chauffer : B a une chance de passer |

Avec moins de 1,2 s d'avance, A ressortait déjà derrière. Sa parade : s'arrêter au même tour. L'undercut ne rapporte rien si B ressort derrière une voiture lente, ou si son pneu tiendra moins longtemps en fin de relais.

### Combien d'arrêts ?

Un modèle simple suffit souvent. Avec un relais de *n* tours, une perte *d* par tour d'âge du pneu et un arrêt qui coûte *P*, l'usure coûte environ *d × n² / 2* par relais. **[déduit]**

| Exemple : 60 tours, P = 22 s | Usure 0,05 s/tour | Usure 0,10 s/tour | Usure 0,15 s/tour |
|---|---|---|---|
| Aucun arrêt | 90 s | 180 s | 270 s |
| 1 arrêt | **67 s** | 112 s | 157 s |
| 2 arrêts | 74 s | **104 s** | 134 s |
| 3 arrêts | 88,5 s | 111 s | **133,5 s** |

(perte totale face à un pneu toujours neuf ; le minimum de chaque colonne est le bon choix : 1, 2, puis 2 ou 3 arrêts.) Deux stratégies à moins de quelques secondes l'une de l'autre se départagent par le trafic, le risque et les neutralisations, pas par le calcul.

- **Falaise** (cliff) : passé un certain âge, un pneu ne perd plus peu à peu mais d'un coup. Le modèle ci-dessus ne la voit pas : borner la longueur des relais.
- **Choix du mélange** : tendre, plus rapide et moins durable ; dur, l'inverse, et plus lent à chauffer. Partir en tendre pour gagner des places, finir en tendre sur une voiture allégée, ou s'écarter des autres pour rouler dans l'air libre : trois logiques différentes. **[admis]**
- **Couvrir ou se décaler** : devant, on copie l'arrêt du poursuivant (couvrir) ; derrière, on fait l'inverse (se décaler). **[admis]**

### Essence

- **Calcul** : essence nécessaire = consommation par tour × tours restants + réserve. En course au temps, compter les tours du **meneur** : temps restant à son passage sur la ligne / son temps au tour, arrondi au-dessus. Ajouter un tour si le règlement en prévoit un après la fin du temps, ou par sécurité si le quotient tombe près d'un entier ; retirer les tours que l'on a de retard. **[déduit]**
- **Mesurer la consommation** sur plusieurs tours de course, pas sur un tour seul : l'aspiration la baisse, l'attaque la monte.
- **Poids** : 10 kg d'essence coûtent de l'ordre de un à cinq dixièmes au tour. **[déduit]** Remplir au plus juste vaut donc une stratégie, si l'arrêt n'est pas plus long pour autant.
- **Économiser**, du moins cher au plus cher en temps : lever avant le freinage puis laisser rouler (lift and coast), monter les rapports plus tôt, rester dans l'aspiration, changer la cartographie du moteur ([Racer](https://racer.com/racerpedia/racing-101/how-does-fuel-saving-work), [Fanatec](https://www.fanatec.com/eu/en/explorer/games/gaming-tips/pit-stop-strategy-in-endurance-sim-racing/)). **[admis]** Les premiers mètres levés en bout de ligne droite coûtent peu, car la voiture y accélère à peine.
- **Quand l'économie paie** : elle rapporte le coût d'un arrêt supprimé, ou le raccourcit. Avec un arrêt à 30 s et 40 tours pour y arriver, elle vaut le coup tant qu'elle coûte moins de 0,75 s par tour. **[déduit]**
- **Fenêtre d'arrêt** : du premier tour où un plein suffit pour finir au dernier tour possible avec l'essence en place.
- **Reconnaître l'économie** : lever long au même endroit, répété sur plusieurs tours, sans voiture devant.

### Énergie électrique et hybrides

- **Récupérer** au freinage et au lever, **déployer** en sortie de virage, où la même énergie rend le plus de temps ; en bout de ligne droite elle ne combat plus que l'air. **[établi]** pour le principe.
- **Formula E** : énergie limitée pour la course ; lever avant le freinage et suivre une voiture économisent, d'où des pelotons où personne ne veut mener ([Formula E](https://www.fiaformulae.com/en/news/4099)). **[admis]**
- **Énergie par relais** (endurance moderne) : la limite n'est plus le réservoir mais une énergie totale autorisée ; mêmes calculs que l'essence, dans une autre unité ([Traxion](https://traxion.gg/how-to-manage-virtual-energy-in-le-mans-ultimate/)). **[admis]**

## 9. Neutralisations

- **Fréquence** : en F1 de 2014 à 2019, zéro à trois voitures de sécurité par course, plus d'un tiers au premier tour, et une durée typique de deux à huit tours ; les tours derrière elle durent environ 1,6 fois un tour rapide ([Heilmeier et al. 2020](https://www.mdpi.com/2076-3417/10/12/4229/html)). **[mesuré]** pour cette série. Sur ovale, c'est bien plus fréquent.
- **Pourquoi s'arrêter alors** : les autres roulent lentement, donc un arrêt coûte moins. Combien de moins dépend de la procédure et de l'endroit où l'on se trouve : pas de règle « moitié prix » (même étude). Exemple d'un Grand Prix : environ 20 s en temps normal, 12 s sous voiture de sécurité ([Motorsport.com](https://www.motorsport.com/f1/news/f1-strategy-explained-whats-an-undercut-overcut-a-drs-train-and-more/10500434/)). S'y ajoute l'attente si toute l'équipe s'arrête au même moment (double arrêt).
- **Qui y gagne** : celui qui n'a pas encore passé l'entrée des stands, celui qui devait s'arrêter bientôt. **Qui y perd** : le leader qui avait creusé l'écart, celui qui vient de s'arrêter.
- **Garder une option** : quand la probabilité est forte, retarder son arrêt garde la possibilité d'en profiter ; l'undercut prend le pari contraire. **[admis]**
- **Relance** : pneus et freins refroidis, voitures groupées. Les chauffer, garder l'écart permis, se placer pour le premier freinage. Les relances concentrent dépassements et accidents. **[admis]**
- **Pluie** : le passage au bon pneu pèse plus que toute autre décision ([meteo-et-piste.md](meteo-et-piste.md#4-pluie)).

## 10. Erreur, contact, dégâts

- **Rouler avec une voiture abîmée** : crevaison, rentrer au pas pour ne pas détruire la carrosserie ; aileron ou carrosserie touchés, comparer la perte par tour au coût d'un arrêt ; direction faussée, volant de travers en ligne droite, prudence au freinage ; surchauffe, sortir de l'aspiration, monter les rapports plus tôt. **[admis]**
- **Réparer ou continuer ?** Réparer si (perte par tour × tours restants) dépasse la durée de réparation, et si la voiture reste sûre. **[déduit]**

- **Erreur** : perte de temps par mon fait, avec ou sans sortie de piste. Le mot *incident* a plusieurs sens : fait de course jugé par des commissaires ; *point d'incident* d'iRacing, qui compte aussi une sortie de piste et ne dit pas à qui la faute ([regles-des-simulateurs.md](regles-des-simulateurs.md)).
- **Contact ou perte de contrôle ?** Un contact a une cause extérieure : voiture à moins d'une longueur, à-coup de vitesse, de cap ou de volant **avant** toute glisse, et souvent l'autre voiture qui perd du temps au même instant. Une perte de contrôle seule montre d'abord la glisse, puis la correction. **[déduit]**
- **Contact fantôme** : le retard du réseau fait qu'un choc peut être vu par l'un et pas par l'autre ; voir [le réseau](regles-des-simulateurs.md#contacts-et-réseau).
- **Dégâts** : après le choc, vitesse de pointe plus basse à puissance égale, volant décentré en ligne droite, ou passages plus lents **à tous les virages**. Une baisse de rythme limitée à un ou deux tours ressemble plus à des pneus sales, à la prudence ou au trafic. **[déduit]**
- **Éviter un incident** : lever ou changer de ligne parce qu'une voiture est en travers. Le temps perdu n'est pas une erreur.

## 11. Tableau des confusions

| On voit | Peut être | Trancher avec |
|---|---|---|
| Tour lent, voiture devant à moins de 0,5 s | Attaque ratée, simple suiveur bloqué, faute | Variation de l'écart, tentative de décalage, vitesse mini de la voiture de devant |
| Tour lent, voiture derrière à moins de 0,5 s | Défense, faute qui l'a fait revenir | L'écart fondait-il **avant** le temps perdu ? Placement à l'entrée |
| Tour rapide | Bon tour, aspiration, piste qui évolue | Voiture devant dans les lignes droites, vitesse de pointe |
| Place gagnée | Dépassement, arrêt, faute ou abandon de l'autre, pénalité | Écart autour du changement de place, vitesse de l'autre, voie des stands |
| Écart qui se réduit | Je reviens, l'autre faiblit, l'autre est gêné | Comparer chacun à **son** rythme habituel |
| Lever de pied en ligne droite | Aspiration trop forte, économie, incident devant, drapeau | Écart devant, répétition, événement voisin |
| Perte de place juste après un dépassement | Croisement réussi par l'autre | Temps entre les deux changements de place |

L'ordre des faits est la meilleure preuve : **ce qui arrive en premier est la cause.** Une voiture qui n'arrive près de moi qu'après ma faute ne l'a pas provoquée.

## Sources

Stratégie : [Heilmeier et al. 2020, simulation de course](https://www.mdpi.com/2076-3417/10/12/4229/html), [Racer, économie d'essence](https://racer.com/racerpedia/racing-101/how-does-fuel-saving-work), [Fanatec, arrêts en endurance](https://www.fanatec.com/eu/en/explorer/games/gaming-tips/pit-stop-strategy-in-endurance-sim-racing/), [Formula E, énergie](https://www.fiaformulae.com/en/news/4099).
iRacing : [code sportif](https://ir-core-sites.iracing.com/members/pdfs/iRacing_Sporting_Code.pdf) (version du 8 décembre 2026), [The art of racecraft](https://www.iracing.com/the-art-of-racecraft/), [entretien Max Esterson](https://www.iracing.com/?p=265113).
Course : [Driver61](https://driver61.com/uni/how-not-to-overtake/), [BoxThisLap, sortie de virage](https://boxthislap.org/iracing-overtaking-strategy-corner-exit/) et [départ arrêté](https://boxthislap.org/learn-how-to-get-the-most-out-of-the-toyota-gr86-in-iracing-with-these-tips-for-standing-starts/), [Speed Secrets, départs](https://windingroad.com/?p=467), [Racer, undercut](https://racer.com/racerpedia/racing-101/what-are-undercut-and-overcut), [Formula Scout, aspiration en Formula Ford](https://formulascout.com/jim-walsh-the-unassuming-master-of-slipstreaming-in-1970s-ff1600/127934).
Aérodynamique : [Wikipédia](https://en.wikipedia.org/wiki/Drafting_(aerodynamics)), [SimScale](https://www.simscale.com/blog/drafting-slipstreaming-in-racing/).
