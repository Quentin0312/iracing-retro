# Bilan de la semaine (`semaine.json`)

Module : `iretro/semaine/`. Brique indépendante, sans interface : elle agrège les courses d'une même semaine de course (même circuit, même voiture) à partir de leurs `course.json` ([format-course.md](format-course.md)) et `analyse.json` ([format-analyse.md](format-analyse.md)), et écrit `iRacingRetro/semaines/<clé>/semaine.json`. Ce sont les données de la page « La semaine » de l'appli. Elle ne dépend ni d'iRacing ni des positions brutes, seulement de la bibliothèque standard de Python : elle tourne sous Windows et Linux.

```
python -m iretro.semaine                         liste des semaines et de leurs courses
python -m iretro.semaine --derniere              semaine de la course la plus récente
python -m iretro.semaine <clé>                   une semaine
python -m iretro.semaine --tout                  toutes les semaines
python -m iretro.semaine --tout --analyser       ... en lançant d'abord iretro.perf là où l'analyse manque ou a vieilli
python -m iretro.semaine.synthetique [RACINE]    semaine synthétique (3 courses) pour essayer sans iRacing
```

`--racine DIR` lit un autre dossier `iRacingRetro/` (une copie, par exemple). Depuis Python (l'appli) : `semaine.lister(racine)`, `semaine.calculer(racine, clé)` (calcule et écrit), `semaine.charger(racine, clé)` (relit), `semaine.a_jour(racine, clé)`, `semaine.cle_de(dossier_course)`.

## Organisation du code

| Fichier | Rôle |
|---|---|
| `donnees.py` | Seule porte d'entrée vers les fichiers des autres briques (`course.json`, `analyse.json`, `circuit.json`, référence des virages). Regroupement des courses par semaine. |
| `virages.py`, `evolution.py`, `evenements.py`, `moments.py`, `faits.py` | Fonctions pures, un module par sujet : carte des virages, passages, comparaison et enchaînements ; course après course ; dépassements et fautes ; action de la semaine et montage ; faits en phrases. |
| `videos.py`, `valeurs.py` | Où revoir un moment ou un tour ; petites lectures communes. |
| `document.py` | `bilan` : assemble semaine.json. |
| `__init__.py`, `__main__.py` | Interface Python et ligne de commande. |
| `synthetique.py` | Semaine synthétique : 3 courses où je progresse, V3 faible, V5 fort. |

La progression virage par virage et les enchaînements sont calculés par le moteur d'analyse (`iretro.perf`, voir [format-analyse.md](format-analyse.md)) ; la semaine les reprend.

## Semaine et clé

Une semaine = les courses de même `cles.week_end` (saison-semaine iRacing) et même `cles.combo` (circuit-voiture). Clé : `<saison>-<semaine>_<circuit>-<voiture>`, par ex. `6678-0_180-163`. Une course sans saison (hors série) va dans la semaine d'iRacing de sa date, du mardi au lundi, nommée par la semaine ISO de son mardi : `2026-W51_180-163`.

**Une course, un seul décompte.** iRacing numérote chaque session (`session.subsession_id`) : deux dossiers de la même course se reconnaissent (`iretro.same_race`). Une course rejointe après une coupure tient dans deux replays : les passages, dépassements, fautes et moments des deux comptent, mais elle n'a qu'une ligne dans `evolution`, `progression`, `nb_courses` et les faits, avec les tours et les vidéos des deux, la grille du premier et l'arrivée du dernier, dont elle porte l'identifiant et l'analyse (`course_data.join_parts`). Un tour que deux replays montrent n'est compté qu'une fois, avec ses passages et ses événements : celui du replay le plus complet, à égalité de celui qui est filmé, puis de celui qui va le plus loin. Un replay qui n'apprend rien de plus (course enregistrée et analysée deux fois) n'entre pas dans la semaine.

**Virages communs.** Les virages doivent être les mêmes dans toutes les courses : ceux de la référence du circuit (`circuits/<id>/decoupage.json`), sinon de l'analyse la plus récente. Une course analysée avec un autre découpage, ou pas analysée, reste dans l'évolution, les faits et les moments, mais pas dans les blocs par virage ; `avertissements` le dit (recalculer avec `python -m iretro.perf --tout`, ou `--analyser`). Il signale aussi une course sans événements lisibles : ses dépassements et mes fautes manquent aux totaux.

## Principes

- Chaque chiffre vient avec son contexte (nombre de passages, de courses, de pilotes comparés, conditions).
- Les incidents ne sont qu'un contexte (évolution, course la plus propre), jamais une métrique suivie.
- Rien ne dépend de l'iRating. `sof_estime` n'est recopié que comme contexte (niveau du plateau).
- Seuls les passages propres (ni premier tour, ni sortie de piste, ni stand dans ce virage) entrent dans les statistiques ; les autres restent listés pour être revus, sauf un passage par les stands, dont le temps est celui de l'arrêt.
- Temps en secondes de session, chemins relatifs à `iRacingRetro/`, `null` pour une valeur inconnue. Chaque vidéo citée est une vidéo brute, avec l'instant dans le fichier (`debut_video_s`, `fin_video_s`, et `peak_video_s` : l'instant fort d'un moment).

## Versions

`"format": "iretro.semaine"`, `"version": "majeur.mineur"` comme les autres fichiers (mineur : champs ajoutés ; majeur : `semaine.charger` refuse l'ancien fichier, à recalculer avec `--tout`). Toute modification met à jour ce document, son schéma ([schemas/semaine.schema.json](schemas/semaine.schema.json)) et la version dans `iretro/formats/semaine.py` (règles communes : [formats.md](formats.md)). Le fichier se recalcule à volonté à partir des courses : il n'est qu'un cache ; un fichier écrit dans une version plus ancienne est recalculé par l'appli (`semaine.a_jour`).

Historique : 1.0, première version ; 1.1, `mistakes` (mes erreurs, sorties de piste et incidents sur la carte) et, sur chaque dépassement, `tags` et `avoided_incident` (null dans un fichier 1.0) ; 2.0, dépassements et fautes lus dans `events.json` (étape 3 de la centralisation des événements) : types et étiquettes d'`events.json`, `kind` à la place de `type` dans `mistakes`, `part_of`, `counted` et `my_reaction` sur chaque dépassement, `part_of` sur chaque faute, `kind` sur les moments du montage ; les totaux ne comptent que les dépassements qui comptent. 2.1, `best_lap_n` et `best_lap_videos` sur chaque course de `evolution`, `full_duration_s` sur les moments. 2.2, `peak_video_s` sur les vidéos d'un moment, d'un dépassement et d'une faute. 2.3, un passage par les stands n'est plus dans `passages`, et `contexte.piste_c` est la seule moyenne mesurée (mêmes champs ; la version fait recalculer les anciens fichiers). 3.0, les moments (`action_de_la_semaine`, `montage`) sont mes belles actions, classées par `places_won` puis `side_by_side_s` ; `type` prend les noms de `iretro.actions` ; plus de `score`, `label`, `description`, `full_duration_s` ni `max_par_type`. 3.1, un duel qui tourne mal juste après l'extrait n'est plus un moment, et une place prise en moins d'une seconde côte à côte ne compte plus (mêmes champs ; la version fait recalculer les anciens fichiers). 3.2, une course gardée dans deux replays n'est comptée qu'une fois (mêmes champs, même raison). Une 2.x n'est plus lue : elle se recalcule.

## Contenu

```json
{"format": "iretro.semaine", "version": "3.2", "cle": "6678-0_180-163",
 "calcul": {"le": "...", "outil": "abc1234", "courses": [{"id": "...", "date": "...", "analyse": true, "virages": true}]},
 "semaine": {"saison_id": 6678, "semaine": 0, "serie_id": 520, "categorie": "Formula",
             "circuit": {"id": 180, "nom_affiche": "Oulton Park Circuit", "configuration": "International", "longueur_m": 4286.5},
             "voiture": {"id": 163, "nom": "Ray Formula 1600", "classe": ""}, "du": "...", "au": "...", "nb_courses": 1},
 "avertissements": [],
 "carte": {...}, "passages": {...}, "comparaison": {...}, "evolution": {...}, "progression": {...},
 "enchainements": {...}, "depassements": {...}, "mistakes": {...}, "faits": [...], "action_de_la_semaine": {...}, "montage": {...}}
```

### `carte` : la carte des virages colorés

`trace` : le tracé à dessiner (`courses/<course>/circuit.json` le plus récent, `null` sans tracé) ; `decoupage` : la référence des virages. `virages` : un par virage, avec son tronçon (`debut_pct`, `fin_pct`, `apex_pct`), sa place sur la carte (`carte`) et mes chiffres de la semaine sur mes passages propres : `passages_propres`, `meilleur_s`, `median_s`, `regularite_s` (écart-type), `vitesse_min_mediane_kmh`, `perte_moyenne_s` (moyen moins meilleur de la semaine : ma régularité), `ecart_a_rythme_egal_s` (face aux pilotes de ma classe, médiane des courses), `meilleur_passage`, `pire_passage`.

**Couleur.** `perte_par_tour_s` = `perte_moyenne_s` + `ecart_a_rythme_egal_s` s'il est positif : ce que je perds par tour dans ce virage, par irrégularité et par manque de vitesse face aux autres. `intensite` = cette perte rapportée à celle du pire virage (0 à 1). `couleur` : `vert` sous 0,1 s ou sous 0,3 d'intensité, `rouge` à partir de 0,6, `orange` entre les deux.

### `passages` : tous mes passages d'un virage, du meilleur au pire

`{"V3": [...]}` : les passages propres triés par temps, puis les autres. Chacun : `id` (`<course>/<virage>-T<tour>`), `course`, `date`, `tour`, `temps_s`, `ecart_meilleur_s` (au meilleur de la semaine ; négatif si le passage est plus rapide mais pas propre, et l'appli n'écrit rien), `rang` (`null` si pas propre), `vitesse_min_kmh`, `propre`, `hors_piste`, `stand`, `debut_s`, `fin_s`, `videos` (comme dans `analyse.json`). Le meilleur et le pire côte à côte : `carte.virages[].meilleur_passage` et `pire_passage`.

### `comparaison` : moi face aux autres dans chaque virage

Par virage : `courses` comparées, médianes des écarts de chaque course (`ecart_s`, `ecart_a_rythme_egal_s`, `peloton_median_s`), `plus_rapide_que` (moyenne, en %), le meilleur de ma classe sur la semaine (`meilleur_semaine_s`, `_pilote`, `_course`) et le détail `par_course` (`ecart_s`, `ecart_a_rythme_egal_s`, `rang`, `pilotes_compares`). `points_forts`, `points_faibles` : au plus 3 virages, mêmes seuils que l'analyse d'une course (0,1 s et 2 % du temps du virage).

### `evolution` : course après course

`courses` : une ligne par course, dans l'ordre : `grille`, `arrivee`, `tours_propres`, `meilleur_tour_s`, `best_lap_n` et `best_lap_videos` (le tour de `meilleur_tour_s`, du début à la fin, et les vidéos qui le montrent en entier ; liste vide sans vidéo), `tour_moyen_s`, `regularite_s` (et `_pct` du tour moyen), `tour_theorique_s`, `gain_theorique_s`, `ecart_meilleur_tour_s`/`_pct`, `ecart_tour_moyen_s`/`_pct`, et `contexte` : `meilleur_tour_course_s`, `partants`, `sof_estime`, `piste_c` (moyenne mesurée pendant la course, `null` sans mesure : jamais la valeur annoncée au chargement), `air_c` (moyenne, à défaut la valeur annoncée), `mes_incidents`, `incidents_autres`. `tendance` : meilleur tour de la première course et de la semaine, `gain_s`, écart au meilleur et régularité de la première et de la dernière course.

### `progression` : mes temps d'une course à l'autre

Calculée par `iretro.perf.progression` sur les courses aux virages communs. Pour le tour (`tour`, `tour_theorique`), chaque virage (`virages`) et chaque enchaînement (`enchainements`) : `par_course` (`median_s`, `meilleur_s`), `gain_s` (médian de la première course moins médian de la dernière : positif = je progresse), `tendance_s_par_course` (pente des médians), `sens` (`progres`, `recul`, `stable` sous 0,05 s). `plus_grand_progres`, `plus_grand_recul` : le virage concerné, ou `null`.

### `enchainements` : mon meilleur enchaînement de virages

Suites de 2 et 3 virages consécutifs (le dernier virage s'enchaîne avec le premier du tour suivant), calculées course par course par `iretro.perf`. Par suite : `meilleur_s` (mon meilleur passage **continu** de la semaine, d'un seul tenant), `meilleur_course`, `meilleur_tour_n`, `meilleur_passage` (avec ses `videos`), `median_s` (médiane des courses), `somme_meilleurs_s` (mes meilleurs passages de la semaine dans ces virages, mis bout à bout, pris sur les mêmes tours), `perte_enchainement_s` (ce que coûte de les enchaîner), `ecart_a_rythme_egal_s`/`_pct` (face aux autres, médiane des courses). `meilleur` : la suite où je suis le plus fort face aux autres, en % du temps (pour comparer des suites de longueurs différentes) ; sans comparaison possible, celle que j'enchaîne le mieux (`critere` le dit). `a_travailler` : l'inverse.

### `depassements` : zones de dépassement

`liste` : chaque dépassement fait (`gagne: true`) ou subi de la semaine, d'après les événements de chaque course (`overtake` et `overtaken` d'[events.json](format-events.md), seule source : le bilan ne détecte rien). Chacun est placé là où était ma voiture à son instant fort : `virage`, `pct` (avancement sur le tour), `carte` (x, y sur le tracé de la course, sinon sur celui de la semaine), avec `tour`, `adversaire`, `position_avant` et `position_apres`, `score`, `retenu` (dans le résumé de la course), `videos`. Ce qu'en dit la brique des événements est gardé : `tags` (ses étiquettes : `during_my_incident`, `opponent_in_trouble`…), `part_of` (l'id de l'événement dont il est la conséquence : mon incident, l'incident que j'évite ; l'appli le montre dans sa cause), `counted` (compte-t-il comme un dépassement), `my_reaction`, et `avoided_incident` (je double une voiture dont j'ai évité l'incident, c'est-à-dire une esquive). `gagnes`, `perdus` et `virages` (par virage) ne comptent que les dépassements qui comptent (`counted` pas faux). `non_places` : ceux qu'on n'a pas pu placer (course sans analyse).

### `mistakes` : mes erreurs, sorties de piste et incidents

`list` : chacune de mes fautes de la semaine (`mistake`, `off_track` ou `incident` d'[events.json](format-events.md), vocabulaire de la spec de l'appli), avec les champs de l'événement (`kind`, `lap`, `start_s`, `end_s`, `peak_s` : l'instant où je perds le contrôle, `opponent`, `tags`, `position_before` et `position_after`, qui couvrent les places perdues pendant la faute), `part_of` (la faute dont elle est la conséquence, comme un incident qui suit un choc avec dégâts : montrée dans sa cause), `race`, `date`, `time_lost_s`, `videos`, et sa place sur la carte au même titre qu'un dépassement : `corner`, `progress` (avancement sur le tour), `map` (x, y). Clés en anglais (nouveau bloc, règle de [formats.md](formats.md)).

