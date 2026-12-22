# Réglages de la voiture

Lire cette page pour savoir si un comportement vient du pilote ou de la voiture, ou pour comprendre un réglage. **Ce n'est pas un guide de réglage** : l'appli analyse le pilote. Certitude : voir [README](README.md#degrés-de-certitude).

## Pilote ou voiture ?

- **Série à réglages fixes** (comme la série Rookie de FF1600, [Coach Dave](https://coachdaveacademy.com/tutorials/iracing-guide-ray-ff1600)) : tout le monde a la même voiture. Un écart vient du pilote, du trafic ou de l'aspiration. **[établi]** Vérifier dans les infos de session si le réglage est fixe avant de conclure.
- **Série à réglages libres** : un sous-virage constant, dans tous les virages d'un même type et à tous les tours, peut venir du réglage. Présent seulement à certains passages, il vient du geste. **[déduit]**
- Une voiture mal réglée se conduit quand même ; un geste mal placé se retrouve avec tous les réglages. Chercher d'abord le geste. **[admis]**
- **Impossible à trancher de l'extérieur** : le réglage d'un autre pilote est inconnu. Ne jamais écrire qu'il a « un meilleur réglage ».

## Effet de chaque réglage

Effets habituels, toutes choses égales par ailleurs. Ils peuvent s'inverser selon la voiture.

| Réglage | Dans ce sens | Effet le plus courant | Certitude |
|---|---|---|---|
| Barre antiroulis arrière | Plus dure | Plus de survirage | [établi] |
| Barre antiroulis avant | Plus dure | Plus de sous-virage | [admis], voir plus bas |
| Répartition de freinage | Vers l'avant | Plus stable au freinage, moins de rotation, avant bloqué plus tôt | [établi] |
| Répartition de freinage | Vers l'arrière | Plus de rotation, risque de tête-à-queue au freinage | [établi] |
| Pression d'un essieu | Un peu plus basse, dans la plage utile | Plus d'adhérence de cet essieu, réponse plus molle | [admis] |
| Hauteur avant / arrière | Avant plus bas ou arrière plus haut | Plus de rotation, surtout avec de l'appui | [admis] |
| Aileron avant | Plus d'appui | Moins de sous-virage en courbe rapide, rien en virage lent | [établi] |
| Aileron arrière | Plus d'appui | Plus de stabilité et d'appui, moins de pointe | [établi] |
| Carrossage | Plus négatif | Mieux en virage jusqu'à un point, moins bien au freinage et à l'accélération | [établi] |
| Pincement avant ouvert | Ouvert | Mise en virage plus vive, moins stable en ligne | [admis] |
| Différentiel | Plus bloquant | Plus de motricité, plus de sous-virage en entrée et à l'accélération légère | [admis] |
| Rapports | Plus longs | Pointe plus haute, reprises plus molles | [établi] |
| Essence | Plus | Voiture plus lourde, plus lente, équilibre décalé | [établi] |

**Désaccord** : pour la barre avant, [HP Academy](https://www.hpacademy.com/courses/suspension-tuning-and-optimization/lateral-load-transfer-basics-total-lateral-load-transfer-distribution-and-tuning) et [VRS](https://virtualracingschool.com/academy/iracing-career-guide/setups/arb-basics/) vont dans le même sens (plus dure = plus de transfert à l'avant = plus de sous-virage), alors qu'un [article d'Autosport](https://www.autosport.com/f1/news/149806/how-do-you-set-up-a-racing-car) laisse lire l'inverse. La physique du transfert de charge donne raison aux deux premiers, avec une réserve qu'ils font eux-mêmes : assouplir l'avant laisse la voiture rouler davantage et peut dégrader l'angle des pneus.

Sur une monoplace école d'iRacing, le [guide officiel de la Skip Barber](https://ir-core-sites.iracing.com/members/pdfs/Skippy_Tuning_Guide_2011_S3_080311.pdf) (2011) donne les mêmes sens : barre arrière plus dure, survirage ; il traite d'abord les corrections de **pilotage** avant celles de réglage, et rappelle qu'il n'existe pas de réglage magique.

## Où agit un réglage dans le virage

| Phase | Réglages qui comptent le plus |
|---|---|
| Freinage | Répartition, hauteur, amortisseurs avant |
| Mise en virage | Pincement, amortisseurs, barres |
| Milieu, stabilisé | Barres, ressorts, carrossage, pression, ailerons si rapide |
| Sortie | Différentiel, arrière (ressorts, barre), rapports |

Les amortisseurs n'agissent que pendant que la voiture bouge ; ils ne changent pas l'équilibre une fois stabilisée. **[établi]**

## Changer un réglage proprement

Un seul changement à la fois, plusieurs tours, puis retour au réglage de départ pour vérifier (A, B, A), méthode citée par des experts ([entretiens](https://arxiv.org/pdf/2405.02620.pdf)). Sans le retour, on mesure aussi l'évolution de la piste et du pilote. **[admis]**

## Dans l'appli

Aucun réglage n'est lu ni conseillé. Un texte sur l'équilibre décrit la voiture à cet instant (« Sous-virage »), jamais sa cause : c'est la bonne limite. Autre source générale : [Wikipédia, car setup](https://en.wikipedia.org/wiki/Car_setup).
