# Serveur local de l'appli (`iretro.server`)

L'interface (Electron ou navigateur) ne lit jamais `iRacingRetro/` elle-même : elle demande ses
données au serveur local, qui les lit par `iretro.formats`. Il n'écoute que sur `127.0.0.1`,
n'ouvre aucune fenêtre et ne modifie aucun fichier.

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
| `POST /api/analyses/run` | Lance l'analyse de tout ce qui attend, ou d'une course (`{"id": "<course>", "shutdown": false}`). Windows seulement. Répond une fois le lot démarré (son verrou posé, 10 s d'attente au plus), pour que la vue montre aussitôt la course en cours ; 409 si une analyse tourne déjà, si rien n'attend ou si iRacing est ouvert ; 500 si le lot s'est arrêté sans démarrer |
| `POST /api/analyses/stop` | Demande l'arrêt de l'analyse en cours (`{}`) : le lot interrompt proprement l'étape en cours (iRacing refermé, son et écran remis), remet la course comme avant (elle repart en attente, sans compter d'essai) et s'arrête sans éteindre le PC. 409 si rien ne tourne |
| `POST /api/analyses/reset` | Supprime toutes les données de l'appli (`{"answer": "Hamilton"}` : la réponse tapée dans la fenêtre de confirmation, sans tenir compte de la casse ni des espaces ; 422 sinon). Efface `courses/` (sauf le verdict d'iRacing de chaque course, `iracing_laps.json`), `videos/`, `semaines/`, `circuits/` (découpage en virages, recalculé), `diagnostics/`, `logs/`, `traces/`, `demo/` et tout `lot/` sauf `analysis_settings.json` ; les courses déjà analysées reviennent dans « À analyser » (entrée neuve dans `lot/etat.json`, celles dont iRacing a encore le replay). **Gardés** : les réglages, `etat/` (réglages d'origine d'iRacing et du son, à remettre) les copies des replays (`replays/`) et le verdict d'iRacing (`courses/<course>/iracing_laps.json`, que l'appli ne sait pas retélécharger). Ne touche que ces dossiers connus, jamais le reste de la racine. Prend le verrou du lot le temps de la suppression ; ne lance rien. 409 si une analyse tourne ; 500 si un fichier ouvert ailleurs n'a pas pu être supprimé |
| `POST /api/analyses/settings` | Règle l'analyse de chaque nuit (`{"nightly": true, "time": "00:00", "shutdown": false}`), la programme sous Windows, répond la vue à jour |
| `GET /api/weeks` | Mes semaines de course (même circuit, même voiture), la plus récente d'abord : clé, circuit, voiture, catégorie, dates, nombre de courses. Schéma [week-list.schema.json](schemas/week-list.schema.json) |
| `GET /api/weeks/<clé>` | La vue « La semaine » (ci-dessous) ; 404 si aucune course n'en fait partie, 422 si un fichier est d'une version illisible |
| `GET /media/<chemin>` | Une vidéo (`.mp4`, `.mkv`, `.webm`, `.mov`), chemin relatif à `iRacingRetro/`. Lecture par morceaux (`Range`) : le lecteur avance directement à un instant |
| `GET /…` | L'interface construite (`app/dist/`) |

Les `POST` ne viennent que de l'appli : contenu `application/json`, adresse de la machine elle-même
et origine locale (ou fichier, pour Electron), sinon 403. Le serveur ne lance jamais iRacing lui-même : il démarre
`python -m iretro.lot` (verrou, journal et état du lot du soir).

Une erreur répond `{"error": "…"}` avec son code HTTP.

## Vue « Une course » (`iretro.race-view`)