### `faits` : les faits de la semaine

Une liste de `{"id", "titre", "texte", "valeurs", "contexte"?, "videos"?}` : la phrase toute faite et les valeurs dont elle est tirée, pour que l'appli puisse la reformuler. Selon les données : `volume` (« 47 tours, 186 km en 4 courses »), `meilleur_tour`, `progression`, `course_la_plus_propre` (incidents puis sorties de piste ; à partir de 2 courses), `pire_virage`, `meilleur_virage`, `meilleur_enchainement`, `virage_en_progres`, `places` (dépassements réussis et subis, places gagnées), `action_de_la_semaine`.

### `action_de_la_semaine`

Mon plus beau moment de la semaine, parmi mes belles actions qu'une vidéo montre (dépassement, bataille, départ, arrivée serrée, incident évité : `iretro/actions.py`, les mêmes que la page « Mes moments »). Ce qui les classe (`actions.rank`, demande de Quentin du 23/12) :

1. `places_won` : les places gagnées dans l'extrait, moins celles que j'y perds, même reprises (jamais négatif pour un départ). Une place est gagnée si le dépassement compte (`counted`), si j'ai été côte à côte avec cette voiture au moins 1 s dans les 15 s d'avant, et si elle ne me repasse pas avant un tour complet, l'arrivée ou mon arrêt au stand. Sans côte à côte, ou presque, la voiture avait calé, s'était élargie ou arrêtée : la place est donnée (vérifié sur les vidéos de six dépassements de ce genre).
2. `side_by_side_s` : le temps côte à côte avec les voitures passées, ou avec l'adversaire de l'action.
3. À égalité, le plus récent.

