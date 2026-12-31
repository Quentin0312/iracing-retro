# Appli installée : empaquetage, serveur, installateur, mises à jour

La V1 s'installe sur le PC de Quentin par un installateur Windows et se met à jour depuis les
releases GitHub du dépôt public (spec, décisions du 20/12 et du 21/12). Cette page décrit comment,
et pourquoi. Elle fait foi pour ces choix : les changer, c'est changer cette page dans la même PR.

## Vue d'ensemble

```
%LOCALAPPDATA%\Programs\iretro-app\          dossier d'installation (NSIS par utilisateur), remplacé à chaque mise à jour
  iRacingRetro.exe                            la fenêtre Electron
  resources\app.asar                          main.js d'Electron et l'interface construite
  resources\runtime\python\                   Python officiel « embeddable » + dépendances
  resources\runtime\code\                     le paquet iretro, config.exemple.toml, docs/schemas, build.json
  resources\runtime\ffmpeg\                   ffmpeg.exe, ffprobe.exe et leurs DLL

%APPDATA%\iRacingRetro\config.toml            réglages de Quentin (iretro.config), jamais touchés par l'installateur
<dossier des sorties>\iRacingRetro\           vidéos, données, journaux (réglage [dossiers] sorties)
%LOCALAPPDATA%\iRacingRetro\electron\         cache de la fenêtre Electron (stockage local de l'interface)
```

Règle : **rien n'est écrit dans le dossier d'installation pendant l'usage** (sauf les `.pyc` que
Python régénérerait au besoin). Tout ce qui doit survivre à une mise à jour vit ailleurs, dans les
trois dossiers du bas, que ni la mise à jour ni la désinstallation ne touchent.

## 1. Python embarqué (`installer/build_runtime.py`)

Le code Python (serveur, analyse, capture, lot) est livré avec **le Python officiel « embeddable »
de python.org** (`python.exe` signé par la Python Software Foundation), les dépendances de
`requirements.txt` installées dans son `Lib\site-packages`, et le paquet `iretro` à côté, dans
`runtime\code`. ffmpeg vient de gyan.dev (build « full shared », avec l'encodeur NVENC).

Pourquoi pas PyInstaller :

- le code lance partout des sous-processus `python -m iretro.…` (`lot/`, `filet.py`,
  `planification.lot_command` pour la tâche de nuit, `analyses_actions`) ; avec un vrai
  `python.exe`, ils marchent tels quels, sans couche de traduction ;
- un `python.exe` signé est bien moins souvent pris pour un virus que l'amorce d'un exécutable
  PyInstaller (non signé) ;
- pas d'import caché à déclarer ni de cache comtypes à rediriger ; et une session de Claude sur le
  PC peut lancer le Python installé pour diagnostiquer, comme depuis le dépôt.

Le Python embarqué est **isolé de la machine** par `python3XX._pth` : il ignore `PYTHONPATH`, le
registre, le dossier `site-packages` de l'utilisateur et toutes les variables `PYTHON*`. Ses
chemins sont seulement : la bibliothèque standard, `Lib\site-packages` et `..\code`. Comme le lot
pose `PYTHONIOENCODING` et `PYTHONUNBUFFERED` pour lire la sortie de ses sous-processus,
`installer/sitecustomize.py` applique ces deux variables-là, comme un Python ordinaire.

Le code se sait installé grâce à `runtime\code\build.json` (`{"version", "commit"}`, écrit à la
construction) : `config.INSTALLED` est vrai, la version vient de `iretro.version`
(`app_version()`, `code_version()`), et ffmpeg par défaut est celui livré
(`config.bundled_ffmpeg()`, un réglage `[outils] ffmpeg` reste prioritaire).

Le Python embarqué a la même version mineure que la CI Windows (3.14) : les tests Windows tournent
donc sur la version qui sera livrée. Changer de version = changer `PYTHON_VERSION`, l'adresse et
l'empreinte dans `build_runtime.py`, et la version Python des jobs Windows de la CI.

Construction : `python installer/build_runtime.py` (Windows, Python 3.14) produit
`app/build/runtime/`, le précompile et le lance pour vérifier les imports, la version, le passage
des variables et la présence de `hevc_nvenc`. La CI le fait à chaque PR (job « Appli installable »).

## 2. Le serveur, démarré et arrêté par la fenêtre (`app/electron/`)

`main.ts` lance le serveur sans console (`windowsHide`) à l'ouverture (`server.ts`) :

    <python> -u -m iretro.server --port-libre --pret-json --parent <pid de la fenêtre> --journal

- **Python** : `resources\runtime\python\python.exe` dans l'appli installée, dossier de travail
  `resources\runtime\code`. Depuis le dépôt : `IRETRO_PYTHON`, sinon le `.venv`, sinon le Python
  du PATH.
- **Port** : celui des réglages (`[appli] port`, 8765). S'il est pris, le serveur en prend un libre
  (`--port-libre`) et l'écrit dans sa ligne prête (`--pret-json`, une ligne JSON
  `{"ready", "port", "url", "version"}`). La fenêtre l'attend (60 s au plus), puis charge
  l'interface depuis le serveur, qui sert aussi les données et les vidéos (même origine). Un port
  stable garde le stockage local de l'interface (dernière course ouverte, bandeau masqué…).
  Sous Windows, le serveur ne pose pas `SO_REUSEADDR`, qui laisserait deux programmes écouter
  sur le même port sans erreur.
