# La théorie appliquée à l'appli

La [base de connaissances](connaissances/README.md) décrit le sim racing sans parler de l'appli. Cette page fait le lien : ce que la théorie implique pour les seuils, les mots et les calculs de ce dépôt. **Tout ce qui parle du code, d'un seuil ou d'un écran va ici, jamais dans la base** (`tests/test_connaissances.py` le vérifie).

- Les mots de l'écran viennent de la [spec de l'appli](https://claude.ai/artifact/4ZMRLjbkCNSVdEGx7rxv9f), les seuils du [tableau des événements détectés](https://claude.ai/artifact/Txea6JJMyAhQ2ECirP4KMo) et du code. Cette page explique, elle ne décide pas. Un écart se signale au coordinateur, il ne se corrige pas en silence.
- Peut-on bâtir un seuil sur une affirmation de la base ? **[établi]** : oui. **[admis]** : oui, à valider sur de vraies courses. **[débattu]** : non, montrer les faits sans juger. **[déduit]** : seulement après vérification sur la télémétrie.
- La théorie de la télémétrie écrite pour Quentin : [Lire mon pilotage dans la télémétrie](https://claude.ai/artifact/Ld2sLuw6yZ2JzzH4ovvzKi).

## Techniques de pilotage

Théorie : [technique-pilotage.md](connaissances/technique-pilotage.md). Code : `iretro/telemetrie/` : `car.py`, `balance.py`, `techniques.py` ([format-telemetrie.md](format-telemetrie.md#techniques--ce-que-je-fais-moment-par-moment)).

- Noms affichés, à employer tels quels : Freinage en ligne, Trail braking, Freinage en virage, Petit freinage, Reprise franche, Reprise hésitante, Lever de pied, Roue libre, Sous-virage, Survirage, Glisse des quatre roues, Rotation au lâcher de frein, Tête-à-queue, Blocage de roue. L'accélérateur de maintien n'a pas de nom dans l'appli.
- Le moteur nomme sans juger, et c'est conforme à la théorie : aucune technique n'est bonne ou mauvaise hors de son virage.
- « Plus que d'habitude » n'est pas « trop ». À l'inverse, au-delà de sa dérive complète un essieu glisse, même si c'est mon habitude.
- Un conseil se donne avec son coût en temps, mesuré sur des tours propres et à l'air libre.
- **Mon accélérateur se lit sur ma pédale, pas sur le moteur** (30/12/2026). Quand je rétrograde, la voiture donne un coup de gaz toute seule : jusqu'à 75 %, de 0,05 à 0,6 s selon la voiture, parfois après la fin du frein. Sur 1 693 rétrogradages avec sept voitures, la pédale (`ThrottleRaw`) et ce que reçoit le moteur (`Throttle`) ne diffèrent que là, à 5 images près. Lues sur le moteur, 17 séances en GR86 comptaient 222 reprises hésitantes ; il y en a 124. Ma reprise habituelle était datée jusqu'à 24 m trop tôt.
- `apex_pct` du découpage est le point le plus lent du profil de vitesse, **pas** le point de corde géométrique.
- La glisse se juge essieu par essieu (vitesse latérale − distance × lacet à l'arrière, volant en plus à l'avant), jamais sur l'angle brut au centre de la voiture : `car.py` le fait.
- Il n'existe pas de valeur universelle en degrés. Les seuils de l'équilibre se comptent donc en part de la **dérive complète** du pneu, mesurée sur la voiture, et par rapport à l'habitude du pilote.

### Changer de voiture

Rien à refaire ni à régler, depuis le 24/12/2026. À chaque course, `car.py` mesure sur ma télémétrie ce qui change d'une voiture à l'autre, et la règle (`Settings`) est la même pour toutes.

| Repère | D'où il vient |
|---|---|
| Centre de la voiture | poids de chaque roue, dans la feuille de réglages d'iRacing |
| Démultiplication du volant | volant, courbe suivie et force latérale, sous 60 % de la limite ; quand plusieurs valeurs expliquent aussi bien le volant, celle où l'avant est à peu près aussi souple que l'arrière |
| Dérive complète et adhérence de chaque essieu | la force monte avec la dérive, puis plafonne |
| Appui de chaque essieu | la hauteur de caisse, qui baisse avec la vitesse comme sous une charge connue (depuis le 25/12) ; sans elle, l'adhérence qui monte avec la vitesse |
| Voiture faussée par un choc | son travers et son volant en ligne droite |
| Mon ordinaire | médiane et neuvième décile de la dérive en virage |

La piste : la force est rapportée à la charge du moment (bosses, creux). La dérive d'un pneu où il cesse de tenir davantage ne dépend presque pas de l'adhérence du sol : un virage sale se juge comme les autres (vérifié en simulation à 80 % d'adhérence). Mouillée, elle en dépend : voir « La piste change en pleine course ».

**Comment c'est vérifié** (`python -m tests.examen_techniques`) : des voitures simulées, dont l'état vrai des pneus est connu. Les critères ont été écrits avant les résultats : 85 % des gestes nets trouvés et 85 % d'annonces justes par geste, 70 % par voiture. Un geste est net quand le pneu dépasse d'au moins 15 % sa limite ; une annonce est fausse quand il en reste sous 75 % (seuil descendu de 90 % avant le premier examen : les glisses confirmées à l'œil sur la Ray sont vers 65 à 70 %).

| Examen | Règle du 24/12 | Règle d'avant | Verdict |
|---|---|---|---|
| Premier, 6 voitures jamais vues | 48 % trouvés, 93 % justes | 87 %, 93 % | raté : une voiture illisible, un gros sous-virage nommé survirage |
| Deuxième, 6 autres | 95 %, 91 % | 92 %, 78 % | raté de peu : survirages justes à 82,5 % |
| Troisième, 6 autres | 97 %, 95 % | 95 %, 86 % | réussi |

Le 25/12, l'appui se lit sur la hauteur de caisse : la règle a changé, donc de nouveaux examens, sur des voitures dont l'appui n'est pas réparti comme le poids. Chacun a montré un défaut, corrigé avant le suivant.

| Examen | Règle du 25/12 | Règle du 24/12 | Verdict |
|---|---|---|---|
| Quatrième, 6 voitures jamais vues | 82 %, 97 % | 96 %, 96 % | raté : le volant d'une monoplace à très fort appui illisible |
| Cinquième, 6 autres | 96 %, 97 % | 95 %, 97 % | une petite monoplace à 69,5 % d'annonces justes pour 70 % |
| Sixième, 6 autres | 97 %, 97 % | 96 %, 99 % | raté : volant d'un prototype lu au double, 7 blocages de roue sur 23 dits « début de blocage » |
| Septième, 6 autres | 97 %, 95 % | 97 %, 94 % | manqué de peu : survirages justes à 83 %, une monoplace légère à 68 % d'annonces justes |

Avec la règle finale, les six examens précédents donnent 95 à 97 % de gestes trouvés et 94 à 98 % d'annonces justes. Le moteur d'avant le 24/12 fait 82 % et 87 % sur le septième.

Relus après la relecture du code (repère refusé quand la limite n'a pas été approchée, rotation seulement si l'arrière glisse plus que la force du moment ne le demande), les résultats du troisième examen n'ont pas bougé.

Chaque voiture d'un examen raté passe à l'atelier : la règle suivante ne se juge que sur des voitures nouvelles. **Changer un seuil de l'équilibre demande un nouvel examen, donc de nouvelles voitures.**

Sur de vraies courses : les gestes confirmés par Quentin à Oulton Park sont tous retrouvés sous le même nom ; les moments aux pédales sont identiques ; 84 % des moments d'équilibre d'avant sont retrouvés sur les deux courses, 68 % sous le même nom. Les autres sont surtout des sous-virages légers, où l'avant n'atteignait pas sa limite. Sur quatre courses en GR86, 75 à 95 % des moments d'équilibre d'avant sont retrouvés ; les repères d'une moitié de course à l'autre s'écartent de 15 % au plus, sauf deux à 18 % (critère manqué de peu : 15 % partout), et les repères d'une course donnent au moins 85 % des mêmes moments sur une autre.

**Sur de vraies voitures jamais vues** (25/12/2026) : quinze séances de Quentin en Ferrari 296 GT3, Dallara DW12, Formula Vee, Ray FF1600, Legends et Jetta TDI, critères écrits avant. La règle du 24/12 les a ratées : appui oublié sur la Dallara, lu une fois sur deux sur la Ferrari, inventé sur la Legends. Avec la hauteur de caisse :

- l'appui de la Ferrari est le même sur cinq séances et deux circuits, avec 39 % sur l'avant (40,3 % sur la feuille de réglages d'iRacing) ; au total, celui des voitures sans aileron est proche de zéro ;
- quand un sous-virage est annoncé, l'effort dans le volant baisse, ce que la règle ne regarde pas : 6 sur 6 en Dallara, 66 sur 80 en Ferrari, 11 sur 11 en Ray, 311 sur 315 en GR86 sur piste sèche ; moins net en Vee, 18 sur 25 ;
- 119 gestes ajoutés à la main dans ces séances, 119 retrouvés ;
- critère manqué : sur la Ferrari, la dérive complète va de 2,9 à 3,7° devant et de 2,7 à 3,8° derrière selon la séance, et les repères d'une séance ne donnent le même nom qu'à 50 à 86 % des moments d'une autre (85 % demandés). Une course jugée sur ses propres mesures n'en dépend pas.

**Repères par genre de voiture : essayés, écartés.** Sur des courses de deux tours, les mesures de la course font 169 erreurs, celles d'une autre course avec la même voiture 182, celles du genre (monoplace, traction, appui, propulsion) 275. Seules les courses trop courtes pour être mesurées empruntent les repères d'une autre course de la même voiture (`references.py`).

**La piste change en pleine course** (28/12/2026) : la voiture se mesure à part dans chaque état de la piste (les périodes comparées d'`analyse.json`, puis chaque tranche entre elles), sans rien emprunter à une autre course. Sur de vraies séances de Quentin en GR86 au Red Bull Ring, la piste mouillée (`TrackWetness` 5) coûte 9 % de temps au tour, 15 % d'adhérence devant et 20 % derrière ; la dérive complète passe de 5,5 à 6,6° devant, le freinage maximal de 1,25 à 1,05 g. Trois séances sèches et deux mouillées, mises bout à bout de quatre façons, face à chaque séance jugée seule :

| | Repères mêlés (avant) | Repères de chaque état |
|---|---|---|
| Gestes d'équilibre du sec retrouvés | 80 sur 129 | 124 sur 129 |
| Annonces justes sur le mouillé | 98 sur 165 | 117 sur 117 |
| Freinages « à la limite » sur le mouillé | 2 sur 214 | les mêmes 71 que séance par séance |

En simulation (32 courses, adhérence à 65 % à partir de la mi-course), les fausses annonces passent de 25 à 5 % sur le sec et de 16 à 2 % sur le mouillé, et 89 % des gestes nets du mouillé sont trouvés, au lieu de 65 %. Un état court se juge encore mieux sur lui-même qu'avec les repères de l'autre : sur des morceaux d'un tour de la séance mouillée, 77 % des annonces sont justes, contre 44 % avec les repères du sec. En moins d'un tour, tous les virages n'ont pas été pris : rien n'est mesuré, ni équilibre, ni freinage à la limite.

**Course mouillée d'un bout à l'autre** (28/12/2026) : elle se juge sur elle-même, même courte, et ne prête ses repères à aucune autre. Part d'annonces justes sur des courses d'un tour tirées des mêmes séances en GR86, face à la séance entière :

| Repères venus de | Course sèche | Course mouillée |
|---|---|---|
| elle-même | 87 % | 76 % |
| une séance sèche | 94 % | 50 % |
| une séance mouillée | 76 % | 51 % |

Limites :

- La glisse des quatre roues n'est pas jugée en simulation (trop peu de cas nets). Sur les voitures à fort appui, une partie de celles annoncées sont légères : l'arrière n'y est pas à sa limite.
- Sur une monoplace légère, un tiers des survirages annoncés sont légers : l'arrière est à 60 à 75 % de sa limite, plus que d'habitude mais sans décrocher. Relever le seuil n'y change presque rien (essayé à 65 et 70 %).
- La GR86 n'a pas de gestes confirmés à l'œil. Pneus froids et usure ne sont pas séparés du reste.
- L'état de la piste (`TrackWetness`) se lit dans le replay, avec l'air et le vent, qui y prolongent ceux de ma télémétrie. Aucun replay d'une course mouillée n'a encore été lu.
- Une voiture simulée n'est pas iRacing : sur une voiture à appui, aucun geste n'a encore été confirmé à l'œil.
- L'empattement est supposé de 2,6 m : une erreur de 10 % change d'autant la démultiplication affichée, sans changer les gestes.

### Trail braking ou freinage en virage

La base les sépare par la pression pendant que la voiture tourne : en baisse, ou tenue. Entre les deux, pas de creux : sur mes neuf courses (509 freinages, 30/12/2026), tous les dosages existent. Un nom au bord du seuil peut donc basculer d'une lecture à l'autre. Sur la carte d'un tour, la largeur du trait montre la pression telle qu'elle est.

- **La règle** : pression moyenne en tournant sous 80 % de la plus forte. Jusqu'au 30/12, sous 80 % de celle de l'instant où le frein finit de monter, jusqu'à 3 points plus basse : un frein léger relâché en douceur passait pour tenu.
- **Essayé et écarté** : compter la durée du relâchement (0,2 s au moins). Le nom bascule moins souvent (2,9 % au lieu de 4,6 %, avec les erreurs d'une lecture du replay), mais un frein tenu une seconde puis lâché en 0,3 s devient du trail braking. C'est justement ce qu'il faut distinguer.

### Budget d'adhérence

`grip.py` compare la force que la voiture encaisse à la plus grande atteinte au même endroit dans la course. Sur mes six courses avec télémétrie, 35 virages sur 39 sont d'autant plus lents que j'en utilise moins (corrélation de rang moyenne −0,46). C'est un indice, pas une note : une trajectoire trop serrée remplit aussi le budget.

## Lire un autre pilote dans le replay

Théorie : [reconnaitre-sans-telemetrie.md](connaissances/reconnaitre-sans-telemetrie.md). Données : [format-trace.md](format-trace.md).

- **Le relevé pris pendant le filmage** (`car_frames.jsonl.gz`, [format-car-frames.md](format-car-frames.md)) donne l'avancement, le volant et le rapport de chaque voiture 60 fois par seconde : il en faut autant pour les pédales ([ci-dessous](#son-trail-braking)). Une course filmée avant lui n'en a pas.
- **Les autres fichiers ne suffisent pas** : la trace est lue en x16 (une valeur toutes les 0,27 s environ), sans volant ni rapport des autres, et le `lap_pct` de `telemetrie.json.gz` est arrondi à 5 décimales, soit 4 cm : trop grossier pour en tirer une accélération fine. **Deux choses y sont quand même** : la vitesse partout sur le tour, et le début de chaque vrai freinage de chaque voiture, à 1 ou 2 m près (`iretro/perf/driving.py`, mesuré dans [format-reference.md](format-reference.md#ce-que-valent-ces-mesures)).
- Le régime d'un autre pilote (`CarIdxRPM`) est figé : il ne vient que du son.
- Le volant d'un autre pilote est grossier (pas de 0,47° au centre, plus gros quand le volant tourne, environ 28 changements par seconde) : les petites corrections disparaissent, le contre-braquage franc reste.
- Les calculs d'ordre de grandeur de la base se vérifient sur ma voiture, dont le `.ibt` donne la vérité (`rpm`, `throttle`, accélération, latitude et longitude).
- Exclure 0,2 à 0,3 s autour de chaque changement de rapport (`CarIdxGear`).
- **L'heure lue avec une image du replay se décale par moments d'une à trois images**, environ 3 % du temps : la voiture semble sauter, de 2,40 m au pire. Dater par le numéro d'image (`ReplayFrameNum`), jamais par `SessionTime`.

### Son trail braking

`iretro/other_driver/` (28/12/2026) le lit à partir de ce relevé, et de mes propres `.ibt` avec la même voiture sur le même circuit. Ses pédales passent ensuite par le même moteur que les miennes. Rien n'est affiché.

**Examen** : critères écrits avant, code figé, quinze séances sur le sec jamais regardées (onze avec des passages propres, 201 en tout), comparé chaque fois à « il fait comme moi ». Les nombres sont dans [la base](connaissances/reconnaitre-sans-telemetrie.md#ce-que-donne-la-mesure).

| Ce que l'appli pourrait dire de lui | Verdict |
|---|---|
| Où il freine, commence son trail braking et lâche le frein ; combien il en garde en tournant | **réussi**, sauf un critère que l'examen n'a pas pu juger : voir qu'une de ses habitudes s'écarte de la mienne de 5 m ou plus. Bon sens 19 fois sur 19, à 5 m près 16 fois, mais il fallait 20 cas |
| Où il reprend l'accélérateur | raté : le repère est juste (0,8 m), mais une touche légère ne se voit pas, et une habitude sur sept est lue plus de 5 m trop tard |
| Où il est à fond, s'il lève le pied, s'il hésite | raté |
| Où il passe dans la largeur | raté : 0,35 m d'erreur pour 0,3 exigé. Le côté est bon 34 fois sur 35 quand il passe à 50 cm ou plus de ma ligne ; la distance n'est pas sûre |

Bornes :

- **Sur le sec.** Sous la pluie, avec ce que j'ai appris sur le sec, le début du trail braking n'est plus sûr (3,2 m, 8,5 m neuf fois sur dix), sa fin et le dosage si.
- Il faut quatre de mes tours entiers et propres sur ce circuit avec cette voiture ; ma course du jour suffit. En dessous, `NotEnoughLaps`.
- Le relevé peut avoir des trous. Jusqu'à 8 images manquées d'affilée (0,13 s), aucun repère ne bouge de plus de 3 m ; au-delà, la voiture est dite non vue et le passage ne compte pas. Un filmage n'en a manqué que 4 d'affilée au plus.
- `Drive.familiar` refuse une voiture qui n'est pas la mienne : la Ray lue avec ce qu'a appris la Formula Vee, et l'inverse, sont refusées. Une voiture faussée par un choc est redressée jusqu'à 5° de volant, puis n'est plus lue.
- Une seule voiture a passé l'examen, la GR86 au Red Bull Ring. La Ray à Oulton Park donne les mêmes résultats sauf pour le début du trail braking ; en Formula Vee et en Ferrari, mes séances n'ont pas assez de tours propres.
- Toucher à la lecture (`pedals.py`, `smoother.py`, `track.py`, `regression.py`, `recording.py`) demande un nouvel examen, sur des séances jamais vues : celles-ci sont usées. Depuis le 31/12/2026, `recording.py` donne ma pédale et non plus ce que reçoit le moteur : cet examen-là reste à faire avant de s'en servir. Aucun écart de geste ne se chiffre en temps : ce n'est pas démontré.

### Son tour entier, vu d'en haut

`iretro/seen_laps/` (30/12/2026) lit d'un autre pilote tout ce que la carte montre de mon tour : trajectoire, vitesse, pédales, rapports, techniques. Il écrit `seen_laps.json`, au format de mon meilleur tour ([format-tour.md](format-tour.md)). Chaque analyse le lance d'elle-même, une fois toutes ses courses faites ([étape `plus_rapide`](format-lot-etat.md)) ; à la main :

```
python -m iretro.seen_laps iRacingRetro\courses\<course>               le plus rapide de ceux qui ont ma voiture
python -m iretro.seen_laps iRacingRetro\courses\<course> --controle    et mon meilleur tour, lu comme celui d'un autre
python -m iretro.seen_laps iRacingRetro\courses\<course> --video       seulement la vidéo à regarder des tours déjà lus
```

1. **Filmer.** iRacing laisse poser ses propres caméras. Le replay s'ouvre avec deux des miennes : l'une à 60 m à la verticale de la voiture, l'autre derrière elle. Trois films : un de mes tours d'en haut, le sien d'en haut, le sien de derrière. Un quatrième, son tour en vue de poursuite, à vitesse normale et avec le son, reste pour se regarder à côté du mien (`lap_video.py`, 5 s de piste avant et après). Le jeu est ensuite refermé et ses réglages remis, et les films de mesure sont effacés une fois lus ; ceux d'une lecture arrêtée net le sont par la suivante. Rien ne se filme quand iRacing sert déjà, ni pendant une analyse.
2. **Où il passe.** Le sol de chacune de ses images se pose sur celui de mon tour, dont ma télémétrie donne chaque place.
3. **Ce qu'il fait.** Sa vitesse et ses accélérations viennent de sa trajectoire ; ses pédales, de ce que mes autres séances ont appris du lien entre le mouvement et les miennes (`ThrottleRaw` : `Throttle`, ce que reçoit le moteur, porte en plus les coups de gaz que la voiture donne seule au rétrogradage) ; ses freinages, de ses feux stop quand la voiture en a. Les phases, les rapports et les techniques se calculent ensuite comme les miens (`driven_lap`, `techniques.py`).

Quand la course n'a pas ma télémétrie, mon meilleur tour se lit aussi, sans qu'on le demande : le plus rapide n'aurait rien à quoi se comparer.
Un tour pendant lequel le jeu s'est figé ne se lit pas : le replay n'en a pas tout. C'est le suivant qui est pris.

De ma télémétrie, la lecture prend : la place de mon tour filmé (jamais celui qu'elle lit), et de mes autres séances le repère du circuit, le lien entre mouvement et pédales et les repères de la voiture. Rien d'autre de la course lue, à une exception près : les techniques d'un autre se jugent avec les repères qui jugent les miennes dans cette course, sans quoi les deux tours ne se compareraient pas. Mon tour de contrôle garde ceux d'autres courses.

Ce que vaut la lecture, mesuré le 30/12/2026 sur mes propres tours, lus comme ceux d'un autre et comparés à ma télémétrie :

| Tour | Place : une fois sur deux, au pire | Même phase | Freinages | Trail braking | Rapports | Techniques |
|---|---|---|---|---|---|---|
| **Examen** : Virginia, 30/12 (BMW M2) | 3 mm, 2 cm | 93,6 % | 6 sur 6, 1 en trop | 5 sur 6 | les 23 | 29 sur 36, 6 en trop |
| **Examen** : Oulton Park, course 10 (Formule 1600) | 3 mm, 4 cm | 97,0 % du tour | 7 sur 7 | 6 sur 6, 1 en trop | les 22 | 50 sur 52, 1 en trop |
| **Examen** : Red Bull Ring, course 8 (GR86) | 3 mm, 4 cm | 98,4 % | 7 sur 7 | 7 sur 7 | les 25 | 29 sur 31, 2 en trop |
| Oulton Park, course 9 | 4 mm, 21 cm | 98,1 % | 7 sur 7 | 6 sur 7 | les 22 | 39 sur 41, 2 en trop |
| Red Bull Ring, course 3 | 3 mm, 2 cm | 98,0 % | 7 sur 7 | 7 sur 7 | les 29 | 33 sur 35, 3 en trop |
| Red Bull Ring, course 7 | 3 mm, 2 cm | 97,9 % | 7 sur 7 | 5 sur 5, 1 en trop | les 29 | 36 sur 41, 4 en trop |
| Red Bull Ring, course 9 | 3 mm, 2 cm | 99,4 % | 7 sur 7 | 7 sur 7 | les 29 | 31 sur 32, 3 en trop |

Les tours d'examen ont été filmés et lus sans intervention, et n'avaient jamais été comparés avant ; les critères étaient écrits. À l'examen, celui d'Oulton Park valait 95,8 % : les pédales se lisent mieux depuis. **Celui de Virginia est raté** (3 critères sur 8 : place, rapports et vitesse), à cause des seules pédales : la fin des freinages se lisait mal. La cause, un feu stop sorti de l'image, est corrigée ; relu depuis, hors examen, ce tour vaut 97,4 %, 6 trail braking sur 6 et 32 techniques sur 36, 2 en trop. Il faut un nouvel examen sur cette voiture, avec un tour jamais lu. Les autres tours ont servi à régler la lecture. Aucun freinage n'est inventé, et tous commencent à 2 m près. Les 21 cm d'Oulton Park tiennent en un seul endroit, sur 26 m : le replay y montre ma voiture un peu à côté de la place qu'enregistre mon `.ibt`, et la lecture suit l'image.

Les pédales seules, sur des séances entières que rien n'avait jugées (tours lents et sorties des stands compris) : la mauvaise pédale 3,2 et 3,5 % du temps en GR86 au Red Bull Ring, 3,1 % en Formule 1600 à Oulton Park, 2,9, 3,0 et 3,6 % en BMW M2 à Virginia. Apprise sur ce que reçoit le moteur, la même lecture se trompait un peu plus (3,5 % en moyenne au lieu de 3,2 %), et manquait ou inventait 100 techniques au lieu de 78 sur les tours propres de quatre courses. Hors examen, sur des séances courtes : 4 % en Ferrari 296 GT3 sur la Nordschleife, 7 % à Laguna Seca et en BMW M2, 17 % en Formula Vee, apprise sur six minutes. D'où un essai avant tout filmage : une de mes séances est mise de côté, relue par un lien appris sans elle, et au-delà de 10 % du temps mal lu (`knowledge.WRONG_PEDALS`), rien n'est filmé.

Bornes :

- **Au sec, avec ma voiture, sur un circuit où j'ai roulé** : il faut au moins un tour filmable avec son `.ibt`, quatre tours entiers dans mes autres séances, et les repères de la voiture. Sinon rien n'est écrit, et iRacing ne s'ouvre pas.
- **Personne ne connaît la vérité d'un autre pilote.** Cinq contrôles s'en passent (`checks.py`) : l'image et le SDK, qui ne se connaissent pas, doivent dire la même chose ; la voiture ne reste pas cachée ; elle n'adhère pas plus que la mienne ; son temps au tour est le bon. Un tour qui en rate un n'est pas écrit.
- Trois voitures, chacune sur un seul circuit : la GR86 au Red Bull Ring et la BMW M2 à Virginia, qui ont des feux stop, et la Formule 1600 à Oulton Park, qui n'en a pas.
- Un frein effleuré avec l'accélérateur encore enfoncé ne se voit que sur les feux stop.
- **Un accélérateur dosé tout en haut ne se voit pas.** Le moteur de la Formule 1600 donne toute sa force dès 70 % de la pédale, celui de la GR86 dès 80 à 85 % : au-dessus, la voiture avance pareil. Un pied levé de 100 à 75 % manque donc chez un autre : c'est la première cause des techniques qui manquent en Formule 1600.

Pièges mesurés, à garder en tête avant de toucher à la lecture :

- **L'heure d'un film ne vient jamais du son** : celui d'une autre voiture arrive 0,1 à 0,2 s en retard sur son mouvement, pas celui de la mienne. Elle vient des deux changements de caméra du film, dont le numéro d'image est relevé.
- **La vidéo d'iRacing oublie parfois une image**, le plus souvent la deuxième (13 films sur 70). Un outil qui va à une image d'après leur nombre moyen par seconde, comme OpenCV, tombe alors une image à côté dans toute une partie du film, soit 0,7 m à 150 km/h. Une image se désigne par son heure dans la vidéo (`film.images`). La vidéo ne garde aussi que des secondes entières : la dernière, entamée, est perdue.
- **Aux deux bouts d'un film, le mouvement ne dit pas la pédale** : il lui faut 20 images de chaque côté de l'instant lu. Un film dépasse donc la ligne de 60 images, et sur ses 20 premières et 20 dernières la pédale garde sa position ; sans cela, un « lever de pied » s'inventait à la ligne.
- **Mon tour ne montre pas ce qui change chez les autres** (son, feux stop retardés par le réseau) : les contrôles sans vérité se font sur chaque voiture.
- **En virage, un feu stop sort de l'image.** Vue d'aussi près, une voiture large s'y décale et s'y tourne : un de ses feux disparaît, l'autre s'écarte de sa place. Chacun se cherche donc à part, et un seul suffit : ils s'allument ensemble. Sur la BMW M2 à Virginia, cherchés tous à leur place, mes feux et ma pédale de frein se contredisaient sur 4,5 % des images du tour, presque toutes à la fin des freinages ; 0,2 % depuis.
- **Le grain du bitume du jeu se répète** tous les 5,12 m : une image se pose alors très bien au mauvais endroit. C'est la suite des images qui tranche.
- Le `.ibt` arrondit ma place au centimètre : elle est lissée sur 17 images.

## Événements de course

Théorie : [course-et-strategie.md](connaissances/course-et-strategie.md).

| Notion affichée | Ce que dit la théorie | À garder en tête |
|---|---|---|
| Côte à côte (4 m, 0,5 s, au-dessus de 40 km/h ; montré dans Mes moments) | Un chevauchement se mesure en longueur, pas en secondes | Même longueur pour toutes les voitures ; le décalage réseau est du même ordre |
| Dépassement (tenu 2 s, écart d'au plus 3 s autour du croisement) | Pas de définition universelle | Un repassage au bout de 3 s donne deux dépassements ; un croisement repris en 1,5 s n'en donne aucun |
| Incident avec dégâts (rythme sous 93 % pendant 20 s) | Pneus sales, prudence ou avertissement à purger donnent le même signe | Un indice, pas une preuve |
| J'attaque, Je défends (probable) | Du temps perdu près d'une voiture n'est pas une intention | Le mot « probable » doit rester. Le placement latéral le prouverait |
| Pression (moins de 1 s pendant la moitié du tour) | Aucune mesure solide d'un seuil | Un choix raisonnable, pas une vérité |
| Bataille (au plus 1 s pendant au moins 10 s) | Une bataille suppose une place disputée | Rouler longtemps à 0,9 s sans rien tenter remplit le critère |
| Air libre (1 s) | L'aspiration peut agir plus loin | Un tour « à l'air libre » peut encore être un peu aidé en ligne droite |
| Mon tour moyen face au vainqueur | Le vainqueur roule souvent seul devant, ou au contraire dans un peloton | L'écart mélange niveau, trafic et aspiration |
| Meilleur tour | Peut avoir été fait dans l'aspiration | Le dire si une voiture précédait de près |

L'événement *Incident* de l'appli n'est pas le *point d'incident* d'iRacing : il exclut la sortie de piste seule et ajoute les dégâts.

**Pluie ou piste qui sèche en pleine course** : la base dit de ne rien comparer entre sec et mouillé ([météo](connaissances/meteo-et-piste.md#7-comparer-deux-séances)). L'appli l'applique à l'intérieur d'une course (`iretro/track_state.py`, 28/12/2026) : virage raté, attaque, défense et réaction ne se jugent que face à mes passages sur une piste dans le même état, lu dans le rythme du peloton (4 % d'écart) ; un ralentissement ou des dégâts, que face à la vitesse habituelle de la voiture ramenée à la piste du moment ; la carte des virages, le duel avec un pilote plus rapide et mes gestes habituels ne prennent que les tours de l'état où j'ai le plus roulé. Ma place au rythme (`iretro/pace.py`) compare alors chaque pilote à moi tour par tour, sur les tours faits tous les deux : parti avant la pluie, il n'a que des tours au sec. Mes techniques se jugent à part dans chaque état ([ci-dessus](#changer-de-voiture)). Les 15 courses analysées ont toutes été courues au sec : la règle est éprouvée sur elles, mouillées par le calcul, pas sur une vraie averse.

## Chiffres affichés

Théorie : [analyse-de-donnees.md](connaissances/analyse-de-donnees.md).

- **Tour propre et tour à l'air libre** sont séparés dans l'appli, et c'est juste.
- **Sans verdict d'iRacing**, l'appli juge avec le meilleur tour d'iRacing, puis, pour mes tours, avec les points que compte ma télémétrie, sinon avec la surface relevée dans le replay, qui ne voit pas un contact sans sortie ; `clean_source` dit laquelle a servi ([format-course.md](format-course.md)).
- **Passage propre n'est pas tour propre** : dans l'analyse par virage (`perf/analyse.py`), un passage est propre s'il est hors premier tour, sans sortie relevée, ni stand, ni perte de contrôle restée sur la piste (vitesse mini sous la moitié de l'habituelle). Les miens, sans incident compté par ma télémétrie non plus.
- **Tour théorique** : un seul calcul, la somme des meilleurs **secteurs**, faite à l'extraction (`course.json`) et reprise par `analyse.json` et `semaine.json` ; la page Une course additionne encore elle-même les mêmes secteurs. La somme des meilleurs **virages**, bien plus optimiste, a été retirée le 22/12.
- **Régularité** : écart-type des tours propres (`regularite_*_s`) dans les fichiers, points et zone à l'écran. Montrer les points est le bon choix : on voit la tendance et le tour raté.
- **Mon tour moyen face au vainqueur** : moyennes sur des tours propres, mais pas à l'air libre. Écart réel sur la course, pas mesure pure du niveau.
- **Mes virages face aux pilotes de mon niveau** : l'écart *à rythme égal* (`ecart_a_rythme_egal_s`, toute la classe ramenée à mon rythme par un rapport médian), le même calcul dans Une course et La semaine.
- **Couleur d'un virage** : dès 0,15 s sur une course, 0,1 s sur la semaine (médiane de plusieurs courses). Mesuré sur 10 courses d'Oulton Park : le hasard seul colore environ 22 % des virages d'une course, presque aucun sur la semaine. Pas de « pire virage » sur une seule course.
- **Points forts et faibles** (fichiers d'analyse) : 0,1 s et 2 % du virage. Solide seulement si cela se répète sur plusieurs courses.
- **Progression** (`perf/progression.py`) : conclut « progrès » ou « recul » dès 0,05 s, bien sous le bruit d'une course à l'autre, et compte une course mouillée comme les autres. À revoir avant de l'afficher.

## Règles iRacing

Théorie : [regles-des-simulateurs.md](connaissances/regles-des-simulateurs.md).

- Le **verdict d'iRacing** fait foi pour le tour propre : c'est la seule source qui connaît les limites de piste réelles. Sans ses résultats, le compteur d'incidents de ma télémétrie le donne pour mes tours, et dit ce qu'est chacune de mes fautes (1 point : sortie de piste ; 2 ou plus d'un coup : incident) ; la surface sous la voiture, même à 60 Hz, ne montre que 10 de mes 30 sorties de piste comptées (7 courses, 28/12).
- **« Contact avec… »** : la détection accepte une voiture à 0,15 s ou moins au moment où je perds le contrôle, sans autre preuve. Vu le décalage du réseau, c'est « probable », pas certain.
- « Incident » n'accuse personne. Éviter tout mot qui désigne un coupable, sauf si la chronologie le montre.
- Un lever long en ligne droite juste après une sortie de piste peut être un avertissement à purger : piège pour la détection des dégâts et des levers.
- `course_data.sof` applique la moyenne exponentielle de la communauté, non confirmée par iRacing : garder le mot « estimé ».
- Le Safety Rating et l'iRating ne mesurent pas le pilotage ; le projet ne s'appuie pas sur l'iRating pour ses chiffres.

## Conditions, matériel, réglages

- **Météo** : affichée comme contexte, sans conclusion. Vent et pluie sont mesurés pendant la course, à la ligne de départ. Ce que la session annonce date de son chargement : 0 % de pluie pour deux séances de Quentin sous l'eau, un vent à 5 km/h et 29° près sur ses 15 courses. Le vent n'a d'intérêt que rapporté à l'orientation du circuit. Écrire « piste plus chaude de 12 °C » (un fait), pas « à cause de la chaleur » (une cause).
- **Pneus** : ne pas écrire « pneus usés » ou « pneus froids » à partir du chrono seul. Les températures ne sont pas extraites ; si on les ajoute depuis le `.ibt`, vérifier d'abord qu'iRacing les rafraîchit en piste et pas seulement aux stands.
- **Réglages** : aucun n'est lu ni conseillé. Un texte sur l'équilibre décrit la voiture à cet instant, jamais sa cause. Celui d'un autre pilote est inconnu.
- **Matériel** : deux contrôles seraient utiles en coulisses, l'étalonnage des pédales sur la course entière et les chutes de fluidité autour d'une erreur. Couple volant et fréquence d'image sont à chercher dans le `.ibt` d'origine.
- **Rien ne tourne pendant la course** : tout programme en plus menace la fluidité.

## Conseils et progression

Théorie : [progression-et-mental.md](connaissances/progression-et-mental.md).

- Montrer un petit nombre de virages, avec le temps et la vidéo du passage, est conforme à la théorie du retour utile. Le bon passage du pilote lui-même est un support au moins aussi utile que celui d'un pilote plus rapide.
- Rien n'invite encore à **revoir** un point travaillé la semaine d'avant : « le virage que je voulais améliorer, où en est-il ? ».
- **Ne jamais afficher un état mental** (« tu as paniqué », « déconcentré ») : on ne mesure que des gestes et des temps.
