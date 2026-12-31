# Serveur local de l'appli (`iretro.server`)

L'interface (Electron ou navigateur) ne lit jamais `iRacingRetro/` elle-même : elle demande ses
données au serveur local, qui les lit par `iretro.formats`. Il n'écoute que sur `127.0.0.1`,
n'ouvre aucune fenêtre et ne modifie aucun fichier de lui-même : seules les actions des pages
Analyses et Réglages et l'étoile de Mes moments (les `POST` ci-dessous) écrivent.

```
python -m iretro.server              # http://127.0.0.1:8765 (réglage [appli] port de config.toml)
python -m iretro.server --port 8800 --dossier D:\autre\iRacingRetro
```

En développement, `npm run dev` (dans `app/`) relaie `/api` et `/media` vers ce serveur
(`vite.config.ts`, port lu dans `IRETRO_PORT`, 8765 par défaut). Une fois l'interface construite
(`npm run build`), le serveur la sert aussi : `http://127.0.0.1:8765/`.

## Adresses

| Adresse | Réponse |
|---|---|
| `GET /api/races` | `courses/index.json` tel que lu par `INDEX.read` (format `iretro.index`), liste vide si absent |
| `GET /api/races/<id>` | La vue « Une course » (ci-dessous), compressée en gzip ; 404 si la course n'existe pas, 422 si son `course.json` est d'une version illisible |
| `GET /api/analyses` | La vue « Analyses » (`iretro.analyses-view`, [format-analyses.md](format-analyses.md)) : espace disque, analyse en cours, file d'attente, analyse de chaque nuit, historique |
| `POST /api/analyses/run` | Lance l'analyse de tout ce qui attend, ou d'une course en attente ou abandonnée (`{"id": "<course>", "shutdown": false}`). Windows seulement. Répond une fois le lot démarré (son verrou posé, 10 s d'attente au plus), pour que la vue montre aussitôt la course en cours ; 409 si une analyse tourne déjà, si rien n'attend ou si iRacing est ouvert ; 500 si le lot s'est arrêté sans démarrer |
| `POST /api/analyses/stop` | Demande l'arrêt de l'analyse en cours (`{}`) : le lot interrompt proprement l'étape en cours (iRacing refermé, son et écran remis), remet la course comme avant (elle repart en attente, sans compter d'essai) et s'arrête sans éteindre le PC. 409 si rien ne tourne |
| `POST /api/analyses/reset` | Supprime toutes les données de l'appli (`{"answer": "Hamilton"}` : la réponse tapée dans la fenêtre de confirmation, sans tenir compte de la casse ni des espaces ; 422 sinon). Efface `courses/` (sauf le verdict d'iRacing de chaque course, `iracing_laps.json`), `videos/`, `semaines/`, `circuits/` (découpage en virages et bords, recalculés ; sauf la photo de chaque circuit, qu'il faudrait refilmer), `diagnostics/`, `logs/`, `traces/`, `demo/`, `partage/` et tout `lot/` sauf `analysis_settings.json` ; les courses déjà analysées reviennent dans « À analyser » (entrée neuve dans `lot/etat.json`, celles dont iRacing a encore le replay). **Gardés** : les réglages, mes moments préférés (`favorites.json`), `etat/` (réglages d'origine d'iRacing et du son, à remettre) les copies des replays (`replays/`) et le verdict d'iRacing (`courses/<course>/iracing_laps.json`, que l'appli ne sait pas retélécharger). Ne touche que ces dossiers connus, jamais le reste de la racine. Prend le verrou du lot le temps de la suppression ; ne lance rien. 409 si une analyse tourne ; 500 si un fichier ouvert ailleurs n'a pas pu être supprimé |
| `POST /api/analyses/settings` | Règle l'analyse de chaque nuit (`{"nightly": true, "time": "00:00", "shutdown": false}`), la programme sous Windows, répond la vue à jour |
| `GET /api/settings` | La vue « Réglages » (ci-dessous) |
| `POST /api/settings` | Change un réglage dans `config.toml`, tout de suite (`{"id": "frame_rate", "value": 30}`), et répond la vue à jour. `id` : un de `values` ou de `paths` ; pour un chemin, `null` revient à celui trouvé tout seul. 422 avec la raison si la valeur est refusée, ou pendant une analyse (sauf `video_lead_s`) |
| `POST /api/settings/move/check` | Vérifie un déplacement du dossier des données sans rien changer (`{"folder": "D:\\Courses"}`) : `{"target", "size_gb", "same_disk"}` ; 422 avec la raison (pas assez de place, dossier déjà rempli…) |
| `POST /api/settings/move` | Lance le déplacement (même corps) ; l'avancement se lit dans la vue (`move`). 422 pendant une analyse. Tant qu'il dure, tout autre `POST` répond 409 |
| `POST /api/settings/move/cancel` | Annule la copie en cours (`{}`) : la copie est effacée, l'ancien dossier sert toujours |
| `GET /api/background` | Ce que montre l'icône près de l'horloge (`iretro.background-view` 1.1, [schéma](schemas/background-view.schema.json), `iretro/background_view.py`) : `running` (comme la vue « Analyses »), `waiting`, `can_run`, `last_run` (la dernière analyse finie, ou qui ne fait plus que filmer les plus rapides : ses courses prêtes ou non, et `blocked` si elle n'a pu en traiter aucune). Redemandé toutes les 10 s par la fenêtre Electron, donc léger : pas de mesure du disque, et pendant une course (`sim_open` sans analyse, ou avec une analyse qui attend qu'iRacing se ferme) rien d'autre n'est lu |
| `GET /api/pc-check` | Ce qu'il faut sur le PC pour analyser (`iretro.pc-view` 1.0, [schéma](schemas/pc-view.schema.json), `iretro/pc_view.py`) : `items`, chacun `ok` vrai, faux, ou `null` si Windows n'a pas répondu. `iracing` (simulateur et appli), `telemetry` (`irsdkEnableDisk=1` dans `app.ini`), `screen` (pilote Virtual Display Driver), `sound` (sortie virtuelle installée) et `sound_free` (elle n'est pas celle par défaut de Windows), `graphics` (encodeur du pilote NVIDIA). Vide hors de Windows |
| `POST /api/pc-check/telemetry` | Active l'enregistrement de la télémétrie d'iRacing (`{}`) : une seule valeur d'`app.ini` change. 422 si iRacing ou une analyse tourne (l'un réécrit ce fichier, l'autre remet sa copie d'origine), ou si iRacing n'a pas encore écrit ce réglage |
| `GET /api/weeks` | Mes semaines de course (même circuit, même voiture), la plus récente d'abord : clé, saison et semaine de course (`season_week`, depuis 1.2), circuit, voiture, catégorie, dates, nombre de courses. Schéma [week-list.schema.json](schemas/week-list.schema.json) |
| `GET /api/weeks/<clé>` | La vue « La semaine » (ci-dessous) ; 404 si aucune course n'en fait partie, 422 si un fichier est d'une version illisible |
| `GET /api/moments` | La vue « Mes moments » (ci-dessous) ; 503 si `favorites.json` ne se lit pas |
| `POST /api/remote/stop` | Arrête l'envoi en cours vers la page web, s'il y en a un, et attend qu'il soit sorti (`{}`, répond `{"stopped": bool}`, 20 s au plus) : la fenêtre le demande avant d'installer une mise à jour ([acces-distance.md](acces-distance.md)) |
| `POST /api/moments/favorite` | Pose ou retire l'étoile d'un moment (`{"id": "<course>/e07", "favorite": true}`), répond `{"id", "favorite"}` ; 404 si le moment n'existe plus, 422 sans `favorite` vrai ou faux. Écrit `favorites.json` ([format-favoris.md](format-favoris.md)) |
| `POST /api/moments/share` | Prépare l'extrait d'un moment en H.264, 20 Mo au plus, et met le fichier dans le presse-papiers de Windows (`{"id": "<course>/e07"}`), répond `{"id", "file", "size_bytes"}` une fois prêt ; 404 si le moment n'existe plus, 503 avec la raison sinon. `partage/` ne garde que la dernière copie |
| `GET /media/<chemin>` | Une vidéo (`.mp4`, `.mkv`, `.webm`, `.mov`), ou la photo d'un circuit (sous `circuits/`), chemin relatif à `iRacingRetro/`. Lecture par morceaux (`Range`) : le lecteur avance directement à un instant |
| `GET /…` | L'interface construite (`app/dist/`) |

Les `POST` ne viennent que de l'appli : contenu `application/json`, adresse de la machine elle-même
et origine locale (ou fichier, pour Electron), sinon 403. Le serveur ne lance jamais iRacing lui-même : il démarre
`python -m iretro.lot` (verrou, journal et état du lot du soir).

Une erreur répond `{"error": "…"}` avec son code HTTP. Une panne imprévue (données d'une course
abîmées) répond 500 de la même façon, détail dans le journal du serveur : l'appli dit que les données ne se
lisent pas, et ne croit pas le serveur arrêté.

## Vue « Une course » (`iretro.race-view`)

Calculée par `iretro/race_view.py` à partir de `course.json`, `positions.json.gz`,
`circuit.json` et `analyse.json` (s'il existe), et gardée en mémoire tant qu'aucun fichier de la course ni les bords
d'un circuit ne changent. Schéma :
[race-view.schema.json](schemas/race-view.schema.json) ; l'appli en a les types
(`RaceViewDoc`, généré par `npm run gen:types`). Version **3.10** (3.10 : `driving.laps[].video` ; 3.9 : `videos.time_jumps` ; 3.8 : `driving` ; 3.7 : `laps[].stance`, `winner.laps[].stance`, `position`, `places` et `pit` ; 3.6 : `weather.sky` ; 3.5 : `reference.corners[].speed` et `me.phases` ; 3.4 : `timeline.ahead_position` et `behind_position` ; 3.3 : `reference` ; 3.2 : `field.my_theoretical_lap_s` ; 3.1 : `videos.highlights`, `moments[].play_from_s` ; 3.0 : `corners[].gap_s` à rythme égal, comme La semaine ; `level`, `level_median_s` et `level_drivers` retirés ; 2.1 : `weather` ; 1.1 : bas de la page, `level`, `corners`, `field`, `winner`, contexte des tours et virage des erreurs ; 2.0 : `moments` lus dans `events.json`, tous les événements, `kind` en anglais à la place de `type`, `part_of`, `counted`, `my_reaction`, `time_lost_s`) ; même règle que les formats :
mineure = champ ajouté, majeure = changement incompatible.

Rien n'y est mis en forme : pas de texte, pas de couleur. L'appli écrit les libellés en français.
Tous les temps sont en secondes de session, l'horloge de `course.json` et des vidéos.

| Champ | Contenu |
|---|---|
| `track`, `track_config`, `car`, `date`, `starters`, `sof`, `incidents`, `grid`, `finish`, `laps_total` | En-tête de la page (`finish` : place à l'arrivée, pénalités comprises, `resultat.arrivee` de `course.json` ; `finish_on_track` : place en passant la ligne, avant les pénalités, null si le replay finit avant ; `laps_total` : les tours du vainqueur, ou mon dernier tour, même inachevé, si je quitte la course avant le drapeau à damier ; `incidents` : à défaut des résultats d'iRacing, le compteur de ma télémétrie à la fin de ma course, abandon compris, null sans elle) |
| `race` | `start_s` (départ), `checkered_s` (damier, null si je quitte la course avant), `end_s` (fin de ce qui est montré : damier, fin de ma course ou dernier moment, plus 5 s) |
| `me`, `drivers` | Ma voiture (`car_idx`) et le nom de chaque pilote |
| `laps` | Mes tours : temps (chrono officiel s'il existe), secteurs, position au passage de la ligne, `places` gagnées (positif) ou perdues sur le tour (tour 1 : par rapport à la grille), `clean` : **tour propre**, jugé une seule fois côté Python (`course_data.is_clean_lap`, `propre` de `course.json`) et que l'appli ne recalcule pas (le tour à l'air libre est une autre notion), `best` et `best_sectors` (sur les tours propres, comme le tour théorique) |
| `moments` | Tous les événements de ma course (`events.json`, pas seulement ceux du résumé), sauf l'attaque et la défense probables (dans `laps[].contested`), le côte à côte et l'incident d'une voiture proche sans réaction de ma part. `kind` : le type d'`events.json` ; instants, tour, adversaire. `part_of` : le moment dont celui-ci est la conséquence (une place perdue pendant mon incident, une voiture passée pendant l'incident que j'évite) : la page le montre dans sa cause, jamais seul. `position_before` / `position_after` d'une cause couvrent ses conséquences. `counted`, `my_reaction` : comme dans `events.json` (une place gagnée sans réaction sur une voiture en perdition a `counted: false` et `my_reaction: none`). `time_lost_s` : temps perdu dans une de mes fautes. `clip` : le clip du résumé qui le montre, ou `null` |
| `map` | `{"points": [[avancement, x, y], …], "sectors": [début de chaque secteur, en avancement]}` de `circuit.json` et `course.json`, ou `null` si le tracé n'a pas pu être reconstitué |
| `timeline` | Une fois par seconde depuis 10 s avant le départ : ma position (jusqu'au feu vert, celle de la grille ; une place tenue moins de 3 s ne se montre pas, mes voisins et leurs écarts attendent avec elle), mon tour, la voiture juste devant et juste derrière avec leur vraie place et l'écart au chrono (même calcul que l'overlay de la détection ; une voiture arrivée garde sa place et son écart sur la ligne ; une voiture qui a quitté la course garde la sienne jusqu'à ce qu'on la dépasse), et l'avancement de chaque voiture sur le tour pour la carte |
| `videos.full` | La course entière, en un ou plusieurs segments. C'est elle que lit l'appli, avec l'overlay dessiné par-dessus : les vidéos restent sans overlay incrusté |
| `videos.time_jumps` | Seulement quand le jeu s'est figé pendant la course : la vidéo passe de `from_s` à `to_s` d'une image à la suivante ([les trous du replay](format-course-entiere.md#les-trous-du-replay)) |
| `videos.highlights` | Ce que « uniquement les moments forts » enchaîne dans la course entière : des passages (`start_s` à `end_s`), dans l'ordre et sans chevauchement (`race_view.highlights`). Un contact y commence au début du moment filmé, avant le choc |
| `videos.summary` | Les clips bruts de la course, dans l'ordre, chacun avec le temps de session de sa première image (`video_start_s`) et la partie à montrer (`start_s` à `end_s`). L'appli ne les lit que pour une course sans vidéo entière |
| `laps[].pressing`, `pressed` | Vocabulaire de la course : je mets la pression (voiture devant à moins de 1 s), je suis sous pression (derrière), pendant au moins la moitié du tour ; la part exacte dans `pressing_share`, `pressed_share`. Lu dans `events.json` (`laps`) ; `null` et `false` sans ce fichier |
| `laps[].contested` | Attaque ou défense probable : virage où je perds au moins 0,1 s sur mon temps médian avec une voiture à moins de 0,5 s devant (`close_car: ahead`, attaque) ou derrière (`behind`, défense), et ce qu'il coûte. Un virage qui chevauche une erreur ou un incident évité n'en est pas. Ce sont les événements `attack` / `defense` de `events.json` ; vide sans ce fichier |
| `laps[].stance` | Le tour en un mot, jugé une seule fois ici (`race_view.stance`). `attack` ou `defense` : une place s'est jouée, par un dépassement fait ou subi qui compte (`counted`) ou un échange à la sortie des stands, sinon par une attaque ou une défense probable ; les deux dans le même tour, la place gagnée ou perdue pendant ce tour (`places`) décide, sinon le dernier dépassement. Sinon `pressing` ou `pressed`, la pression seule. `null` à l'air libre. Pour le vainqueur (`winner.laps[]`), dont les dépassements ne sont pas détectés : une place gagnée avec une voiture devant à moins de 1 s, ou perdue avec une voiture derrière, sans arrêt au stand de l'une ni de l'autre |
| `corners` | Les virages de `analyse.json` (vide sans analyse) : mon temps médian et `gap_s`, mon écart aux pilotes de mon niveau à rythme égal (`ecart_a_rythme_egal_s` : toute ma classe ramenée à mon rythme, le même calcul que La semaine ; positif : plus lent) |
| `field` | Meilleur tour de la course (ma classe, tours propres), rang du mien, mon tour moyen, `my_theoretical_lap_s` (mon tour théorique : mes meilleurs secteurs réunis ; `null` s'ils viennent tous du même tour), `won` (j'ai gagné dans ma classe ; `null` si le classement est inconnu, comme dans une course quittée avant que quelqu'un l'ait finie) |
| `weather` | Météo de la course (`iretro/weather.py`), ou `null` : `air_c` et `track_c` (moyennes pendant la course ; la température de piste annoncée au chargement n'est jamais reprise), `wind_kmh`, `wind_from_deg` (d'où vient le vent, depuis le nord) et `rain_pct`, moyens pendant la course eux aussi ; l'annonce de la session ne sert que si le replay ne les donne pas |
| `winner` | Le vainqueur de ma classe (`null` si c'est moi ou si le classement est inconnu) : tour moyen, et chaque tour avec sa place à la fin du tour, les places gagnées ou perdues, l'arrêt au stand, et le même contexte que les miens (`stance`, pression) |
| `reference` | Moi face au pilote plus rapide choisi par `reference_gap.json` ([format-reference.md](format-reference.md)) : son nom, `gap_s` (écart de nos meilleurs tours), `my_lap` (mon meilleur tour, celui dont on montre la vidéo) et, par virage, ce que j'y perds d'habitude (`loss_s`, toujours `entry_loss_s` + `exit_loss_s`), le début de freinage et les vitesses des deux, dont la courbe (`speed`), et mes gestes d'après ma télémétrie (`me.phases`, `null` sans elle). `null` sans pilote plus rapide, ou tant que la comparaison d'une ancienne course n'est pas recalculée Plus affiché par l'appli depuis la 3.9 : la comparaison se fait dans `driving` |
| `driving` | Mon meilleur tour vu de près ([format-tour.md](format-tour.md)) : `laps[0]` est le mien, avec toutes mes données, ou lu dans le replay si la course n'a pas de télémétrie ; les suivants viennent du replay (`seen_laps.json`), pour comparer. Chaque technique y porte son nom affiché. `video` : le film du tour (`path`, `start_s` et `end_s` en secondes de session), `null` s'il n'est pas sur le disque, et pour le mien, qui est dans `videos.full`. `edges` : les bords du circuit, `null` tant qu'ils ne sont pas connus. `photo` : les images du circuit vu d'au-dessus et leur place, `null` s'il n'a pas été photographié. `null` si mon tour n'est ni dans l'un ni dans l'autre. Un tour, des bords ou une photo calculés autour d'un autre point du circuit (iRacing peut le déplacer) ne sont pas servis |

Une vidéo absente du disque n'est pas listée.

## Vue « Réglages » (`iretro.settings-view`)

Calculée par `iretro/settings_view.py` à partir de `config.toml`. Schéma :
[settings-view.schema.json](schemas/settings-view.schema.json), version **2.0** (2.0 : plus de `sound`, le son du filmage ne va jamais dans les enceintes).

| Champ | Contenu |
|---|---|
| `values` | `frame_rate`, `max_tries`, `max_race_hours`, `max_wait_hours`, `min_free_gb`, `video_lead_s` (La semaine : la vidéo démarre ce temps avant l'instant fort de l'événement cliqué, ou l'entrée du virage pour un passage ; le moment et le résumé de la semaine, déjà cadrés, se jouent tels quels) |
| `paths` | Dossiers et programmes : `path` utilisé (`null` si introuvable), `exists`, `custom` (choisi par l'utilisateur), `locked` (imposé par une variable `IRETRO_*`) |
| `data` | Le dossier des données ; `locked` quand le serveur en sert un autre que celui des réglages (`--dossier`) |
| `move`, `move_error` | Le déplacement en cours (`phase` : `copy`, `check`, `finish` ; `progress` ; `can_cancel`), et pourquoi le dernier n'a pas abouti |
| `analysis_running` | Une analyse tourne : seul `video_lead_s` se change |

### Déplacer le dossier des données

`iretro/data_move.py`. Les données vont toujours dans un `iRacingRetro` à elles, créé dans le dossier
choisi. Même disque : un renommage. Autre disque : place vérifiée (1 Go de marge), copie, relecture de
chaque fichier copié (empreinte), changement du réglage `[dossiers] sorties`, puis seulement suppression
de l'ancien dossier. Le verrou du lot est tenu pendant ce temps : aucune analyse ne démarre.

Coupé en route (appli fermée, courant), le serveur ou le lot termine ou annule au démarrage suivant, d'après la
note `deplacement.json` posée à côté de `config.toml` ; `tests/test_data_move.py` coupe le processus à
chaque opération sur les fichiers. Un second serveur lancé pendant une copie n'y touche pas : le
processus qui déplace tient un verrou du système (`deplacement.verrou`). Seul instant où le réglage peut désigner un dossier absent : sur le
même disque, entre le renommage et l'écriture du réglage ; les données sont alors entières dans le
nouveau dossier et le serveur corrige le réglage à son démarrage.

Sous Windows, un fichier ouvert empêche de renommer son dossier : le serveur ferme son journal le temps
du déplacement. Lancée par `lancer-appli.bat`, l'appli garde d'autres journaux ouverts dans ce dossier :
le déplacement sur le même disque y est refusé avec un message clair, rien ne change.

## Vue « La semaine » (`iretro.week-view`)

Calculée par `iretro/week_view.py` : le bilan de la semaine (`week`, au format de `semaine.json`,
[format-semaine.md](format-semaine.md)) et le tracé du circuit (`map.points`, comme `map` de la vue
d'une course ; `null` sans tracé), et la météo de chaque course (`weather`, par identifiant, comme dans la vue d'une course), et mes places dans chaque course (`places` : au rythme et à l'arrivée, `iretro/pace.py`). Si `semaine.json` manque ou n'est plus à jour (une course de plus,
une nouvelle analyse), le bilan est recalculé en mémoire : le serveur n'écrit rien. Schéma :
[week-view.schema.json](schemas/week-view.schema.json), version **1.4** (1.1 : `weather` ; 1.2 : version commune avec la liste des semaines ; 1.3 : `places` ; 1.4 : `weather.<course>.sky`). Les vidéos citées par le
bilan (`videos`, `video`) se lisent par `/media/<fichier>` à partir de `debut_video_s`.

## Vue « Mes moments » (`iretro.moments-view`)

Calculée par `iretro/moments_view.py` : mes plus belles actions de toutes les courses, la course la plus
récente d'abord, chacune dans l'ordre du temps. Schéma : [moments-view.schema.json](schemas/moments-view.schema.json), version **1.3** (1.1 : `season_week`, comme dans [index.json](format-course.md#indexjson) ; 1.2 : `image`, une image du moment, seulement sur la page web ; 1.3 : `video.peak_s`). Rien n'y est
détecté : elle choisit parmi les événements d'`events.json` ([format-events.md](format-events.md)).

| `type` | Gardé |
|---|---|
| `overtake` | Un dépassement qui compte (`counted`), sauf si le même pilote me repasse avant la fin de l'extrait (c'est alors leur bataille) ou s'il a lieu pendant l'extrait d'un départ montré |
| `avoidance` | Un incident évité, ou une voiture en perdition passée en évitant son incident, sans faute de ma part à ce moment-là (mordre l'herbe en gagnant la place n'en est pas une) ; un seul par accident ; `peak_s` : juste avant que je la passe, sinon quand j'arrive à sa hauteur |
| `battle` | Une bataille avec un côte à côte, une place échangée ou mon attaque dans le dernier tour (un pilote resté derrière moi n'est jamais à l'image), sans faute de ma part dans l'extrait ; pas celle qui finit par mon dépassement (ou dont l'extrait le montre), dite avec lui. Deux batailles face au même pilote à moins de 10 s n'en font qu'une. Montrée à son plus long côte à côte, sinon autour de son instant fort |
| `start` | Un départ qui me fait gagner des places |
| `finish` | Une arrivée serrée |

`start_s`, `end_s` et `video` : l'extrait que l'appli passe en boucle, tel quel (`clip_window`). L'action y arrive
vite : un dépassement, 4 s avant que je passe, ou 3 s avant le côte à côte qui y mène (8 s au plus) ; une bataille,
de 3 s avant son côte à côte à 3 s après, ou à 4 s après ma place gagnée si elle suit dans les 8 s, sinon 6 s avant son instant fort ; un incident évité, 3 s avant l'ennui de
l'autre voiture, ou 5 s avant que je la passe si son ennui n'est pas daté ; une arrivée, 5 s avant la ligne ; un
départ, de 2 s avant les feux à 4 s après la dernière place gagnée dans les 25 s (25 s si aucune n'est relevée). Fin
des autres : 4 s après l'instant fort.

Deux voitures passées d'un coup (même seconde, mêmes places avant et après) : une seule action. Jamais mes erreurs, sorties de piste ni incidents : un extrait s'arrête avant ma faute qui suit. Un moment qu'aucune vidéo du disque ne montre n'est pas listé.

`highlight` : le petit plus, un seul, dans cet ordre : dernier tour ; au moins 2 places d'un coup ; au moins
3 s côte à côte ; au moins 2 tours de bataille ; au moins 300 d'iRating de plus que moi. À l'arrivée : l'écart.
`null` si rien ne sort du lot.