- **Journal** : après sa ligne prête, le serveur écrit ses messages dans
  `iRacingRetro\logs\serveur.log` (`--journal`, l'ancien passe en `serveur.1.log` au-delà de
  5 Mo).
- **Arrêt** : quand l'appli se quitte (`before-quit`), pas à la fermeture de la fenêtre (section 5). Si la fenêtre plante ou est tuée, le
  serveur s'arrête de lui-même (`--parent` : sous Windows, il garde un handle sur le processus de la
  fenêtre et l'attend, ce qui empêche aussi Windows de redonner son numéro à un autre processus).
  S'il tombe pendant l'usage, la fenêtre le dit et se ferme. Une analyse lancée depuis l'appli
  continue après la fermeture : elle a son propre groupe de processus (`analyses_actions`).
- **Personne d'autre ne le lit** : l'interface venant du serveur lui-même, il n'envoie aucun en-tête
  CORS (un site ouvert dans un navigateur ne peut lire aucune réponse), refuse toute adresse qui
  n'est pas la machine (`Host`, contre le « DNS rebinding ») et toute action venue d'une autre
  origine que la sienne ou celle de Vite.
- **Une seule fenêtre** : un deuxième lancement ramène la première (`requestSingleInstanceLock`).
- **Cache d'Electron** dans `%LOCALAPPDATA%\iRacingRetro\electron`, jamais dans
  `%APPDATA%\iRacingRetro`, qui ne porte que les réglages.
- En développement avec Vite (`IRETRO_APP_DEV_URL`), la fenêtre charge Vite et ne lance pas de
  serveur : on le lance à part, Vite lui relaie les données (`vite.config.ts`).

L'interface construite (`app/dist`) est servie par le serveur depuis `<code>\app\dist`
(`server.APP_DIST`) : l'installateur l'y pose (section 3).

## 3. Installateur (`app/electron-builder.yml`)