Un duel sans place gardée n'est pas un moment de la semaine s'il tourne mal dans les 20 s qui suivent l'extrait : ma faute, ou l'adversaire qui me repasse (`ends_well`).

Des dépassements qui s'enchaînent en 25 s sans faute de ma part forment un seul extrait et comptent ensemble (une remontée). Le `score` d'events.json n'entre pas en jeu : il sert au montage d'une course, et donnait la première place à la bataille la plus longue, même perdue. Même forme qu'un moment du montage.

### `montage` : les moments du montage de la semaine

`moments`, dans l'ordre où les monter (par course puis par instant) : `id`, `course`, `date`, `moment` (l'id de l'événement), `type` (`start`, `overtake`, `battle`, `avoidance`, `finish`), `kind` (type de l'événement d'`events.json`, pour le libellé), `tour`, `tags`, `adversaire`, `places_won`, `side_by_side_s`, `debut_s`, `fin_s`, `duree_s` (l'extrait : celui de « Mes moments », plus long autour d'un côte à côte, `story_window` : il part 7 s avant, 12 s au plus avant que je passe, dans le virage où l'action se prépare, et finit 6 s après, 10 s au plus après que je passe, la voiture rangée derrière moi ; si la corde d'un virage suit à moins de 3 s, il va jusqu'à sa sortie, 1,5 s après la corde), `pic_s`, `video` (la vidéo brute à couper : clip d'abord, sinon course entière), `ordre`, `action_de_la_semaine`. Règles (`regles`) : les plus beaux d'abord, dans l'ordre ci-dessus ; au plus 10 moments et 180 s, 3 par course, pas deux moments qui se chevauchent, aucun qui me coûte une place, aucun duel ni départ sans place gardée de moins de 5 s côte à côte : le résumé est plus court plutôt que rempli. Mes erreurs, sorties de piste et dépassements subis n'y sont pas : ils sont dans les pages d'analyse. Si aucune vidéo ne couvre l'extrait en entier, il est réduit à ce qu'une vidéo montre autour de l'instant fort (8 s avant, 4 s après). Les moments qu'aucune vidéo ne montre sont écartés (`non_filmes`). La vidéo se fait à la demande (`iretro.plan_semaine`, [format-montage.md](format-montage.md)).

## Limites

Un virage n'a que son numéro tant que son vrai nom n'est pas vérifié ([format-analyse.md](format-analyse.md#découpage-en-virages)). La qualité des blocs par virage dépend du découpage de l'analyse (vérifié jusqu'ici sur des courses synthétiques et une seule vraie course). Une semaine d'une seule course n'a ni progression ni course la plus propre.
