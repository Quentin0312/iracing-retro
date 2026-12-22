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
- Formats de données : vue d'ensemble `docs/formats.md`, une page `docs/format-*.md` et un schéma
  `docs/schemas/*.schema.json` par format. Moments forts : `docs/moments-forts.md`.

## Commandes

```
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest              # tous les tests (Windows ; Linux en CI pour la partie portable)
ruff check iretro tests installer   # lint, bloquant en CI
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

La CI (`.github/workflows/tests.yml`) lance lint + tests sous Linux et Windows à chaque PR, et pour
l'appli `npm run check` (Linux et Windows) + les tests visuels (Linux), et sous Windows construit et
essaie l'appli installable (runtime + installateur, gardé 7 jours dans les artefacts).
Une PR ne se fusionne qu'avec une CI verte.

## Process : à faire à chaque tâche

1. **Partir de la dernière version.** Avant de coder, avant chaque essai sur le PC de Quentin et
   avant de demander la fusion : `git fetch origin main && git merge origin/main`. Un essai sur
   une branche en retard teste du code périmé (exemple réel : des captures faites sans l'écran
   virtuel, fusionné entre-temps).
2. **Regarder les PR ouvertes** (`gh api "repos/Quentin0312/iracing-retro/pulls?state=open"`).
   Si une autre PR touche les mêmes fichiers, le signaler au lieu de foncer.
3. **Un seul chantier à la fois sur la chaîne de capture** : `retro.py`, `capture_clips.py`,
   `scan_replay.py`, `course_entiere.py`, `ecran_capture.py`, `launch_replay.py`, `lot.py`,
   `fermeture.py`. Si une PR ouverte les modifie déjà, s'appuyer dessus ou attendre sa fusion.
4. **Reprendre ce qui existe déjà, toujours.** Tout ce qui a déjà été fait ou décidé (code,
   graphe ou bloc de la maquette, règle de la spec, ligne du tableau, travail d'un fil précédent)
   se reprend et s'adapte ; on ne le refait jamais à côté. Avant d'écrire ou de dessiner : chercher
   (`grep -rn` dans le code, relire la maquette et la spec pour un visuel). Un utilitaire qui existe
   s'améliore à sa place ; un graphe déjà validé (ex. régularité de l'Accueil, carte des virages de
   La semaine) se réutilise tel quel sur une autre page, adapté à ses données.
5. **Tester** : `python -m pytest` et `ruff check iretro tests installer` passent avant la PR. Une nouvelle
   logique portable vient avec ses tests ; un test qui exige Windows est marqué
   `@pytest.mark.windows`, un test qui exige iRacing `@pytest.mark.iracing`.
   La vraie course d'Oulton Park (`tests/test_oulton_park.py`) est le test de non-régression de la
   détection, de l'extraction et de l'analyse : s'il échoue après un réglage, regarder ce qui a
   changé ; ne régénérer sa référence (`IRETRO_MAJ_ATTENDU=1`) que si le changement est voulu, et
   le dire dans la PR (le diff de `attendu.json` montre l'effet du réglage).
6. **Fusion** : une PR technique testée (tests + essai réel) peut être fusionnée sans attendre
   Quentin. Ce qui touche l'expérience visible (appli, rendu des vidéos) attend sa revue. Une PR
   qui change une interface entre briques (un format de données, un module partagé) passe par
   une relecture indépendante (`/code-review`) avant fusion.
7. **Tableau de suivi** : mettre à jour la ligne de la fonctionnalité (statut, PR, « Reste à
   faire » en une ou deux phrases). L'historique détaillé va dans la PR, pas dans le tableau.
8. **Validation réelle d'abord** : quand 5 lignes ou plus sont « À tester », ne pas ajouter de
   nouvelle fonction à la chaîne de capture ; aider plutôt à valider ce qui attend.
9. **Détection d'événements : mettre à jour le tableau.** Toute modification de la détection (`iretro/events/`,
   `stands.py`, un seuil de `Settings` ou de `StandSettings`, une constante de `events/gaps.py` ou de `events/laps.py`,
   une règle de `reaction.py` ou de `verdict.py`, un nouveau type d'événement) met à jour le tableau des événements
   détectés (voir Références) dans la même PR : ligne du type concerné (définition, critère avec les seuils exacts,
   données sources, fonction, regroupements, affichage, validation, PR), onglet « Écarts à trancher » si le code et la
   spec divergent. Le dire dans la PR. Une PR qui touche la détection sans cette mise à jour n'est pas prête.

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
| Écran virtuel 16:9, réglages des ini d'iRacing (sauvegarde et remise) | `ecran_capture.py` (`modifier_ini`, `preparer`, `restaurer`) |
| Processus d'iRacing, fermeture | `fermeture.py` |
| Fenêtres de l'appli iRacing hors de l'écran de Quentin (garde, position d'origine remise) | `fenetres_ui.py` |
| Son d'iRacing capturé sans passer par les enceintes (VB-CABLE, sortie par application) | `son_capture.py` ; routage Windows : `routage_audio.py` ; enregistrement et recalage : `enregistreur_son.py`, `synchro.py` |
| Remise garantie d'un réglage changé le temps d'un traitement (gardien détaché, RunOnce) ; démarrer un programme qui survit à son lanceur | `filet.py` (`demarrer_detache`) |
| Lecture du replay en accéléré vers la trace | `scan_replay.py` ; lecture de la trace : `trace.py` |
| Place en course, voisines au classement, arrivée figée (seule définition : trace, vue d'une course, montage) | `trace.py` (`Standing`), par `Race.standing` dans la détection |
| Événements de ma course (dépassements, batailles, incidents, pression…) : seul endroit qui les détecte | `events/` → `events.json` (`detect_events`, `events.gaps`) ; conception : https://claude.ai/artifact/UbvuokvqX7QCkfACwhi6RM ; règles et seuils : tableau des événements détectés (Références) |
| Moments forts (ce qu'on filme), à partir des événements ; caméra selon l'écart (`GapCameras`) | `highlights.py` |
| Règle des caméras (jamais de TV), rôles de caméra et leurs groupes iRacing | `cameras.py` (`is_forbidden`, `CAMERA_GROUPS`, `camera_group`) ; liste des groupes d'un replay : `common.camera_groups` |
| Arrêts au stand de toutes les voitures | `stands.py` |
| Filmage : course entière filmée une fois avec le plan de caméras de toute la course (prise unique, moments découpés dedans) ; clips filmés à part en secours | `course_entiere.py` (manifeste `course_entiere.json`, format `iretro.full-race`), `capture_clips.py` ; plan : `race_camera_plan` de `highlights.py` |
| Plan de montage, montage ffmpeg, compression HEVC | `plan_montage.py`, `montage.py`, `compression.py` |
| Formats de données : noms de fichiers, versions, lecture, écriture, montée de version | `formats/` (`COURSE.load`, `ANALYSE.read`, `MOMENTS.write`…) ; vue d'ensemble `docs/formats.md` |
| Extraction des données durables d'une course (`course.json`, positions, circuit) | `course_data.py` (`extraire`) ; relecture par `formats/` |
| Verdict d'iRacing tour par tour (incidents, sorties de piste : source de vérité du « tour propre ») | `iracing_laps.py` → `iracing_laps.json` ; à défaut, meilleur tour d'iRacing puis relevé du replay (`course_data.laps_of`) |
| Analyse de performance, bilan de la semaine | `perf/`, `semaine/` |
| Vrais noms des virages (par circuit et tracé ; « Vn » quand un nom manque) | `corner_names.py` (`name_at`), données `data/corner_names.json` |
| Temps perdu par virage face à un pilote de ma course environ 1 s plus rapide (choix de la référence) | `reference.py` → `reference_gap.json` |
| Télémétrie de ma voiture (.ibt) : lecture, rattachement à la course, pilotage par virage | `telemetrie/` (`ibt.py` seul lecteur du format .ibt) |
| Chaîne complète, lot du soir, tâche planifiée | `retro.py`, `lot.py`, `planification.py` |
| État du lot, verrou, demande d'arrêt, choix des courses à analyser (interface publique du lot : le serveur n'importe jamais `lot`) | `batch_state.py` (`load_state`, `read_lock`, `select`), formats `BATCH_STATE`, `REPLAY_ARCHIVE` |
| Page Réglages : réglages montrés, valeurs permises, enregistrement (`config.write_setting`) | `settings_view.py` ; un réglage n'y entre que s'il est à l'utilisateur (jamais un seuil de détection, une caméra ni un choix technique) |
| Déplacer le dossier des données (copie contrôlée, reprise après coupure) | `data_move.py` ; principe : `docs/api.md` |
| Serveur local de l'appli (données par `iretro.formats`, vidéos par morceaux) ; vue « Une course » | `server.py` (`python -m iretro.server`), `race_view.py` ; contrat `docs/api.md` |
| Appli graphique : composants, design tokens, mise en forme des valeurs, types des formats | `app/` (voir « Appli graphique » plus bas) |
| Appli installée : Python embarqué, ffmpeg, installateur, mises à jour ; version du code qui tourne | `installer/` (`build_runtime.py`), `iretro/version.py` ; conception et raisons : `docs/installation.md` |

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
  l'écart réel avec ses voisins (`GapCameras` de `highlights.py`, décision du 20/12, détail et
  essais dans `docs/moments-forts.md`) : Chase par défaut et sur incident ; Chase reculée (Far
  Chase) quand une voiture est collée derrière ou côte à côte. Pas de caméra lointaine ni de
  réglage maison qui tremble. Jamais de TV, Blimp, Chopper, Scenic, Rear Chase ni caméra roue.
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
| Cadre, barre de navigation en haut, en-tête de page, groupe de cartes, grille | `AppShell`, `PageHeader`, `Section`, `Grid`, `Stack`, `Inline` |
| Bloc avec titre | `Card` (titre obligatoire, `info` pour l'icône i, `level={3}` dans une `Section`) |
| Chiffre clé, écart de temps | `Stat`, `GapText`, `PositionChange` |
| Graphique | `Chart`, le seul composant graphique en courbe ; `PositionChart` pour une place en course (P1 en haut) |
| Vidéo de course calée sur les données, frise des moments, carte du circuit | `VideoPlayer` + `VideoOverlay` (bandeau `MomentsStrip` par `moments`), `MomentsTimeline`, `MomentShape` (forme d’un moment), `TrackMap`, `Legend` |
| Tableau | `DataTable` |
| Détail d'un libellé | `InfoTip` (icône i) |
| Avancement, rien à montrer | `ProgressBar`, `EmptyState` |
| Bouton, liste, période | `Button`, `Select`, `SegmentedControl`, `PeriodSelect` |
| Écriture d'un chrono, d'un écart, d'une date | `src/lib/format.ts` (`formatLapTime`, `formatGap`, `formatDate`…) |
| Période d'un graphique, graduations | `src/lib/period.ts`, `src/lib/scales.ts` |
| Types des fichiers de données | `src/formats/generated/` (`CourseDoc`, `AnalyseDoc`…, `RaceViewDoc` pour la réponse du serveur), générés par `npm run gen:types` |
| Choisir un dossier ou un programme (fenêtre de Windows dans l'appli) | `src/lib/choosePath.ts`, pont `electron/preload.cts` |
| Données du serveur local, valeurs d'une course à un instant | `src/lib/api.ts` (`useRaces`, `useRace`, `mediaUrl`), `src/lib/race.ts` |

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
- **Libellés** : sur une ligne, explicites (ce qui est mesuré, par rapport à quoi) ; le détail va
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
  `events/laps.py` (`clear_air`). Les deux restent séparés (décision du 20/12).
- **Types** : TypeScript strict, pas de `any`. Les données d'un fichier `iRacingRetro/` sont typées
  par `src/formats/generated/` ; ne jamais réécrire ces types à la main. Après un changement de
  schéma dans `docs/schemas/` : `npm run gen:types` et committer (la CI échoue sinon).
- **Noms** en anglais dans le code, textes affichés en français.
- **Tests visuels** : les captures de référence (`app/tests/visual/__screenshots__/`) sont
  produites et comparées par la CI seulement, car le rendu du texte dépend de la machine. En local,
  `npm run test:visual` lance les contrôles de mise en page et écrit les captures dans
  `app/test-results/captures/` pour les regarder. Après un changement visible voulu : poser
  l'étiquette `maj-captures` sur la PR
  (`gh api -X POST repos/Quentin0312/iracing-retro/issues/<n>/labels -f 'labels[]=maj-captures'`) ;
  la CI committe les nouvelles captures sur la branche et relance les tests ; faire
  `git pull` ensuite, et regarder le diff des images dans la PR. Une PR qui change l'apparence est
  rouge aux tests visuels tant que l'étiquette n'est pas posée : c'est normal, la poser dès que le
  changement est fait. Le commit du robot porte `[skip ci]` (sans cela GitHub crée pour lui une série
  « Tests » qui attend une approbation et reste en échec) et les tests sont relancés à sa place ; en CI
  chaque test visuel est réessayé deux fois (`retries` de `playwright.config.ts`) : un écart de
  quelques pixels propre à la machine passe, un vrai changement échoue aux trois essais. Les contrôles de mise en page (`layoutProblems` de `tests/visual/layout.ts` : débordement, texte de moins de
  11 px, libellé coupé ou sur deux lignes, graduations qui se chevauchent, caractère absent des
  polices embarquées) s'appliquent à chaque
  nouvelle page, aux deux tailles d'écran.
- **Revue UX** : rien de visible n'est montré à Quentin sans la relecture par un sous-agent neuf
  avec la grille « Revue avant livraison » de la spec de l'appli.
- **Montrer une version** : joindre toujours les captures aux deux formats, 1280×1024 (son écran
  5:4) et 1920×1080 (son portable 16:9), pour qu'il juge les deux sans rien installer.