Calculée par `iretro/race_view.py` à partir de `course.json`, `positions.json.gz`,
`circuit.json` et `analyse.json` (s'il existe), et gardée en mémoire tant qu'aucun fichier de la course ne change. Schéma :
[race-view.schema.json](schemas/race-view.schema.json) ; l'appli en a les types
(`RaceViewDoc`, généré par `npm run gen:types`). Version **2.1** (2.1 : `weather` ; 1.1 : bas de la page, `level`, `corners`, `field`, `winner`, contexte des tours et virage des erreurs ; 2.0 : `moments` lus dans `events.json`, tous les événements, `kind` en anglais à la place de `type`, `part_of`, `counted`, `my_reaction`, `time_lost_s`) ; même règle que les formats :
mineure = champ ajouté, majeure = changement incompatible.

Rien n'y est mis en forme : pas de texte, pas de couleur. L'appli écrit les libellés en français.
Tous les temps sont en secondes de session, l'horloge de `course.json` et des vidéos.

| Champ | Contenu |
|---|---|
| `track`, `track_config`, `car`, `date`, `starters`, `sof`, `incidents`, `grid`, `finish`, `laps_total` | En-tête de la page (`finish` : classement officiel ; `finish_on_track` : place en passant la ligne, avant les pénalités) |
| `race` | `start_s` (départ), `checkered_s` (damier), `end_s` (fin de ce qui est montré : damier, dernier tour ou dernier moment, plus 5 s) |
| `me`, `drivers` | Ma voiture (`car_idx`) et le nom de chaque pilote |
| `laps` | Mes tours : temps (chrono officiel s'il existe), secteurs, position au passage de la ligne, `places` gagnées (positif) ou perdues sur le tour (tour 1 : par rapport à la grille), `clean` : **tour propre**, jugé une seule fois côté Python (`course_data.is_clean_lap`, `propre` de `course.json`) et que l'appli ne recalcule pas (le tour à l'air libre est une autre notion), `best` et `best_sectors` (sur les tours propres, comme le tour théorique) |
| `moments` | Tous les événements de ma course (`events.json`, pas seulement ceux du résumé), sauf l'attaque et la défense probables (dans `laps[].contested`), le côte à côte et l'incident d'une voiture proche sans réaction de ma part. `kind` : le type d'`events.json` ; instants, tour, adversaire. `part_of` : le moment dont celui-ci est la conséquence (une place perdue pendant mon incident, une voiture passée pendant l'incident que j'évite) : la page le montre dans sa cause, jamais seul. `position_before` / `position_after` d'une cause couvrent ses conséquences. `counted`, `my_reaction` : comme dans `events.json` (une place gagnée sans réaction sur une voiture en perdition a `counted: false` et `my_reaction: none`). `time_lost_s` : temps perdu dans une de mes fautes. `clip` : le clip du résumé qui le montre, ou `null` |
| `map` | `{"points": [[avancement, x, y], …], "sectors": [début de chaque secteur, en avancement]}` de `circuit.json` et `course.json`, ou `null` si le tracé n'a pas pu être reconstitué |
| `timeline` | Une fois par seconde depuis 10 s avant le départ : ma position, mon tour, la voiture juste devant et juste derrière avec l'écart au chrono (même calcul que l'overlay de la détection), et l'avancement de chaque voiture sur le tour pour la carte |
| `videos.summary` | Le Résumé : les clips bruts de la course, dans l'ordre, chacun avec le temps de session de sa première image (`video_start_s`) et la partie à montrer (`start_s` à `end_s`). L'appli les enchaîne et dessine l'overlay par-dessus : les vidéos restent sans overlay incrusté |
| `videos.full` | La course entière, en un ou plusieurs segments |
| `laps[].pressing`, `pressed` | Vocabulaire de la course : je mets la pression (voiture devant à moins de 1 s), je suis sous pression (derrière), pendant au moins la moitié du tour ; la part exacte dans `pressing_share`, `pressed_share`. Lu dans `events.json` (`laps`) ; `null` et `false` sans ce fichier |
| `laps[].contested` | Attaque ou défense probable : virage où je perds au moins 0,1 s sur mon temps médian avec une voiture à moins de 0,5 s devant (`close_car: ahead`, attaque) ou derrière (`behind`, défense), et ce qu'il coûte. Un virage qui chevauche une erreur ou un incident évité n'en est pas. Ce sont les événements `attack` / `defense` de `events.json` ; vide sans ce fichier |
| `level` | Pilotes de mon niveau : ceux de ma classe dont le tour moyen est à moins de 0,5 s du mien |
| `corners` | Les virages de `analyse.json` (vide sans analyse) : mon temps médian, la médiane des temps médians des pilotes de mon niveau (passages propres, au moins 2 par pilote) et l'écart `gap_s` (positif : plus lent) |
| `field` | Meilleur tour de la course (ma classe, tours propres), rang du mien, mon tour moyen, `won` (j'ai gagné dans ma classe ; `null` si le classement est inconnu) |
| `weather` | Météo de la course (`iretro/weather.py`), ou `null` : `air_c` et `track_c` (moyennes pendant la course ; la température de piste annoncée au chargement n'est jamais reprise), `wind_kmh` et `wind_from_deg` (vent annoncé ; d'où il vient, depuis le nord), `rain_pct` |
| `winner` | Le vainqueur de ma classe (`null` si c'est moi ou si le classement est inconnu) : tour moyen, et chaque tour avec le même contexte de pression que les miens |

Une vidéo absente du disque n'est pas listée.

## Vue « La semaine » (`iretro.week-view`)

Calculée par `iretro/week_view.py` : le bilan de la semaine (`week`, au format de `semaine.json`,
[format-semaine.md](format-semaine.md)) et le tracé du circuit (`map.points`, comme `map` de la vue
d'une course ; `null` sans tracé), et la météo de chaque course (`weather`, par identifiant, comme dans la vue d'une course). Si `semaine.json` manque ou n'est plus à jour (une course de plus,
une nouvelle analyse), le bilan est recalculé en mémoire : le serveur n'écrit rien. Schéma :
[week-view.schema.json](schemas/week-view.schema.json), version **1.1** (1.1 : `weather`). Les vidéos citées par le
bilan (`videos`, `video`) se lisent par `/media/<fichier>` à partir de `debut_video_s`.
