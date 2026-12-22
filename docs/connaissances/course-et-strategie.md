# Course et stratégie

Lire cette page pour définir, détecter ou expliquer ce qui se passe **entre les voitures** : dépassement, défense, bataille, pression, aspiration, air libre, départ, arrêt, dégâts. Le geste de pilotage lui-même est dans [technique-pilotage.md](technique-pilotage.md), le règlement et les points d'incident dans [regles-iracing.md](regles-iracing.md).

Certitude : **[établi]**, **[admis]**, **[débattu]**, **[déduit]**, **[projet]**, voir [README](README.md#degrés-de-certitude). Voiture par défaut : FF1600, course courte, sans arrêt obligatoire.

Sommaire : [1. Mesurer un écart](#1-mesurer-un-écart) · [2. Aspiration et air sale](#2-aspiration-et-air-sale) · [3. Dépasser](#3-dépasser) · [4. Se défendre](#4-se-défendre) · [5. Pression, bataille, train](#5-pression-bataille-train) · [6. Départ et premier tour](#6-départ-et-premier-tour) · [7. Rythme et gestion](#7-rythme-et-gestion) · [8. Arrêts](#8-arrêts) · [9. Erreur, contact, dégâts](#9-erreur-contact-dégâts) · [10. Tableau des confusions](#10-tableau-des-confusions) · [11. Dans l'appli](#11-dans-lappli)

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

Conséquence : deux voitures se chevauchent dès que leur écart est plus petit qu'une longueur, soit 0,1 s à 150 km/h mais 0,24 s à 60 km/h. **Un seuil fixe de 0,1 s voit bien le côte à côte en ligne droite et en manque une partie dans les virages lents** : l'appli le juge donc en mètres.

L'accordéon : au freinage, l'écart en mètres fond alors que l'écart en secondes ne bouge pas. Se rapprocher en mètres dans un virage lent n'est donc pas « revenir » sur quelqu'un.

## 2. Aspiration et air sale

### Aspiration (draft, tow, slipstream)

- **Définition** : derrière une voiture, l'air est déjà en mouvement ; la traînée baisse, on roule plus vite à puissance égale. La voiture de devant y gagne aussi un peu ([Wikipédia](https://en.wikipedia.org/wiki/Drafting_(aerodynamics))). **[établi]**
- **Grandeur mesurée** : pour une F1 de 2019 simulée à environ 3,5 m, −22 % de traînée derrière, −8 % devant, mais aussi −53 % d'appui derrière ([SimScale](https://www.simscale.com/blog/drafting-slipstreaming-in-racing/)). **[admis]** : une seule simulation, **pas transposable** en chiffres à une FF1600.
- **Pour une FF1600** : aucune mesure publiée trouvée. Calcul avec les hypothèses de [reconnaitre-sans-telemetrie.md](reconnaitre-sans-telemetrie.md) (sortie de virage à 108 km/h) : **[déduit]**

| Ligne droite | Traînée −10 % | −20 % | −30 % |
|---|---|---|---|
| 300 m | 0,04 s, +2 km/h | 0,08 s, +4 km/h | 0,12 s, +6 km/h |
| 600 m | 0,12 s, +3 km/h | 0,25 s, +7 km/h | 0,37 s, +11 km/h |
| 900 m | 0,23 s, +5 km/h | 0,47 s, +10 km/h | 0,71 s, +15 km/h |

Ces gains supposent la réduction tenue sur toute la ligne droite, ce qui demande de suivre de près : c'est un maximum, pas une mesure. L'aspiration **peut** ainsi valoir quelques dixièmes par tour, autant que l'écart de niveau que l'on cherche à mesurer. Un meilleur tour fait dans l'aspiration n'est pas une preuve de rythme.

- **Jusqu'où** : l'effet diminue avec la distance, sans limite nette. Pas de distance sourcée pour cette voiture : ne pas écrire qu'il s'arrête à une seconde.
- **Slingshot** : rester dans le sillage, puis se décaler au dernier moment avec la vitesse accumulée. L'élan se perd vite une fois sorti. **[admis]**
- **Mener n'est pas toujours un avantage** : dans les pelotons de FF1600, la place recherchée au début du dernier tour était la deuxième ou la troisième ([un spécialiste des années 1970](https://formulascout.com/jim-walsh-the-unassuming-master-of-slipstreaming-in-1970s-ff1600/127934)). **[admis]** Une place perdue en ligne droite dans un peloton n'est donc pas forcément une erreur.
- **Casser l'aspiration** : le même pilote gagnait en creusant l'écart dès le premier virage. Deux voitures qui se battent perdent du temps toutes les deux ; coopérer jusqu'aux derniers tours en fait gagner aux deux. **[admis]**

### Air sale

- Avec de l'appui, suivre de près fait perdre de l'adhérence, surtout à l'avant : sous-virage, pneus qui chauffent, freins moins refroidis. **[établi]**
- Sans ailerons, l'effet est faible et les voitures peuvent se suivre de près en virage ([article iRacing sur la FF1600](https://www.iracing.com/?p=265113)). **[admis]**
- **Selon la voiture** : « suivre coûte du temps en virage » est vrai en monoplace à appui ou en GT3, presque faux en FF1600. En FF1600, on perd du temps derrière quelqu'un parce qu'on ne peut pas prendre sa ligne ou sa vitesse, pas à cause de l'air.

### Air libre

- **Notion** : un tour où aucune voiture n'a gêné ni aidé. C'est la condition pour juger le rythme pur.
- **Seuil de l'appli** : aucune voiture à moins de 1 s. **[projet]** À 150 km/h, 1 s fait 42 m : une aspiration légère peut subsister au-delà. Le seuil protège bien de la gêne, moins bien du bénéfice de l'aspiration.

## 3. Dépasser

### Les manœuvres

| Manœuvre | Principe | Trace dans les données |
|---|---|---|
| Aspiration puis freinage par l'intérieur | Gagner de la vitesse derrière, se décaler, freiner côte à côte à l'intérieur | Écart qui fond en ligne droite, vitesse de pointe au-dessus de l'habitude, croisement avant ou pendant le freinage |
| Freinage tardif (late braking, dive) | Freiner après l'autre, à l'intérieur | Freinage plus tard que d'habitude, vitesse mini plus basse ou corde manquée |
| Croisement (over-under, cutback, switchback) | Laisser l'autre entrer trop vite, prendre une corde tardive, repasser à l'accélération | Entrée plus lente, accélération plus tôt ; deux croisements en quelques secondes |
| Meilleure sortie | Préparer le virage d'avant pour arriver plus vite au suivant | Vitesse de sortie au-dessus de l'habitude, croisement en ligne droite |
| Par l'extérieur | Tenir côte à côte, puis profiter de l'intérieur du virage suivant | Côte à côte long sur deux virages |
| Après une faute adverse | L'autre sort large ou glisse | Vitesse de l'autre sous son habitude juste avant |

- Le freinage tardif de loin est le plus risqué : l'autre ne le voit pas venir, et celui qui plonge sort souvent large et se fait reprendre ([Driver61](https://driver61.com/uni/how-not-to-overtake/), [iRacing](https://www.iracing.com/the-art-of-racecraft/)). **[admis]**
- Réponse conseillée face à un plongeon : ne pas refermer, laisser déborder et repasser en sortie ([iRacing](https://www.iracing.com/the-art-of-racecraft/)). **[admis]**
- Un bon dépassement se prépare un ou deux virages plus tôt. Montrer seulement l'instant du croisement cache la cause. **[admis]**
- L'intérieur coûte : trajectoire serrée, piste moins gommée, sortie plus lente. Le dépasseur est vulnérable juste après, d'où les repassages immédiats. **[admis]**

### Quand un dépassement est-il fait ?

- Pas de définition universelle. En F1, selon un guide de 2022, l'attaquant à l'intérieur a droit à l'espace si sa roue avant est devant la roue arrière de l'autre ; à l'extérieur, il doit être côte à côte ([Motorsport.com](https://www.motorsport.com/f1/news/insiders-guide-rules-of-overtaking/7427184/)) ; ces consignes changent souvent. **[admis]** iRacing n'écrit rien d'aussi précis (voir [regles-iracing.md](regles-iracing.md)). **[établi]**
- Dans l'appli, un dépassement doit tenir 2 s, avec un écart d'au plus 3 s autour du croisement. **[projet]** Un repassage au bout de 3 s donne donc deux dépassements ; un croisement repris en 1,5 s n'en donne aucun, alors que c'est un beau moment : `side_by_side` le note dans `events.json`, mais aucune page ne le montre.
- **Ne sont pas des dépassements** au sens du pilote : passer une voiture en perdition, arrêtée, au stand, retardataire ou qui s'écarte.

## 4. Se défendre

- **Ligne défensive** : se placer à l'intérieur tôt, avant que l'autre se décale, pour lui laisser l'extérieur. Permise si elle est choisie avant, interdite si elle **répond** au mouvement de l'autre : c'est la définition iRacing du blocage (blocking), article 8.1.1.3. **[établi]** La règle du « un seul mouvement » vient de la F1 et d'autres championnats, pas du code iRacing. **[établi]**
- **Coût** : entrer à l'intérieur impose un rayon plus petit, donc une vitesse mini plus basse et une sortie plus lente. Défendre fait perdre du temps par nature. **[admis]**
- **Bonne défense** : placer la voiture, freiner au plus tard sur la ligne intérieure, ralentir assez pour une corde tardive qui empêche le croisement.
- **Mauvaise défense** : regarder ses rétroviseurs, freiner trop tard, sortir large et se faire repasser.
- **Céder** : laisser passer un pilote nettement plus rapide coûte moins que se battre à chaque virage, sauf en fin de course. **[admis]**

**Reconnaître une défense** : un voisin tout près derrière **et** un passage différent de l'habitude (entrée plus lente, temps perdu). Le signe vraiment caractéristique est le **placement latéral** à l'entrée, invisible sans latitude et longitude. Avec le `.ibt`, l'écart latéral à ma ligne habituelle à l'entrée du virage est le meilleur discriminant à ajouter. **[déduit]**

## 5. Pression, bataille, train

- **Pression** : être assez près pour que l'autre pense à vous. Elle provoque des erreurs, mais aucune mesure solide du seuil n'a été trouvée. Moins de 1 s pendant la moitié du tour est un choix raisonnable de l'appli. **[projet]**
- **Bataille** : deux voitures qui se disputent une place, durée et incertitude comprises. Seuil de l'appli : au plus 1 s pendant au moins 10 s. **[projet]** Rouler 5 tours à 0,9 s sans rien tenter remplit ce critère sans être une bataille pour le pilote ; l'intensité vient des croisements, du côte à côte et de l'écart minimum.
- **Train** : file de voitures à moins d'une seconde. Celui du milieu presse et est pressé. Le chrono y est celui de la voiture de tête, plus l'aspiration.
- **Suivre sans attaquer** : se tenir à 0,5–1 s pour observer, économiser ou attendre une faute est un choix. Ne pas le présenter comme un manque.

## 6. Départ et premier tour

- **Procédure iRacing** : départ arrêté surtout sur circuit routier (quatre feux rouges, puis vert, article 6.8.1) ; départ lancé surtout sur ovale (6.8.2). Tout mouvement avant le vert peut être un départ anticipé (6.8.1.3). **[établi]**
- **Départ arrêté** : embrayage au point de patinage, relâché progressivement, régime stable, puis pleine charge quand les roues accrochent. Trop vite : patinage ou calage ; trop lentement : du temps perdu ([BoxThisLap](https://boxthislap.org/learn-how-to-get-the-most-out-of-the-toyota-gr86-in-iracing-with-these-tips-for-standing-starts/)). **[admis]**
- **Premier virage** : l'endroit où l'on perd le plus souvent sa course ([Speed Secrets](https://windingroad.com/?p=467)). **[admis]** Y freiner plus tôt que d'habitude est normal : pneus froids, voitures devant qui freinent plus tôt, visibilité réduite. **[déduit]**
- **Le premier tour ne se compare pas** : départ arrêté, trafic, pneus froids. Il est exclu du « tour propre ». **[projet]**, conforme à la pratique.
- **Bon départ** : à juger sur les places gagnées ou perdues **à l'entrée du premier virage** et **à la fin du premier tour**, séparément. Les places gagnées par un accident devant ne disent rien du départ.

## 7. Rythme et gestion

- **Rythme** : le temps au tour tenu dans la durée, à distinguer du meilleur tour. En course, un pilote régulier un peu plus lent bat souvent un pilote rapide qui se trompe. **[admis]**
- **Tours de fin de relais** : l'essence en moins accélère la voiture, l'usure la ralentit. En FF1600 sur 12 à 20 minutes ([formats de course](https://coachdaveacademy.com/tutorials/iracing-guide-ray-ff1600)), l'essence brûlée se compte en quelques kilos : effet faible devant l'aspiration et le trafic. **[déduit]**
- **Gestion des pneus** : moins glisser en début de relais pour garder du rythme à la fin. Peu utile dans une course courte. **[admis]**
- **Économie d'essence** : lever avant le freinage (lift and coast). Dans les données : lever long en fin de ligne droite, répété au même endroit sur plusieurs tours, sans voiture devant. Inutile en FF1600 en sprint.
- **Prise de risque** : tenter en début de course laisse le temps de se faire reprendre ; tard, l'autre n'a plus le temps de répondre, mais une faute ne se rattrape pas.
- **Finir est une stratégie** : en iRacing, un incident coûte à la fois des places, de l'iRating et du Safety Rating.

## 8. Arrêts

Peu utile pour les courses de FF1600 sans arrêt ; à lire pour les courses à relais.

- **Undercut** : s'arrêter avant l'autre pour rouler en pneus neufs pendant qu'il use les siens. Marche si le pneu neuf est tout de suite plus rapide et si la sortie se fait en piste dégagée. **Overcut** : s'arrêter après, quand le pneu neuf chauffe lentement ou que l'autre ressort dans le trafic ([Racer](https://racer.com/racerpedia/racing-101/what-are-undercut-and-overcut)). **[établi]**
- **Place réelle pendant les arrêts** : une place gagnée parce que l'autre est au stand n'est pas un dépassement. Elle se confirme quand tout le monde s'est arrêté.
- **Coût d'un arrêt** : temps de voie des stands à vitesse limitée + arrêt + tour de sortie en pneus froids. Le mesurer sur la course elle-même.

## 9. Erreur, contact, dégâts

- **Erreur** : perte de temps par mon fait, avec ou sans sortie de piste. Le mot *incident* a **deux sens** : le *point d'incident* d'iRacing, qui compte aussi une sortie de piste (1x) et ne dit pas à qui la faute ([regles-iracing.md](regles-iracing.md)) ; l'événement *Incident* de l'appli, qui exclut la sortie de piste seule et ajoute les dégâts.
- **Contact ou perte de contrôle ?** Un contact a une cause extérieure : voiture à moins d'une longueur, à-coup de vitesse, de cap ou de volant **avant** toute glisse, et souvent l'autre voiture qui perd du temps au même instant. Une perte de contrôle seule montre d'abord la glisse, puis la correction. **[déduit]**
- **Contact fantôme** : le retard du réseau fait qu'un choc peut être vu par l'un et pas par l'autre ; voir [le réseau](regles-iracing.md#contacts-et-réseau).
- **Dégâts** : après le choc, vitesse de pointe plus basse à puissance égale, volant décentré en ligne droite, ou passages plus lents **à tous les virages**. Une baisse de rythme limitée à un ou deux tours ressemble plus à des pneus sales, à la prudence ou au trafic. **[déduit]**
- **Éviter un incident** : lever ou changer de ligne parce qu'une voiture est en travers. Le temps perdu n'est pas une erreur.

## 10. Tableau des confusions

| On voit | Peut être | Trancher avec |
|---|---|---|
| Tour lent, voiture devant à moins de 0,5 s | Attaque ratée, simple suiveur bloqué, faute | Variation de l'écart, tentative de décalage, vitesse mini de la voiture de devant |
| Tour lent, voiture derrière à moins de 0,5 s | Défense, faute qui l'a fait revenir | L'écart fondait-il **avant** le temps perdu ? Placement à l'entrée |
| Tour rapide | Bon tour, aspiration, piste qui évolue | Voiture devant dans les lignes droites, vitesse de pointe |
| Place gagnée | Dépassement, arrêt, faute ou abandon de l'autre, pénalité | Écart autour du croisement, vitesse de l'autre, voie des stands |
| Écart qui se réduit | Je reviens, l'autre faiblit, l'autre est gêné | Comparer chacun à **son** rythme habituel |
| Lever de pied en ligne droite | Aspiration trop forte, économie, incident devant, drapeau | Écart devant, répétition, événement voisin |
| Perte de place juste après un dépassement | Croisement réussi par l'autre | Temps entre les deux croisements |

L'ordre des faits est la meilleure preuve : **ce qui arrive en premier est la cause.** Une voiture qui n'arrive près de moi qu'après ma faute ne l'a pas provoquée.

## 11. Dans l'appli

Seuils exacts : [tableau des événements détectés](https://claude.ai/artifact/Txea6JJMyAhQ2ECirP4KMo). Mots à l'écran : [spec de l'appli](https://claude.ai/artifact/4ZMRLjbkCNSVdEGx7rxv9f).

| Notion affichée | Ce que dit la théorie | À garder en tête |
|---|---|---|
| Côte à côte (4 m, 0,5 s, au-dessus de 40 km/h ; montré dans Mes moments) | Un chevauchement se mesure en longueur | Même longueur pour toutes les voitures ; le décalage réseau est du même ordre |
| Incident avec dégâts (rythme sous 93 % pendant 20 s) | Pneus sales, prudence ou avertissement à purger donnent le même signe | Un indice, pas une preuve |
| J'attaque, Je défends (probable) | Du temps perdu près d'une voiture n'est pas une intention | Le mot « probable » doit rester. Le placement latéral le prouverait |
| Air libre (1 s) | L'aspiration peut agir plus loin | Un tour « à l'air libre » peut encore être un peu aidé en ligne droite |
| Mon tour moyen face au vainqueur | Le vainqueur roule souvent seul devant, ou au contraire dans un peloton | L'écart mélange niveau, trafic et aspiration |
| Meilleur tour | Peut avoir été fait dans l'aspiration | Le dire si une voiture précédait de près |

## Sources

iRacing : [code sportif](https://ir-core-sites.iracing.com/members/pdfs/iRacing_Sporting_Code.pdf) (version du 8 décembre 2026), [The art of racecraft](https://www.iracing.com/the-art-of-racecraft/), [entretien Max Esterson](https://www.iracing.com/?p=265113).
Course : [Driver61](https://driver61.com/uni/how-not-to-overtake/), [BoxThisLap, sortie de virage](https://boxthislap.org/iracing-overtaking-strategy-corner-exit/) et [départ arrêté](https://boxthislap.org/learn-how-to-get-the-most-out-of-the-toyota-gr86-in-iracing-with-these-tips-for-standing-starts/), [Speed Secrets, départs](https://windingroad.com/?p=467), [Motorsport.com, règles F1](https://www.motorsport.com/f1/news/insiders-guide-rules-of-overtaking/7427184/), [Racer, undercut](https://racer.com/racerpedia/racing-101/what-are-undercut-and-overcut), [Formula Scout, aspiration en FF1600](https://formulascout.com/jim-walsh-the-unassuming-master-of-slipstreaming-in-1970s-ff1600/127934).
Aérodynamique : [Wikipédia](https://en.wikipedia.org/wiki/Drafting_(aerodynamics)), [SimScale](https://www.simscale.com/blog/drafting-slipstreaming-in-racing/).
