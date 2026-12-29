# Analyse de performance (`analyse.json`)

Module : `iretro/perf/`. Brique indépendante, sans interface : elle lit les données déjà extraites d'une course (`course.json`, `positions.json.gz`, `circuit.json`, voir [format-course.md](format-course.md)) et écrit `analyse.json` dans le même dossier. Elle ne dépend ni d'iRacing ni de la trace brute, seulement de la bibliothèque standard de Python : elle tourne sous Windows et Linux.

```
python -m iretro.perf iRacingRetro\courses\<course>        une course
python -m iretro.perf --tout                               toutes les courses
python -m iretro.perf <course> --redecouper                refaire le découpage en virages du circuit
python -m iretro.perf.synthetique                          course synthétique pour essayer sans iRacing
```

Depuis Python (l'appli) : `perf.analyser_dossier(dossier)` calcule et écrit, `perf.charger(dossier)` relit, `perf.a_jour(dossier)` dit s'il faut recalculer (fichier absent, d'une version plus ancienne du format, ou plus vieux que ses données). Le lot du soir la lance après l'extraction (étape `analyse`) ; un échec n'empêche pas la course d'être faite, elle est refaite au lot suivant.

## Organisation du code

| Fichier | Rôle |
|---|---|
| `donnees.py` | Seule porte d'entrée vers les données de l'extraction, lues par `iretro.formats` (noms, versions, montée de version). Si leur contenu change, c'est le seul fichier de la brique à adapter. |
| `decoupage.py` | Découpage du circuit en virages (virages livrés avec l'appli, sinon profil de vitesse ; référence du circuit). |
| `analyse.py` | Passages, temps par virage et par tour, régularité, comparaison aux autres, enchaînements de virages, vidéos. |
| `progression.py` | Progression d'une course à l'autre à partir de plusieurs `analyse.json` (tour, virages, enchaînements). Utilisée par le bilan de la semaine ([format-semaine.md](format-semaine.md)). |
| `__init__.py`, `__main__.py` | Interface Python et ligne de commande. |
| `synthetique.py` | Course synthétique dont on connaît l'instant exact de chaque passage (tests, démo). |

## Découpage en virages

Chaque virage est un **tronçon** du tour : du point le plus rapide avant son freinage au point le plus rapide avant le virage suivant (entrée, apex, sortie et la ligne droite qui suit, là où se paie une mauvaise sortie). Le premier tronçon part de la ligne, le dernier y arrive : les tronçons couvrent exactement le tour, donc la somme des temps par virage est le temps du tour.

Le replay ne dit pas où sont les virages. Deux façons de le savoir :

- **Virages livrés avec l'appli** : `iretro/data/corner_names.json` donne ceux de chaque circuit connu, une entrée par identifiant iRacing (un par tracé) : leur place, leur sens, leur numéro officiel (`V9`) et leur vrai nom. Dès la première course, le découpage est complet et ne dépend ni de la voiture ni de la course : un virage que l'une freine et que l'autre passe à fond reste un virage. Le profil de vitesse n'y place que l'apex (le creux du virage, son milieu s'il n'y en a pas) et la limite entre deux tronçons.
- **Profil de vitesse**, pour un autre circuit : la vitesse de toutes les voitures, déduite de leur avancement entre deux échantillons, médiane tous les ~10 m du tour sur leurs tours propres, puis lissée. Chaque creux qui fait perdre au moins 3 % de la vitesse maximale est un virage ; son point le plus lent est l'apex. Les courbes passées à fond n'en sont pas. Les virages sont numérotés dans l'ordre, sans nom.

**Contrôle des virages livrés** (`decoupage.align`) : ils sont posés sur le tracé relevé dans le replay (`circuit.json`), à 2,5 % du tour près (la ligne d'arrivée d'iRacing n'est pas toujours à la place exacte de la vraie). Au moins 75 % des changements de direction du tracé doivent tomber dans ces virages, dans le bon sens. Sinon ce n'est pas le même tracé : le circuit est découpé sur la vitesse, sans aucun nom (`nom` : `null`), car un nom faux est pire qu'un numéro.

**Référence du circuit** : pour que les virages restent les mêmes d'une course à l'autre (comparaison d'une semaine à l'autre), le premier découpage d'un circuit est gardé dans `iRacingRetro/circuits/<id du circuit>/decoupage.json` et réutilisé ensuite. Ce fichier peut être corrigé à la main : noms (« Eau Rouge »), virages fusionnés ou ajoutés, tant que les tronçons restent contigus de 0 à 1. `--redecouper` le recalcule. `source` dit d'où il vient. Des virages livrés n'y sont gardés qu'une fois contrôlés sur le tracé d'une course où j'ai un tour propre (un tête-à-queue déforme le tracé) ; d'ici là, ils servent tels quels. Une référence calculée sur la vitesse par une version qui ne connaissait pas encore le circuit, et jamais renommée, est refaite une fois avec ses virages livrés ; Oulton Park et le Red Bull Ring, déjà figés (`from_pct`), ne bougent pas.

```json
{"format": "iretro.decoupage", "version": "1.0", "circuit_id": 341, "circuit": "Circuit de Spa-Francorchamps",
 "configuration": "Grand Prix Pits", "longueur_m": 7004.0, "source": "profil de vitesse",
 "depuis_course": "spa_course", "cree_le": "2026-12-19T23:10:02+0100",
 "virages": [{"id": "V1", "nom": "V1", "debut_pct": 0.0, "fin_pct": 0.1537, "apex_pct": 0.0813,
              "vitesse_apex_kmh": 117.5, "vitesse_max_avant_kmh": 269.8}]}
```

**Ajouter un circuit** à `corner_names.json`, sous son `TrackID` : tous ses virages dans l'ordre du tour, même ceux pris à fond, car le contrôle en a besoin.

- `start_pct`, `end_pct` : où la piste tourne, en avancement iRacing, mesuré sur un tracé (`circuit.json` d'une course, `.ibt`, relevé GPS). Sans aucun tracé (Oran Park, circuit détruit), un relevé public cité dans `sources` : le contrôle l'écarte s'il est faux. Rien ne se collecte sur le site d'iRacing (ses conditions l'interdisent).
- `turn` : `R` ou `L` ; absent d'une chicane, qui tourne des deux côtés.
- `id` : seulement pour un virage où une voiture lente comme la GR86 ou la Ray FF1600 freine ou lève. Deux virages enchaînés sans remise des gaz n'en font qu'un, au numéro officiel du plus lent (le premier pour une chicane). Deux lettres si le virage n'a pas de numéro (`IL`, Inner Loop de Watkins Glen).
- `name` : seulement si deux sources donnent le même nom au même virage ; leurs adresses vont dans `sources`.
- `from_pct`, `apex_pct` : pour figer un découpage que des courses utilisent déjà (Oulton Park, Red Bull Ring).

## Conventions

Celles de `course.json` : temps en secondes de session (la même horloge que les vidéos), avancement sur le tour de 0 à 1, chemins relatifs à `iRacingRetro/`, `null` pour une valeur inconnue. Versions : `"format": "iretro.analyse"`, `"version": "majeur.mineur"` (mineur = champs ajoutés ; majeur = changement incompatible, `perf.charger` refuse alors l'ancien fichier, qu'on recalcule avec `--tout`). Après une version mineure, `perf.a_jour` dit qu'un ancien fichier est à refaire : le lot suivant le recalcule. 1.1 : `enchainements`. 1.2 : `iracing`, la version du simulateur qui a produit les données (reprise de `course.json`, voir [format-course.md](format-course.md#version-diracing-et-lecture-tolérante)). 1.4 : un seul tour théorique, celui par secteurs ; un fichier plus ancien est converti à la lecture (version mineure bien que deux champs facultatifs disparaissent : aucune brique ne les lisait, et une 2.0 demanderait de passer toutes les clés en anglais). 1.5 : `periodes_comparees`, quand la piste change en pleine course. Toute modification du format met à jour ce document, son schéma ([schemas/analyse.schema.json](schemas/analyse.schema.json)) et la version dans `iretro/formats/analyse.py` (règles communes : [formats.md](formats.md)). `decoupage.json` ([schéma](schemas/decoupage.schema.json)) notait `"version": 1` (nombre) : il passe à `"1.0"`, lu de la même façon.

**Passage propre** : ni premier tour (départ), ni sortie de piste, ni voie des stands, ni perte de contrôle restée sur la piste (vitesse mini sous la moitié de l'habituelle dans ce virage : tête-à-queue, contact ; depuis la 1.3) **dans ce virage**. Pour mes passages, iRacing fait foi (depuis la 1.6) : ni incident compté par ma télémétrie (sortie de piste, contact, perte de contrôle). Il le compte 0,2 à 0,5 s après la sortie : compté moins de 0,6 s après l'entrée d'un virage, il écarte aussi le passage d'avant ; compté pendant un trou de l'enregistrement, seulement le passage qui contient tout le trou. La surface sous la voiture ne montre que 10 de mes 30 sorties de piste comptées (7 courses) : au Red Bull Ring, l'asphalte au-delà des lignes y passe pour la piste. Les autres pilotes, sans télémétrie, restent jugés sur le replay seul. Une sortie de piste n'écarte que le virage où elle a lieu, pas tout le tour. Seuls les passages propres entrent dans les meilleurs temps, les médianes et la régularité.

**La piste change en pleine course** (depuis la 1.5 ; pluie, piste qui sèche) : mes tours mouillés ne se comparent pas à des tours secs, ni aux miens ni à ceux des autres. Le rythme des autres voitures dit quand elle change (`iretro/track_state.py`, la règle des événements, voir [format-events.md](format-events.md)). Seuls comptent alors les passages faits tout entiers dans les périodes où la piste est dans l'état où j'ai le plus roulé : `periodes_comparees`, en secondes de session, `null` tant que toute la course se compare. C'est vrai des temps par virage de chaque voiture, de `comparaison`, des enchaînements, et de ce qu'en tirent [reference_gap.json](format-reference.md) et [pilotage.json](format-telemetrie.md). `passages` garde tous les miens, propres ou non, et `resume` les tours de toute la course. Mesuré en mouillant par le calcul les 15 courses de Quentin, toutes au sec (pluie à 60 % de la course) : l'écart d'un virage aux autres pilotes se trompait de 0,17 s (0,53 s une fois sur dix) ; il reste 0,07 s (0,19 s), l'effet d'avoir moins de tours.

## Contenu

```json
{
 "format": "iretro.analyse", "version": "1.6", "course": "spa_course",
 "iracing": {"version": "2026.12.16.02", "source": "installation", "build": "Release", "sdk": 2},
 "calcul": {"le": "...", "outil": "69454cb", "course_version": "1.1", "carte": true},
 "decoupage": {"source": "référence du circuit", "reference": "circuits/341/decoupage.json",
               "nb_virages": 7, "longueur_m": 4000.0, "profil_vitesse_kmh": [270.1, ...],
               "virages": [{"id": "V1", "nom": "V1", "debut_pct": 0.0, "fin_pct": 0.1537, "apex_pct": 0.0813,
                            "vitesse_apex_kmh": 117.5, "vitesse_max_avant_kmh": 269.8, "carte": {"x": 63.2, "y": 315.7}}]},
 "pilote": {"car_idx": 3, "nom": "Moi"}, "periodes_comparees": null,
 "resume": {"tours_propres": 6, "meilleur_tour_s": 63.698, "tour_moyen_s": 64.105, "tour_theorique_s": 63.2,
            "gain_theorique_s": 0.498, "regularite_tours_s": 0.289,
            "regularite_virages_s": 0.126, "perte_moyenne_par_tour_s": 1.138},
 "virages": [{"virage": "V1", "passages_propres": 7, "meilleur_s": 10.094, "meilleur_tour_n": 6,
              "median_s": 10.205, "moyen_s": 10.266, "regularite_s": 0.13, "perte_moyenne_s": 0.172,
              "vitesse_min_mediane_kmh": 109.3}],
 "tours": [{"n": 2, "temps_s": 64.415, "propre": true, "virages_s": [10.445, ...], "perte_s": [0.351, ...]}],
 "comparaison": {...},
 "enchainements": {...},
 "passages": [...],
 "voitures": [...]
}
```

- `decoupage` : les virages de cette analyse. `carte` place l'apex sur le tracé de `circuit.json` (absent sans tracé). `profil_vitesse_kmh` : le profil de vitesse médian du tour, une valeur par case de ~10 m (pour un graphique de vitesse).
- `resume` : mes indicateurs. `tour_theorique_s` = celui de `course.json`, mes meilleurs secteurs réunis (seul calcul du tour théorique depuis la 1.4 ; la somme des meilleurs virages, jamais réalisable dans un enchaînement, est retirée). `gain_theorique_s` = meilleur tour moins théorique. `regularite_tours_s` = écart-type de mes tours propres ; `regularite_virages_s` = écart-type moyen de mes passages dans un virage. `perte_moyenne_par_tour_s` = ce que je perds en moyenne par tour face à mes meilleurs passages.
- `periodes_comparees` : `null`, ou `[{"debut_s": 0.0, "fin_s": 605.9}]` quand la piste change (voir « La piste change en pleine course »).
- `virages` : mes statistiques par virage. `perte_moyenne_s` = moyen moins meilleur : là où je suis le moins constant.
- `tours` : chaque tour, avec le temps de chaque virage et `perte_s`, l'écart à mon meilleur passage dans ce virage (de quoi colorer le tracé selon le temps perdu) ; `null` hors des périodes comparées.

### `comparaison` : où je gagne et où je perds face aux autres

```json
{"reference": "pilotes de ma classe, temps médian sur leurs passages propres", "rythme_relatif": 0.9888,
 "points_forts": ["V5"], "points_faibles": ["V3"],
 "virages": [{"virage": "V3", "pilotes_compares": 7, "mon_median_s": 13.467, "peloton_median_s": 12.236,
              "ecart_s": 1.231, "ecart_pct": 10.06, "ecart_a_rythme_egal_s": 1.368, "rang": 8,
              "plus_rapide_que": 0.0, "meilleur_classe_s": 11.795, "meilleur_classe_pilote": "Léo Leader"}]}
```

Pour chaque virage, mon temps médian face à celui des autres pilotes de ma classe (ceux qui ont au moins 2 passages propres dans le virage) :

- `ecart_s`, `ecart_pct` : moi moins le peloton (médiane de leurs médians). Négatif : je suis plus rapide que le peloton dans ce virage.
- `ecart_a_rythme_egal_s` : le même écart, une fois retiré ce qu'explique mon rythme général (`rythme_relatif`, médiane de mes rapports au peloton virage par virage, pour qu'un seul virage raté ne fausse pas les autres). C'est lui qui fait ressortir le virage où je perds alors que je suis dans le rythme ailleurs, et celui où je rattrape tout le monde. `null` quand un seul virage est comparable : son rapport serait mon rythme, et l'écart toujours nul.
- `rang` : ma place dans ce virage (1 = le plus rapide) ; `plus_rapide_que` : part des pilotes comparés que je bats, en %.
- `points_forts`, `points_faibles` : au plus trois virages chacun, triés, dont l'écart à rythme égal dépasse 0,1 s et 2 % du temps du virage (en dessous, c'est du bruit).

### `enchainements` : mes enchaînements de virages (depuis 1.1)

```json
{"longueurs": [2, 3], "critere": "écart aux pilotes de ma classe à rythme égal, en %",
 "meilleur": "V4-V5", "a_travailler": "V2-V3",
 "liste": [{"id": "V4-V5", "virages": ["V4", "V5"], "passages_propres": 6, "meilleur_s": 14.243, "meilleur_tour_n": 5,
            "median_s": 14.31, "somme_meilleurs_s": 14.171, "perte_enchainement_s": 0.072, "pilotes_compares": 7,
            "peloton_median_s": 14.6, "ecart_s": -0.29, "ecart_a_rythme_egal_s": -0.19, "ecart_a_rythme_egal_pct": -1.33,
            "rang": 1, "meilleur_passage": {"tour": 5, "temps_s": 14.243, "debut_s": 330.1, "fin_s": 344.343, "videos": []}}]}
```

Chaque suite de 2 et 3 virages consécutifs (le dernier virage s'enchaîne avec le premier du tour suivant ; pas de suite qui ferait le tour entier). `meilleur_s` est mon meilleur passage **continu** dans la suite, tous les virages propres et d'un seul tenant, et `somme_meilleurs_s` la somme de mes meilleurs passages dans chacun de ces virages, pris dans des tours différents : `perte_enchainement_s` dit ce que me coûte de les enchaîner. Face aux pilotes de ma classe (au moins 2 enchaînements propres), mêmes calculs que pour les virages (`ecart_s`, `ecart_a_rythme_egal_s` avec le même `rythme_relatif`, `rang`), plus l'écart à rythme égal en % du temps, qui permet de comparer des suites de longueurs différentes. `meilleur` : la suite où cet écart est le plus favorable ; sans autres pilotes comparables, celle où la perte d'enchaînement est la plus faible en % (`critere` le dit). `a_travailler` : l'inverse.

### `passages` : chaque passage de ma voiture dans chaque virage

```json
{"id": "V1-T3", "virage": "V1", "tour": 3, "debut_s": 175.329, "fin_s": 185.733, "temps_s": 10.404,
 "vitesse_min_kmh": 107.2, "hors_piste": false, "stand": false, "propre": true,
 "videos": [{"source": "course_entiere", "id": null, "fichier": "courses/spa/course_entiere-hevc.mp4",
             "debut_video_s": 163.329, "fin_video_s": 173.733},
            {"source": "clip", "id": "c01", "fichier": "courses/spa/clips/c01.mp4",
             "debut_video_s": 1.9, "fin_video_s": 12.304}]}
```

C'est ce qui permettra de cliquer sur un virage et de revoir chaque passage : `videos` liste chaque vidéo brute qui contient le passage en entier (segment de la course entière, clip capturé), avec l'instant de début et de fin dans le fichier (`temps de session - video_debut_s`).

### `voitures` : de quoi comparer à n'importe quel pilote

Une entrée par voiture (`moi` vaut `true` pour la mienne) : `meilleur_tour_s`, `regularite_s`, statistiques par virage (`passages_propres`, `meilleur_s`, `median_s`, `regularite_s`) et `tours` : `{"numéro du tour": [temps de chaque virage]}`.

## Limites

Les données gardées du replay n'ont ni pédales ni volant : l'analyse dit **où** je perds du temps et combien, pas pourquoi (freinage, trajectoire). Le pourquoi vient de la télémétrie de ma voiture, quand iRacing l'a enregistrée : voir [format-telemetrie.md](format-telemetrie.md), découpée avec les mêmes virages. La vitesse est déduite de l'avancement échantillonné toutes les ~0,27 s : `vitesse_min_kmh` est une bonne indication, pas une mesure exacte. Le découpage n'a été vérifié que sur des courses synthétiques : à revoir sur la première vraie course (nombre de virages, noms à reporter dans la référence du circuit).