electron-builder, cible NSIS « un clic », **pour l'utilisateur seul** : pas de droits
administrateur ni de question, dossier dans `%LOCALAPPDATA%\Programs`, raccourcis menu Démarrer
et bureau, appli lancée à la fin. Il pose dans `resources\` :

- `app.asar` : la fenêtre (`dist-electron`) et les dépendances Node de production ;
- `runtime\` : le runtime de la section 1 (`app/build/runtime`) ;
- `runtime\code\app\dist` : l'interface construite, servie par le serveur Python.

Construction (Windows) : `npm run runtime` puis `npm run dist` dans `app/` ; l'installateur sort
dans `app/release/`. La CI le construit à chaque PR (job « Appli installable »), vérifie son
contenu, lance le serveur depuis l'appli dépliée, et garde l'installateur 7 jours dans les
artefacts du job : on peut l'essayer avant la fusion.

L'appli n'est pas signée : Windows affiche un avertissement SmartScreen à la première
installation seulement (« Informations complémentaires » puis « Exécuter quand même ») ; les mises
à jour, téléchargées par l'appli elle-même, n'en ont pas. Une signature (Azure Trusted Signing, ou
un certificat) attend un éventuel partage. La désinstallation laisse réglages, données et vidéos
(`deleteAppDataOnUninstall: false`, et rien de tout cela n'est dans le dossier d'installation), et retire l'analyse
de chaque nuit du Planificateur de tâches (`app/installer.nsh`), qu'une mise à jour garde. La CI installe, met à
jour et désinstalle vraiment à chaque PR pour le vérifier.

## 4. Mises à jour et versions

**Publication** (`.github/workflows/publication.yml`) : chaque fusion dans main publie une version
(choix de Quentin du 21/12 : avec un seul utilisateur, pas de canal « stable » à part ; pour rester
sur une version, il suffit de ne pas mettre à jour). La publication attend que les tests du commit
de main soient passés (workflow « Tests ») : une fusion qui casse main n'est jamais proposée. Elle ne
part jamais d'une autre branche : un numéro trop haut bloquerait les suivantes (electron-updater ne
redescend pas).

- Numéro : `<majeur>.<mineur>` de `app/package.json`, puis le nombre de commits de main
  (`0.1.57`) : toujours croissant, retrouvable depuis le commit. Il est écrit dans `package.json`
  (donc dans l'appli et `latest.yml`) et dans `build.json` (donc pour `iretro.version`).
- La CI construit le runtime et l'installateur sous Windows et crée la release `v<version>` sur
  le commit fusionné, avec l'installateur, son `.blockmap` et `latest.yml`, et des notes de
  version tirées des titres des PR fusionnées depuis la dernière version sortie.
- Rien n'est publié si seuls des `.md` ont changé depuis la dernière version publiée, ni si cette
  version, ou une plus récente, est déjà sortie.
- Si GitHub répond par une erreur au moment de publier, la CI recommence, trois fois au plus. Si la
  publication reste rouge, la relancer depuis la page Actions suffit : l'étiquette laissée par une
  publication ratée ne compte pas pour une version (`tests/test_publication_workflow.py`).
- Les anciennes versions restent sur la page des releases : pour revenir en arrière, réinstaller
  l'une d'elles (les réglages et données ne bougent pas).

**Dans l'appli** (`app/electron/updates.ts`, electron-updater, releases lues sans jeton) :

- elle cherche une nouvelle version au démarrage, toutes les 4 h et quand la fenêtre revient au premier
  plan (10 min au moins entre deux recherches, 1 min après un échec), et la télécharge en
  arrière-plan, son avancement ou son échec montré à la place du bouton (seulement les morceaux changés, grâce au `.blockmap`) ;
- **un seul clic donne la dernière version publiée** : une version prête n'arrête pas les recherches, et une plus
  récente la remplace. Le clic cherche encore une fois et, si une autre est sortie, la télécharge (l'avancement
  prend la place du bouton) puis l'installe sans autre clic. Un téléchargement raté efface l'installateur déjà prêt
  (electron-updater) : il ne part donc que pour une autre version, une fois GitHub joint. Hors ligne, ou sans réponse en
  10 s, le clic installe la version prête. Pendant une course, le clic ne cherche rien ; si elle démarre pendant le
  téléchargement, l'installation attend un nouveau clic ;
- elle **ne l'installe que sur demande** (`autoInstallOnAppQuit: false`) : l'interface lit l'état
  (`window.iretro.updates.state()` et `onChange`, `electron/preload.cts`) et demande l'installation
  (`install()`) ; l'appli s'arrête, l'installateur passe en silence et la relance ;
- l'installation est **refusée pendant une analyse** (`running` de `GET /api/analyses`, qui voit
  aussi l'analyse de nuit) : l'installateur remplacerait le Python embarqué qu'elle utilise. Une
  réponse du serveur autre que 200, ou aucune réponse en 5 s, refuse aussi ;
- avant l'installateur, l'appli arrête l'envoi vers la page web s'il tourne (`POST /api/remote/stop`), puis son serveur, et attend qu'il soit sorti (le Python embarqué
  doit être libre). Si l'installateur ne part pas (fichier effacé, antivirus), l'appli le dit et
  redémarre sur la version actuelle ;
- seule la page de l'appli peut lire l'état ou demander l'installation (origine vérifiée) ;
- depuis le dépôt (appli non installée), rien n'est cherché.

**Essai après chaque publication** (`.github/workflows/essai-mise-a-jour.yml`, script
`app/scripts/try-update.mjs`) : sur un Windows neuf, la version précédente est installée, ouverte, mise à
jour par son bouton vers celle qui vient de sortir, refermée, rouverte puis désinstallée ; les réglages et les
données doivent rester intacts et rien ne doit tourner après la fermeture. S'il échoue, la mise à jour est
cassée pour le PC de Quentin aussi : la réparer passe avant tout le reste.

Une mise à jour remplace seulement le dossier d'installation : réglages, données, vidéos et cache de
la fenêtre sont ailleurs. La tâche de nuit pointe vers `…\resources\runtime\python\python.exe`,
chemin qui ne change pas d'une version à l'autre.

Limite connue : une analyse de nuit qui démarrerait pendant les quelques secondes de l'installation
échouerait (son Python est en train d'être remplacé) ; elle repart la nuit suivante. La parer
demanderait que l'installation prenne le verrou du lot (`lot/`, chaîne de capture), à faire avec le
prochain chantier sur le lot.

Choix de Quentin du 21/12 : la version installée et le bouton « Mettre à jour » sont à droite de la
barre du haut de l'appli.

## 5. Près de l'horloge, fenêtre fermée (`app/electron/background.ts`, `tray.ts`)

Demande de Quentin du 19/12 : sous Windows, fermer la fenêtre ne quitte plus l'appli, qui reste près de l'horloge.

- **Icône** (`icon.ts`, dessinée à la taille que Windows demande) : un anneau, le tour de piste, autour d'un
  bouton lecture. Pendant une analyse, l'anneau se remplit en orange. Au survol : la course, l'étape et
  l'avancement, avec les mots de la page Analyses. Clic : la fenêtre se rouvre où elle était. Clic droit :
  Ouvrir, Analyser maintenant, Quitter. La même forme sert d'icône à l'appli (`npm run icon`).
- **Notification** dès que les courses d'une analyse sont faites, sans attendre que les plus rapides soient filmés (prête, échec, ou aucune course traitée faute d'écran
  virtuel ou de place), sans son ; un clic ouvre la course, Mes courses ou Analyses. Une analyse arrêtée à la demande n'en a pas.
- **Rien pendant une course** : l'appli demande toutes les 10 s à son serveur si le simulateur est ouvert (liste
  des processus de Windows, `iretro.iracing.running`). S'il l'est sans analyse en cours (une analyse qui attend la fin de la course ne compte pas) et que la fenêtre est
  fermée, l'appli et son serveur se quittent d'eux-mêmes ; l'icône disparaît, et l'appli se relance à la main
  après la course. Fenêtre laissée ouverte : on ne la ferme pas à la place de Quentin, mais l'appli ne demande
  plus qu'une fois par minute, ne cherche aucune mise à jour et n'affiche aucune notification.
- Rien ne démarre à l'ouverture de session. Une fenêtre fermée est détruite, pas cachée : seuls restent le processus
  principal d'Electron et le serveur.
- **Limite connue** : l'analyse de chaque nuit est lancée par Windows, pas par l'appli. Si l'appli est quittée à ce
  moment-là, ni icône ni notification ; le résultat est dans Analyses.

- **Essai** à chaque PR, sur l'appli construite sous Windows (`app/scripts/try-tray.mjs`) : fermer, être prévenu,
  rouvrir, et se quitter quand un faux simulateur démarre.

## 6. Ce qui manque sur le PC (`app/electron/pcCheck.ts`, `iretro/pc_view.py`)

Au lancement, la fenêtre demande `GET /api/pc-check`. S'il manque quelque chose qui n'a pas encore été montré (premier
lancement, pilote perdu après une mise à jour de Windows), elle s'ouvre sur Réglages, où une carte « Ce qui manque »
le liste avec de quoi y remédier. Ce qui a été montré est noté dans `%LOCALAPPDATA%\iRacingRetro\electron\pc.json`.
Rien ne manque : rien ne s'affiche.
