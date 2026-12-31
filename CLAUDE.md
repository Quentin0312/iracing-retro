# Règles du dépôt iracing-retro

Ce fichier est lu par chaque session de Claude qui travaille sur le dépôt. Il porte les acquis
du projet pour que personne n'ait à les répéter. Le suivre est obligatoire ; s'il est faux ou
incomplet, le corriger dans la même PR.

## Références

- Dépôt : `Quentin0312/iracing-retro`, public (licence GPL-3.0). L'ancien dépôt privé
  `Quentin0312/iracing-retrospectives` est une archive : on n'y pousse plus rien, et on ne pousse
  jamais ici une branche ou un commit qui en vient (son historique contient des données personnelles).
  Tout ce qui est poussé ici est public : jamais de vrai nom ni d'identifiant iRacing d'un autre pilote
  (données de test anonymisées), de jeton, de mot de passe ni de chemin personnel.
  `tests/test_noms_inventes.py` le vérifie : tout nom de pilote doit être dans sa liste de noms inventés.
- Tableau de suivi des fonctionnalités (référence de chaque tâche) : https://claude.ai/artifact/KqRnm4tqXqQeswWAM3vQKd
- Spécification, dont la section « Décisions » qui fait foi : https://claude.ai/artifact/2N9QAW8sqa2CSzrYkWzfxP
- Audit du 19/12/2026 (priorités d'architecture) : https://claude.ai/artifact/57Guv4oALeSxrxq74QkekV
- Tableau des événements détectés (source de vérité de la détection : un type d'événement par ligne, seuils exacts,
  données sources, où c'est affiché, validation) : https://claude.ai/artifact/Txea6JJMyAhQ2ECirP4KMo
- Base de connaissances du sim racing (tous les sujets, sources à l'appui) : `docs/connaissances/README.md`. À lire avant
  de définir, détecter ou expliquer une technique, un événement ou un chiffre. Elle est neutre : elle ne parle jamais de
  l'appli (`tests/test_connaissances.py`). Ce que la théorie implique pour nos seuils et nos mots :
  `docs/connaissances-appliquees.md`, à tenir à jour avec eux.
- Formats de données : vue d'ensemble `docs/formats.md`, une page `docs/format-*.md` et un schéma
  `docs/schemas/*.schema.json` par format. Moments forts : `docs/moments-forts.md`.

## Commandes

```
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -n auto --dist loadfile   # tous les tests, un processus par cœur (Windows ; Linux en CI pour la partie portable)
ruff check iretro tests installer   # lint, bloquant en CI
python -m tests.essai_capture [COURSE]     # (sur le PC de Quentin) essai réel de la capture : une douzaine de minutes sans rien toucher, puis un rapport
```

Appli graphique (dossier `app/`, Node 22) :

```
cd app && npm ci
npm run check                 # types des formats à jour, TypeScript strict, lint + règles de design, tests unitaires
npm run test:visual           # tests visuels Playwright en 1280×1024 et 1920×1080
python -m iretro.server       # (à la racine) serveur des données et des vidéos, http://127.0.0.1:8765
npm run dev                   # dans le navigateur ; catalogue des composants : http://localhost:5173/#/catalogue
npm run runtime && npm run dist   # (Windows) installateur dans app/release/ (docs/installation.md)
```

Installation de la page web privée (Linux, Docker) : `tests/vps/lancer.sh debian:12` l'installe sur une machine neuve,
la met à jour, la casse et la retire (`vps.yml` en CI, quand ce qui tourne sur le VPS change).

La CI (`.github/workflows/tests.yml`) lance lint + tests sous Linux et Windows à chaque PR, et pour
l'appli `npm run check` (Linux et Windows) + les tests visuels (Linux), et sous Windows construit et
essaie l'appli installable (runtime + installateur, gardé 7 jours dans les artefacts).
Une PR ne se fusionne qu'avec une CI verte.

## Process : à faire à chaque tâche

1. **Partir de main à jour** : `git fetch origin main && git merge origin/main` avant de coder, avant
   chaque essai sur le PC de Quentin (sinon l'essai porte sur du code périmé) et juste avant la fusion
   (GitHub refuse une PR en retard sur main).
2. **Regarder les PR ouvertes avant de commencer** (`gh api "repos/Quentin0312/iracing-retro/pulls?state=open"`).
   Si l'une touche la même brique (la détection, une page, un format), le dire au coordinateur : attendre sa
   fusion, ou confier le travail à son fil. Jamais de PR bâtie sur la branche d'une autre PR. La chaîne de
   capture n'a qu'un chantier à la fois : `retro.py`, `replay_session.py`, `scan_replay.py`, `course_entiere.py`,
   `ecran_capture.py`, `launch_replay.py`, `lot/`, `fermeture.py`.
3. **Reprendre ce qui existe déjà, toujours** : chercher (`grep -rn`, maquette, spec, tableau) avant d'écrire ou
   de dessiner. Un utilitaire s'améliore à sa place ; un graphe déjà validé se réutilise tel quel sur une autre
   page, adapté à ses données.
4. **Tester** : `python -m pytest` et `ruff check iretro tests installer` passent avant la PR. Une nouvelle
   logique portable vient avec ses tests ; un test qui exige Windows est marqué `@pytest.mark.windows`, un test
   qui exige iRacing `@pytest.mark.iracing`. La vraie course d'Oulton Park (`tests/test_oulton_park.py`) garde la
   détection, l'extraction et l'analyse : ne régénérer sa référence (`IRETRO_MAJ_ATTENDU=1`) que si le changement
   est voulu, et le dire dans la PR.
   Un test rouge sans rapport avec la PR ne se corrige pas dans la branche : le signaler au coordinateur, qui
   le confie à un seul fil. Cette petite PR passe avant toutes les autres.
5. **Fusionner dès que c'est prêt**, sans attendre une autre PR moins avancée. Une PR technique testée (CI verte,
   essai réel si elle touche la capture) se fusionne sans demander. Ce qui change ce que Quentin voit attend son
   accord, demandé dès que la CI est verte, captures jointes ; s'il a déjà choisi l'image et que l'écran fini lui
   est identique, fusionner sans lui redemander (décision du 22/12). Une PR qui change une interface entre briques passe
   d'abord par `/code-review`. Le numéro de version d'un format se choisit à ce moment-là, main à jour.
6. **Vérifier sur de vraies données** ce qui touche la capture, l'extraction ou une page : ouvrir l'appli sur une
   copie des courses de Quentin, pas seulement sur les données de test. Au-delà de 5 lignes « À tester », valider
   ce qui attend avant d'ajouter une fonction à la capture.
7. **Tenir les tableaux** : la ligne de la fonctionnalité dans le tableau de suivi (statut, PR, ce qui reste en
   une phrase ; l'historique va dans la PR). Une règle, un seuil ou un type d'événement change (`iretro/events/`,
   `stands.py`, `Settings`, `StandSettings`) : mettre à jour sa ligne dans le tableau des événements détectés
   avant la fusion, et le dire dans la PR.

## Où vit quoi

Le code est encore à plat dans `iretro/` ; un rangement en briques est prévu (voir l'audit).
En attendant, chaque besoin a un seul endroit :

| Besoin | Module |
| --- | --- |
| Réglages et dossiers (config.toml de l'utilisateur dans `%APPDATA%\iRacingRetro`, variables `IRETRO_*`, vrai dossier Documents) | `config.py` (`config()`, `user_file()`) ; `python -m iretro.config` montre la config effective |
| Dossiers de sortie (`iRacingRetro/`) | `common.py` (`DATA_DIR`, `data_dir()`), alimenté par `config.py` |
| Connexion au SDK iRacing, voiture du joueur | `common.py` (`connect`, `player_car`) ; groupes de caméras d'un replay : `camera_groups`, `camera_group_nums` |
| Fichiers vidéo que la capture d'iRacing dépose dans son dossier (lister, nouveaux, attendre la fin d'écriture, jeter une capture interrompue) | `iracing/videos.py` (`snapshot`, `new_files`, `wait_new_file`, `discard_interrupted_capture`), premier morceau de la brique `iracing/` prévue par l'audit |
| Ouvrir un replay, dossier des replays | `launch_replay.py` |
| Un replay ouvert le temps d'un travail, sans rien prendre à Quentin, puis refermé et tout remis, même après une erreur : la seule porte pour filmer | `replay_session.py` (`ReplaySession`) |
| Application iRacing lue et actionnée sans souris (accessibilité de Windows) | `iracing/app_ui.py` (`App`) |
| Jeu ouvert à l'écran et jamais dans le casque VR le temps du filmage, choix de Quentin remis ; sans preuve, rien n'est filmé (code 7, aucun essai compté) | `iracing/display_mode.py` (`force_monitor`, `check_launch`, `restore` ; `--essai` sans lancer le jeu) ; le menu et la fenêtre de l'application où il se choisit : `iracing/mode_selector.py` ; programmes ouverts sur le PC, et leur ligne de commande : `iracing/running.py` (jamais le texte de `tasklist`, qui dépend de la langue) |
| Écran virtuel 16:9, présent seulement pendant le filmage ; réglages des ini d'iRacing (sauvegarde et remise) | `ecran_capture.py` (`preparer`, `restaurer` ; `mettre_de_cote` pour un autre de ses réglages ; `retirer_reste` au lancement de l'appli ; `--essai` sans iRacing) |
| Réglages de jeu qui empêcheraient de filmer (sortie audio choisie dans iRacing, triple écran…), ramenés à une valeur connue le temps du filmage puis remis : un nouveau cas s'ajoute là | `depart_sim.py`, écrit et remis par `ecran_capture.py` |
| Fenêtre du simulateur remise à la taille de l'écran virtuel juste avant de filmer (sinon la vidéo sort en 1920x1008) | `fenetre_sim.py` (`remplir`) |
| Souris tenue sur les vrais écrans tant que l'écran virtuel est là | `souris.py` (`garder`, `liberer`), appelé par `ecran_capture.py` |
| Processus d'iRacing (noms des programmes : `SIM_EXE`, `UI_EXE`), fermeture | `fermeture.py` |
| Fenêtres de l'appli iRacing hors de l'écran de Quentin (garde, position d'origine remise) ; couverte, elle ne dessine plus sa page : remontrée sans prendre le clavier | `fenetres_ui.py` (`garder`, `ranger` ; `montrer`) |
| PC tenu éveillé pendant une analyse, écran allumé pendant le filmage (éteint, l'application iRacing ne montre plus rien) ; souris ou clavier touchés depuis une minute, session verrouillée | `awake.py` (`keep_awake` ; `someone_here`, `session_locked`) |
| Son d'iRacing capturé sans passer par les enceintes (VB-CABLE, sortie par application) | `son_capture.py` ; routage Windows : `routage_audio.py` ; enregistrement et recalage : `enregistreur_son.py`, `synchro.py` ; calage mesuré après filmage, moteur entendu contre régime de la télémétrie : `controle_son.py` |
| Remise garantie d'un réglage changé le temps d'un traitement (gardien détaché, RunOnce) ; démarrer un programme qui survit à son lanceur | `filet.py` (`demarrer_detache`) |
| Verrou entre programmes, levé tout seul si l'un meurt | `file_lock.py` |
| Lecture du replay en accéléré vers la trace | `scan_replay.py` ; lecture de la trace : `trace.py` |
| Course d'un autre pilote (replay enregistré en spectateur, ou pilote de ma course) : la même trace racontée de sa place, dans `spectateur/`, jamais dans `courses/` | `spectator.py` (`python -m iretro.spectator TRACE --pilote N`) ; pilotes en course : `trace.race_drivers` |
| Place en course, voisines au classement, arrivée figée (seule définition : trace, vue d'une course, montage) ; place montrée, sans celle défaite en moins de 3 s (vidéo à partager ; le lecteur a encore sa règle, `race_view.steady`, à remplacer par elle) | `trace.py` (`Standing` ; `steady`), par `Race.standing` dans la détection |
| Où est une voiture, même perdue de vue un instant (connexion instable) : écarts, dépassements, batailles. Jamais pour un contact ni un ralentissement, jugés sur ce qui a été vu | `Trace.path` (`filled=True`) |
| Place à l'arrivée selon la règle d'iRacing, même quand je quitte la course avant la fin ; résultats du replay encore provisoires ou non | `events/race.py` (`Race.finish_positions`, `Race.final_results`) |
| Événements de ma course (dépassements, batailles, incidents, pression…) : seul endroit qui les détecte | `events/` → `events.json` (`detect_events`, `events.gaps`) ; conception : https://claude.ai/artifact/UbvuokvqX7QCkfACwhi6RM ; règles et seuils : tableau des événements détectés (Références) |
| La piste change en cours de course (pluie, piste qui sèche) : quels moments se comparent ; lu dans le rythme du peloton, jamais dans la météo | `track_state.py` (`TrackState`) ; mon temps habituel dans un virage, à un moment de la course : `events/track.py` ; la vitesse habituelle d'une voiture : `Trace.expected_speed` ; périodes dont les tours se comparent (carte des virages, duel, mes gestes) : `perf/analyse.py` (`periodes_comparees` d'analyse.json, `se_compare`) ; mes techniques, jugées à part dans chaque état : `Signals.measured_during` |
| Météo de ma course, mesurée dans le replay pendant la course (ce que la session annonce est faux : « 0 % » de pluie sous une averse) ; course mouillée, donc comparable à aucune autre : `is_wet` | `course_data/metadata.py` (`conditions` de course.json), `weather.py` |
| Moments forts (ce qu'on filme), à partir des événements ; caméra selon l'écart (`GapCameras`) | `highlights/` |
| Règle des caméras (jamais de TV), rôles de caméra et leurs groupes iRacing | `cameras.py` (`is_forbidden`, `CAMERA_GROUPS`, `camera_group`) ; liste des groupes d'un replay : `common.camera_groups` |
| Arrêts au stand de toutes les voitures | `stands.py` |
| Filmage : course entière filmée une fois avec le plan de caméras de toute la course (prise unique, moments découpés dedans) | `course_entiere.py` (manifeste `course_entiere.json`, format `iretro.full-race`) ; plan : `race_camera_plan` de `highlights/` |
| Où est un instant de la course dans une vidéo, même quand le jeu s'est figé pendant la course (le replay n'a pas ces secondes) | `formats/full_race.py` (`video_time`, `tape_time`) ; trous trouvés par `trace.find_time_jumps` (`Trace.time_jumps`), écrits par le filmage ; dans l'appli : `src/lib/player/playlist.ts` |
| Avancement, volant et rapport de toutes les voitures, 60 fois par seconde, relevés pendant le filmage (un relevé qui rate ne gêne jamais la vidéo) | `iracing/car_recorder.py` → `car_frames.jsonl.gz`, relu par `formats.read_car_frames` |
| Plan de montage (une course ; résumé de la semaine en un fichier à partager : `plan_semaine.py`), montage ffmpeg, compression HEVC | `plan_montage.py`, `montage/` (ffmpeg : `ffmpeg.py`), `compression.py` |
| Formats de données : noms de fichiers, versions, lecture, écriture, montée de version, « ce fichier est-il à jour ? » | `formats/` (`COURSE.load`, `ANALYSE.read`, `MOMENTS.write`, `EVENTS.up_to_date`…) ; arrondi commun : `values.py` ; vue d'ensemble `docs/formats.md` |
| Extraction des données durables d'une course (`course.json`, positions, circuit) | `course_data/` (`extraire` ; un module par sujet : tours, moments, index…) ; relecture par `formats/` |
| Verdict d'iRacing tour par tour (incidents, sorties de piste : source de vérité du « tour propre ») | `iracing_laps.py` → `iracing_laps.json` ; à défaut, meilleur tour d'iRacing, puis le compteur d'incidents de ma télémétrie pour mes tours (`counted_incidents`) et mes fautes (`events/impacts.py`, `count_points`), puis le relevé du replay (`course_data/laps.py`, `laps_of`) |
| Ma place au rythme (tour médian face à ma classe ; tour par tour dans une course mouillée) et à l'arrivée, course par course | `pace.py` (`places`), servi dans La semaine |
| Analyse de performance, bilan de la semaine | `perf/`, `semaine/` |
| Virages de chaque circuit, livrés avec l'appli : place, numéro, vrai nom (« Vn » quand un nom manque) ; découpage du tour, stable dès la première course | `corner_names.py`, données `data/corner_names.json` (ajouter un circuit : `docs/format-analyse.md`) ; `perf/decoupage.py` (`first_split`) |
| Moi face à un pilote de ma course environ 1 s plus rapide (choix de la référence, écart mètre par mètre, entrée et sortie de chaque virage, freinage et courbe de vitesse des deux) | `reference.py` → `reference_gap.json` |
| Vitesse et début de freinage de n'importe quelle voiture à partir de ses positions ; instants recalés sur les images du replay (`frame_clock`) | `perf/driving.py` |
| Télémétrie de ma voiture (.ibt) : lecture, rattachement à la course, pilotage par virage, mes gestes habituels dans chaque virage (`usual.py`) | `telemetrie/` (`ibt.py` seul lecteur du format .ibt) |
| Mes techniques de pilotage : pédales, équilibre, repères mesurés de chaque voiture (jamais de réglage par voiture), budget d'adhérence | `telemetrie/` : `techniques.py`, `balance.py`, `car.py` (`references.py` pour une course trop courte), `grip.py` ; nom affiché de chaque technique : `TECHNIQUES` (`formats/telemetrie.py`). Changer un seuil de l'équilibre : nouvel examen sur des voitures simulées jamais vues (`python -m tests.examen_techniques`), règles dans `docs/connaissances-appliquees.md` |
| Un tour vu de près : trajectoire, pédales, rapports, techniques ; le même calcul pour mon meilleur tour (`driven_lap.json`) et pour un tour lu dans le replay (`seen_laps.json`) ; bords de chaque circuit (`circuits/<id>/edges.json`) et sa photo d'au-dessus (`photo.json`) ; repère en mètres d'un circuit | `driven_lap/` (`driven_lap`, `phases`, `measure_edges`, `photo.py`) ; `track_frame.py` (`origin`, `plane`) ; format et raisons : `docs/format-tour.md` |
| Trail braking d'un autre pilote, lu dans le replay (60 valeurs par seconde) d'après mes propres `.ibt` ; calcul seul, rien ne l'affiche | `other_driver/` ; ce qui passe l'examen et ce qui ne passe pas : `docs/connaissances-appliquees.md`. Changer la lecture demande un nouvel examen sur des séances jamais vues |
| Le meilleur tour du plus rapide, lu dans les images du replay par mes propres caméras, au-dessus et derrière sa voiture ; le mien lu de la même façon quand ma télémétrie manque, ou pour vérifier. Demande opencv | `seen_laps/` (`python -m iretro.seen_laps`) → `seen_laps.json`, et la vidéo de son tour, vue de poursuite : `seen_lap-<voiture>-<tour>.mp4` ; lancé tout seul par le lot, une fois toutes ses courses faites (`lot/batch.py`) : aucune ne l'attend ; méthode, examen, bornes et pièges : `docs/connaissances-appliquees.md`. Changer la lecture demande un nouvel examen sur un tour jamais lu |
| Chaîne complète, lot du soir, tâche planifiée | `retro.py`, `lot/` (`python -m iretro.lot` ; `race.py` une course, `steps.py` ses étapes, `process.py` chien de garde et arrêt, `recovery.py` remise en ordre après un arrêt net), `planification.py` |
| État du lot, verrou, demande d'arrêt, choix des courses à analyser (interface publique du lot : le serveur n'importe jamais `lot`) | `batch_state.py` (`load_state`, `read_lock`, `select`, `runs` : quels lots ont tourné ; `identify` : quel replay est quelle course, iRacing réutilise ses noms), formats `BATCH_STATE`, `REPLAY_ARCHIVE` |
| Même course gardée dans deux replays (enregistrée deux fois, ou rejointe après une coupure) : filmée et comptée une fois | `same_race.py` (`check` avant de filmer, `race_key`) ; racontée en entier d'après ses deux dossiers : `course_data.join_parts` ; cas et règles : `docs/format-lot-etat.md` |
| Page Réglages : réglages montrés, valeurs permises, enregistrement (`config.write_setting`) | `settings_view.py` ; un réglage n'y entre que s'il est à l'utilisateur (jamais un seuil de détection, une caméra ni un choix technique) |
| Déplacer le dossier des données (copie contrôlée, reprise après coupure) | `data_move.py` ; principe : `docs/api.md` |
| Serveur local de l'appli (données par `iretro.formats`, vidéos par morceaux) ; vue « Une course » | `server.py` (`python -m iretro.server`), `race_view.py` ; contrat `docs/api.md` |
| Mes belles actions d'une course (choix dans `events.json`, extrait qui les montre) et ce qu'elles valent (`rank` : places gagnées côte à côte et gardées, puis temps côte à côte), pour Mes moments, Une course et La semaine | `actions.py` |
| Icône près de l'horloge : ce qu'elle montre (`GET /api/background`) ; iRacing est-il ouvert, demandé souvent sans rien coûter | `background_view.py` ; `iracing/running.py` ; affichage : `app/electron/` (`background.ts`, `tray.ts`, `icon.ts`), règles : `docs/installation.md`, section 5 |
| Ce qui manque sur le PC pour analyser (pilotes, télémétrie d'iRacing) | `pc_view.py` ; ouverture sur Réglages : `app/electron/pcCheck.ts` |
| Page « Mes moments » : petit plus, étoiles (`favorites.json`, seul fichier que l'utilisateur écrit et que rien ne recalcule) | `moments_view.py`, `formats/favorites.py` |
| Envoyer une belle action : extrait léger (H.264, 20 Mo au plus) mis dans le presse-papiers de Windows | `share.py`, dernier extrait dans `partage/` |
| Saison et semaine de course d'iRacing d'une date (servies dans `season_week` ; écriture et regroupement côté appli : `app/src/lib/seasonWeek.ts`) | `season.py` ; une saison à rallonge s'y ajoute dans `LONG_SEASONS` |
| Appli graphique : composants, design tokens, mise en forme des valeurs, types des formats | `app/` (voir « Appli graphique » plus bas) |
| Page web privée (V2) : ce que le PC publie (`publication.py`, jamais une vidéo : elles se lisent sur le PC), l'envoi (`sync.py`, section `[distance]`) et son arrêt avant de toucher aux données ou à l'appli (`one_send.py`), le serveur du VPS (`server.py`, `store.py`, `access.py`, `admin.py`) ; installation du VPS, commande `iretro-web`, mise à jour chaque nuit | `remote/`, `installer/vps/`, essayée pour de vrai par `tests/vps/` ; contrat, mise en route et sécurité : `docs/acces-distance.md` |
| Appli installée : Python embarqué, ffmpeg, installateur, mises à jour ; version du code qui tourne | `installer/` (`build_runtime.py`), `iretro/version.py` ; conception et raisons : `docs/installation.md` |
| Allumage du PC à distance (V2, inactif sans réglage) : partie du VPS (`hub.py`, bibliothèque standard seule), agent du PC, extinction, tâche au démarrage ; programme de l'ESP32 | `remote_pc/`, `firmware/atom-wake/` ; protocole et raisons : `docs/allumage-a-distance.md` |
| Vidéos et photos de circuits que l'appli a le droit de servir, chez soi et à distance | `media.py` (`media_file`) |

## Règles de conception

- **Briques indépendantes reliées par des fichiers.** Une brique lit les fichiers d'une autre,
  elle n'importe pas sa logique interne. Pas d'import de fonction privée (`_nom`) d'un autre
  module : la rendre publique ou la déplacer au bon endroit. `tests/test_architecture.py` le
  vérifie, ainsi que : la capture ne charge pas la détection (`highlights`, `events`), le serveur
  ne connaît le lot que par `batch_state`. Une règle encore enfreinte y est marquée attendue
  (xfail strict) : la retirer dès qu'elle passe, jamais en ajouter une pour faire passer une PR.
- **Plateformes (décision du 20/12).** La V1 est une appli **Windows seule**, installée sur le PC
  de Quentin. Les tests Linux restent dans la CI : l'analyse, la détection, le montage et les
  données restent portables (aucun import Windows, `ctypes.windll`, `winreg`, `comtypes`, en tête
  de ces modules ; un test qui exige Windows est marqué `@pytest.mark.windows`). En revanche, on
  ne fait plus d'effort pour faire tourner l'appli graphique, son lanceur ou son installation
  sous Linux.
- **Appli installée.** Rien ne dépend du dossier du code ni du dépôt : réglages dans
  `%APPDATA%\iRacingRetro\config.toml` (`config.py`), sorties dans `iRacingRetro/`, tâche de nuit
  lancée par le Python de l'appli (`planification.lot_command`). Une session de Claude lancée
  depuis l'appli Claude sur le PC voit ses nouveaux fichiers d'AppData redirigés vers une copie
  privée à l'appli (empaquetage MSIX) : ne rien y créer à la main ; `config.py` le détecte.
  Une telle session lance le lot avec `python -m iretro.lot --detache …`, jamais comme son
  sous-processus : à sa fin (ou à une mise à jour de l'appli Claude), elle le tuerait avec tout
  ce qu'il a lancé, en pleine capture (lot du 21/12). Un lot mort en route est remis en ordre et
  repris par le lot suivant ; une étape sans signe de vie est arrêtée par le chien de garde du lot.
- **Données brutes séparées de la présentation.** Les vidéos sont gardées brutes, sans overlay ;
  l'overlay est dessiné par l'appli (ou incrusté seulement dans la rétrospective finale).
  Garder le projet propre, avec du bon sens : ne rien laisser traîner (déchets, essais, doublons,
  fichiers corrompus), sans jamais perdre de donnée utile.
- **Formats versionnés.** Toute sortie durable a un champ format + version, une page
  `docs/format-*.md` et un schéma dans `docs/schemas/`, et se lit et s'écrit par `iretro.formats`
  (jamais de `json.loads` maison sur le fichier d'une autre brique). Changer un format = suivre la
  liste « Changer un format » de `docs/formats.md` : monter sa version (mineure : champ ajouté ;
  majeure : incompatible), savoir relire l'ancienne (`upgrade`), schéma et page à jour.
- **Langue.** Noms techniques en anglais pour le nouveau code et les clés des nouveaux formats
  (et des prochaines versions majeures des formats existants) ; textes affichés à Quentin en
  français. On ne renomme pas une clé existante hors montée de version.
- **Pas de chemin en dur.** Les dossiers et réglages viennent de `config.py` (fichier
  `config.toml` de l'utilisateur, hors du dépôt ; modèle `config.exemple.toml`), jamais d'une
  chaîne écrite dans le code. Un nouveau réglage s'ajoute là, avec sa ligne dans le modèle. Rien
  ne doit dépendre du dossier du code (`REPO_DIR`) : l'appli installée n'en a pas.
- **Rangement.** Toutes les sorties (vidéos, données, diagnostics) vont dans `iRacingRetro/`,
  dossier frère du dépôt sur le PC de Quentin (`Documents\workspace\iRacing\`). Rien n'est
  écrit dans le dépôt, aucune copie ne traîne.
- **Caméras.** Deux caméras stables d'iRacing qui suivent la voiture de Quentin, choisies selon
  l'écart réel avec ses voisins (`GapCameras` de `highlights/`, décision du 20/12, détail et
  essais dans `docs/moments-forts.md`) : Chase par défaut et quand il perd le contrôle seul ; Chase reculée
  (Far Chase) quand une voiture est collée derrière ou côte à côte, et sur tout contact avec une voiture (25/12). Une seule exception : la Chopper
  quand une voiture en pousse une autre contre la sienne (rôle `above`, `highlights/chain.py`, 25/12), interdite partout ailleurs. Pas d'autre
  caméra lointaine ni de réglage maison qui tremble. Jamais de TV, Blimp, Scenic, Rear Chase ni caméra roue.
  Ces règles valent pour les vidéos qu'il regarde. Pour mesurer un tour (`seen_laps/`), la caméra se place où il faut (sa demande du
  30/12) : ces films ne se montrent pas, et sont effacés une fois lus.
- **Rien pendant la course.** Aucun programme de l'outil ne tourne pendant une session VR :
  tout vient du replay, après la course.
- **Pour le PC de Quentin d'abord.** Ce qui ne servirait qu'à partager l'outil (cartes AMD ou
  Intel, traduction en anglais, pilotes de capture posés par l'installateur…) attend dans la section « Pour un éventuel partage »
  du tableau de suivi ; on ne le fait tout de suite que si cela fait vraiment gagner du temps plus
  tard, et on ne ferme jamais la porte au partage.

## Appli graphique (`app/`)

**RÈGLE N° 1 DE L'ÉCRAN : LE MOINS DE TEXTE POSSIBLE.** Quentin a refusé plusieurs écrans pour ça. Avant de
montrer un écran, passer chaque mot, chaque lettre et chaque unité un par un : si l'emplacement, la forme, la
couleur ou une icône le dit déjà, le supprimer. Une donnée = icône + valeur, jamais une phrase ni un libellé qui
se répète. Le détail va au survol. Exemples refusés : « Vent annoncé 18 km/h du nord-ouest », « V7 » sur une
carte où « 7 » suffit.

Electron + React + Vite + TypeScript strict. La fenêtre Electron (`app/electron/main.ts`) démarre
le serveur Python local, affiche l'interface qu'il sert et l'arrête à la fermeture (`electron/server.ts`,
`docs/installation.md`) ; les données viennent de ce serveur, qui les lit par `iretro.formats`. Règles de design, vocabulaire et grille de revue : spec de l'appli,
https://claude.ai/artifact/4ZMRLjbkCNSVdEGx7rxv9f. Maquette validée :
https://claude.ai/artifact/LJYzc1S8zUNSqgdssxLksr.

**Avant d'écrire une page** : son contenu est validé avec Quentin (spec de l'appli), puis elle
s'assemble avec les briques ci-dessous. Regarder `app/src/catalogue/Catalogue.tsx` : c'est
l'exemple à suivre, et le catalogue (`#/catalogue`) montre chaque composant.

| Besoin | Où |
| --- | --- |
| Couleurs, tailles de texte, espacements, rayons | `src/design/tokens.css`, seule source. Ailleurs : `var(--…)` |
| Cadre, barre de navigation en haut, en-tête de page, groupe de cartes (qui se plie : `fold`), grille (`wideFirst` : plus de place à la carte du circuit sur un écran étroit) | `AppShell`, `PageHeader`, `Section`, `Grid`, `Stack` (`fill` : mêmes hauteurs que la carte d'à côté), `Inline` |
| Bloc avec titre | `Card` (titre obligatoire, `info` pour l'icône i, `level={3}` dans une `Section`) |
| Chiffre clé, écart de temps | `Stat`, `GapText`, `PositionChange` |
| Graphique | `Chart`, le seul composant graphique en courbe ; ce qui s'écrit près d'un point (écart, épée ou bouclier, quelques mots) : son `label`, posé sans rien recouvrir (`src/lib/pointLabels.ts`) ; espace coloré entre deux courbes : `between` ; légende des signes : `signs`, sur la ligne de celle des tracés ; `PositionChart` pour une place en course (P1 en haut), `PlaceGapChart` pour deux places par course |
| Lecteur vidéo, le même partout : `VideoPlayer` (image, barre de lecture, commandes, bouton « Moments forts » qui n'éclaire que les passages lus, menu d'affichage), dans une fenêtre avec `VideoDialog`. Ce qui se pose sur l'image est un calque donné par la page (`layers` : `corner`, `side` ou `bottom`), avec sa case dans le menu et son choix retenu ; il suit la vidéo par `usePlayer` et `usePlayerTime`, jamais par un état de la page | `src/components/player/` ; exemples de calques : `src/pages/race/RacePlayer.tsx` (`RaceTower`, `TrackMap`, `MomentsLayer`), `WeekPage.tsx` (carte, passages) |
| De la vue d'une course à ce que montre son lecteur (vidéo, tours, moments forts, mes moments, ma place) | `src/lib/racePlayer.ts` ; mise en place du calque Mes moments : `src/lib/player/momentsBand.ts` |
| Forme d'un moment, carte du circuit (dans une carte, ou `overlay` sur la vidéo ; un virage sans `value` n'y est qu'un numéro), légende (seulement ce que la carte montre) | `MomentShape`, `TrackMap`, `Legend` |
| Ligne de données en icône + valeur (chiffres du haut d'Une course et de La semaine, meilleur tour d'une carte de Mes courses, moment de la semaine, météo dont le ciel, en icône seule) ; fenêtre par-dessus la page | `Facts`, `Fact`, `Weather` ; `Dialog` |
| Un tour sur la carte : trajectoire colorée par les pédales, rapports, techniques au survol, zoom sur un virage puis, au second clic, la vidéo (`onWatch`), sur la photo du circuit quand il y en a une ; comparé à un autre tour (halo, mon écart dans chaque virage, puis les deux déroulés) | `DrivingMap` (`src/components/driving/`) ; calculs : `src/lib/drivenLap.ts` (lire un tour), `src/lib/mapView.ts` (le dessiner) ; tours inventés pour le catalogue et les tests : `src/catalogue/driving.ts` |
| Un virage en vidéo, moi à gauche et le plus rapide à droite, chacun avec ses pédales, son volant, son rapport et ses techniques | `LapVideos` (`src/components/driving/`) ; les deux films calés : `src/lib/player/useLapVideos.ts` ; où est la voiture à un instant, et l'inverse : `whereAt`, `whenAt` (`src/lib/drivenLap.ts`) |
| Une belle action en grand, une à la fois et en boucle, filtres au-dessus (page plein cadre par `data-full-page`) ; filtre des favoris, vignette d'une vidéo (`VideoThumbButton` : cliquable, en grand) | `MomentsFeed`, `StarToggle`, `VideoThumb` |
| Lecture d'une vidéo, partout dans l'appli : un seul moteur, sans affichage (morceaux bout à bout, sauts, image par image, boucle, son), posé sur l'élément `<video>` du lecteur ; clavier et plein écran à côté. Jamais une autre balise vidéo qui lit avec sa propre logique | `src/lib/player/` (`usePlayback.ts`, `playlist.ts`, `playerContext.ts`, `layerChoice.ts`, `usePlayerKeys.ts`, `useFullscreen.ts`, `videoSound.ts`) ; affichage : `src/components/player/` |
| Tableau | `DataTable` |
| Détail d'un libellé | `InfoTip` (icône i) |
| Avancement, rien à montrer, serveur de l'appli qui ne répond plus | `ProgressBar`, `EmptyState`, `OfflineState` |
| Bouton, liste, période ; filtre replié avec un détail en gris par choix (semaine de course : `seasonWeekOptions`), ou choix toujours fait, sans croix (`always`, la semaine de « La semaine ») | `Button`, `Select`, `SegmentedControl`, `PeriodSelect` ; `FilterMenu` |
| Écriture d'un chrono, d'un écart, d'une date | `src/lib/format.ts` (`formatLapTime`, `formatGap`, `formatDate`…) |
| Nom affiché d'un circuit, partout le nom court (« Oulton Park ») | `trackLabel` (`src/lib/format.ts`) |
| Ciel d'une course (son icône, son nom) | `src/lib/sky.ts` |
| Période d'un graphique, graduations | `src/lib/period.ts`, `src/lib/scales.ts` |
| Textes, filtres et extraits vidéo de mes belles actions ; son retenu d'une vidéo à l'autre | `src/lib/moments.ts`, `src/lib/player/videoSound.ts` |
| Page web privée : savoir si on y est ; connexion ; vidéo restée sur le PC (le lecteur s'en charge seul) ; écran de téléphone | `src/lib/remote.ts` (`isRemote`) ; `src/lib/session.ts`, `SignIn` ; `src/lib/pc.ts`, `PcGate` ; `src/lib/usePhone.ts`, `PhoneFilters` |
| Types des fichiers de données | `src/formats/generated/` (`CourseDoc`, `AnalyseDoc`…, `RaceViewDoc` pour la réponse du serveur), générés par `npm run gen:types` |
| Mise à jour de l'appli : quand elle est cherchée ; ce que la barre du haut en montre | `electron/updates.ts` ; `AppVersion`, `src/lib/updates.ts` |
| Choisir un dossier ou un programme (fenêtre de Windows dans l'appli) | `src/lib/choosePath.ts`, pont `electron/preload.cts` |
| Données du serveur local, valeurs d'une course à un instant ; place avant et après un moment, jamais écrite si elle contredit l'action (`shownPlaces`) | `src/lib/api.ts` (`useRaces`, `useRace`, `mediaUrl`), `src/lib/race.ts` |

Règles, vérifiées par la CI quand c'est possible :

- **Une page n'a ni CSS ni couleur ni tracé à elle.** Elle importe depuis `@/components` et
  `@/lib`. S'il manque quelque chose, on ajoute ou on étend un composant (avec son exemple dans le
  catalogue), jamais un `style` ou un SVG dans la page. `npm run lint` refuse toute couleur ou
  taille de texte en dur hors de `tokens.css` (`scripts/check-design.mjs`).
- **Couleurs au sens constant** : vert = temps gagné, rouge = temps perdu, orange = ce qui se
  clique, le reste neutre. Un écart s'écrit avec `formatGap` ou `GapText` : le signe et la
  couleur portent le sens (« +0,37 s » en rouge = plus lent, « −0,21 s » en vert = plus rapide),
  sans les mots « perdues » / « gagnées », jamais en %. L'information passe par le visuel
  (couleur, signe, position) avant le texte. Une flèche et un libellé ne doivent jamais sembler se contredire.
- **Graphiques** : toujours `Chart`. Il impose le titre, l'axe gradué avec son unité, le
  quadrillage sur les deux axes, les graduations rondes, les repères de temps selon la période,
  un point par donnée, la valeur au survol et au clavier, la légende dès deux tracés. L'axe n'est
  jamais inversé et il n'y a jamais deux échelles : aucune option ne le permet, ne pas en ajouter.
  La période se choisit une fois par page (`PeriodSelect` dans `PageHeader`) et vaut pour tous
  ses graphiques. Une nouvelle forme de graphique s'ajoute dans `src/components/` en réutilisant
  `src/lib/scales.ts`.
- **Libellés** : un ou deux mots, sur une ligne ; ce qui est mesuré et par rapport à quoi va
  dans `info`. Vocabulaire du pilote (« analyse », « course », jamais « traitement », « lot »,
  « replay »). Pas d'emoji, de flèche ni de caractère spécial dans un texte : `Icon` (les polices
  embarquées ne couvrent que le latin, le reste changerait d'aspect selon la machine).
- **Fenêtre de confirmation** (`ConfirmDialog`) : un titre qui dit l'action, et au plus une phrase
  courte. Jamais de pavé de texte (ce qui est gardé, supprimé, pourquoi : rien de tout ça). La
  relecture UX le vérifie à chaque fois (demande de Quentin du 21/12).
- **Règles métier côté Python, une seule fois.** Une notion du vocabulaire (tour propre, tour à
  l'air libre, pression, moment…) est jugée par une seule fonction Python et servie finale par le
  serveur ; l'appli l'affiche sans la recalculer ni la compléter. Tour propre :
  `course_data.is_clean_lap` (champ `clean` de la vue d'une course) ; tour à l'air libre :
  `events/laps.py` (`clear_air`). Les deux restent séparés (décision du 20/12). J'attaque ou je défends,
  un tour en un mot : `race_view.stance` (champ `stance`, aussi pour le vainqueur).
- **Types** : TypeScript strict, pas de `any`. Les données d'un fichier `iRacingRetro/` sont typées
  par `src/formats/generated/` ; ne jamais réécrire ces types à la main. Après un changement de
  schéma dans `docs/schemas/` : `npm run gen:types` et committer (la CI échoue sinon).
- **Noms** en anglais dans le code, textes affichés en français.
- **Tests visuels** : les captures de référence (`app/tests/visual/__screenshots__/`) sont faites et comparées
  par la CI seulement. En local, `npm run test:visual` lance les contrôles de mise en page et écrit les captures
  dans `app/test-results/captures/`. Un menu ouvert se capture avec `fullPage: false` (`expectCapture`), sinon son
  image varie d'un passage à l'autre. Changement d'apparence voulu : pousser la branche, puis **avant d'ouvrir la
  PR** lancer `gh api -X POST repos/Quentin0312/iracing-retro/actions/workflows/app-captures.yml/dispatches -f ref=<branche>` ;
  la CI committe les captures ; `git pull`, regarder les images, ouvrir la PR, qui lance les tests.
  Sur une PR déjà ouverte : l'étiquette `maj-captures` fait la même chose, mais GitHub ne compte pour la fusion
  que les tests d'un commit poussé ensuite. À côté de chaque image, un fichier
  `.txt` liste les textes visibles : son diff montre chaque mot ajouté à l'écran, c'est là que s'applique la règle
  n° 1, mot par mot, avant de montrer l'écran. Une vidéo, un dessin ou un texte écrasé dans un cadre de taille nulle
  pendant la capture la fait échouer, même à la régénération (`watchEmptyFrames`) : une image vide ne devient jamais
  une référence. Les contrôles de `layoutProblems`
  (`tests/visual/layout.ts` : débordement, texte de moins de 11 px, libellé coupé ou sur deux lignes, graduations
  qui se chevauchent, trait d'un virage qui coupe la piste, caractère absent des polices, valeur écrite dans une phrase) s'appliquent à chaque nouvelle
  page, aux deux tailles d'écran.
- **Revue UX** : rien de visible n'est montré à Quentin sans la lecture par un sous-agent neuf, avec la consigne
  mot pour mot de « Revue avant livraison » (spec de l'appli) et rien d'autre : ni ce qui est nouveau, ni pourquoi.
- **Montrer une version** : joindre toujours les captures aux deux formats, 1280×1024 (son écran
  5:4) et 1920×1080 (son portable 16:9), pour qu'il juge les deux sans rien installer.
