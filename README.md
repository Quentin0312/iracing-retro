# iRacing rétrospectives

Outil personnel qui monte automatiquement les moments forts de mes courses iRacing à partir des replays. Spécification, comparatif et étapes : voir [docs/documents-de-reference.md](docs/documents-de-reference.md).

## Où sont les fichiers

Le code et tout ce que l'outil produit sont rangés côte à côte :

```
workspace\iRacing\
  iracing-retrospectives\   le code (ce dépôt)
  iRacingRetro\             les sorties
```

Dans `iRacingRetro\` :

| Dossier | Contenu |
| --- | --- |
| `videos\` | **Les rétrospectives finales**, une par course : `<nom du replay>.mp4`. C'est le seul dossier à ouvrir pour regarder. |
| `courses\<nom du replay>\` | Tout ce qui concerne une course : données lues dans le replay (`trace.jsonl.gz`, `car_frames.jsonl.gz`, `replay.json`), moments forts, clips bruts, vidéo de la course entière (`course_entiere-hevc.mp4` et `course_entiere.json` pour la synchroniser avec les données), et les données durables pour la future appli (`course.json`, `positions.json.gz`, `circuit.json`, `analyse.json`, `telemetrie.json.gz`, `pilotage.json`). À garder : c'est ce qui reste quand le replay n'est plus lisible. `courses\index.json` liste toutes les courses. Aucune vidéo n'est jamais supprimée, sauf l'originale de la course entière une fois sa version compressée vérifiée. |
| `semaines\<clé>\` | Bilan de chaque semaine de course (même circuit, même voiture) : `semaine.json`, recalculable à volonté (voir [docs/format-semaine.md](docs/format-semaine.md)). |
| `spectateur\<course>-<pilote>\` | La course d'un autre pilote, à partir d'un replay enregistré en spectateur ou de l'une de mes courses (`python -m iretro.spectator`) : mêmes fichiers qu'une course, jamais mêlés aux miennes. |
| `circuits\<id>\` | Découpage de référence de chaque circuit en virages (`decoupage.json`), repris d'une course à l'autre ; noms des virages modifiables à la main. |
| `replays\` | Copie archivée de chaque replay `.rpy` (l'original d'iRacing n'est pas touché). |
| `lot\` | Lot du soir : `etat.json` (où en est chaque replay) et `journal\` (ce qui s'est passé chaque soir). |
| `etat\` | Copie des réglages d'affichage d'iRacing pendant un traitement (vide le reste du temps). |
| `diagnostics\` | Rapports des scripts de test (pilotage du replay, arbre de l'appli iRacing) et leur clip d'essai. |
| `demo\` | Démo du montage sans iRacing. |
| `logs\` | Enregistreur de secours (non utilisé par défaut). |

La capture native d'iRacing écrit d'abord dans `Documents\iRacing\videos\` ; l'outil en retire aussitôt chaque fichier pour le ranger ci-dessus. Rien n'est écrit dans le dossier du code. Pour un autre emplacement, voir Configuration ci-dessous.

## Configuration

Aucun chemin n'est écrit dans le code : tout se règle dans un seul fichier, `config.toml`, rangé hors du dossier du code pour qu'une mise à jour ne le touche pas : `%APPDATA%\iRacingRetro\config.toml` (Linux : `~/.config/iRacingRetro/config.toml`). Il est créé au premier lancement à partir du modèle commenté [config.exemple.toml](config.exemple.toml) ; s'il existait un ancien `config.toml` à la racine de ce dossier, ses réglages y sont repris (l'ancien n'est plus lu ensuite et peut être supprimé), et le dossier `..\iRacingRetro\` y est fixé s'il existe, pour que les courses déjà produites restent où elles sont. Sans réglage, les valeurs par défaut conviennent : sorties dans `..\iRacingRetro\`, replays et vidéos d'iRacing dans le vrai dossier Documents (même déplacé dans OneDrive), ffmpeg du PATH, capture en 60 i/s, caméra Chase pour la course entière, seuils du lot du soir.

```
python -m iretro.config                  la configuration effective, le fichier lu et d'où vient chaque valeur
```

Dans le fichier, décommenter seulement ce qui change. Une variable d'environnement (`IRETRO_DIR`, `IRETRO_REPLAY_DIR`, `IRETRO_FFMPEG`...) prime sur le fichier, et une option de la ligne de commande sur les deux. `IRETRO_CONFIG` désigne un autre fichier, `IRETRO_CONFIG_DIR` un autre dossier de réglages (les tests s'en servent pour ne jamais toucher au vrai).

## Installation (une fois, sous Windows)

1. Installer Python 3.11 ou plus récent depuis python.org (cocher « Add python.exe to PATH »).
2. Dans un terminal ouvert dans ce dossier :
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Dans iRacing, options graphiques : activer la capture vidéo et d'écran.

## Soirée de test technique

### Pilotage d'un replay (10 minutes, sans casque)

1. Lancer iRacing, ouvrir le replay d'une course (Replays, bouton Launch).
2. Dans le terminal : `python -m iretro.probe_replay`
3. Ne pas toucher au clavier ni à la souris pendant le test (environ 2 minutes).
4. Le rapport et la courte vidéo d'essai s'écrivent dans `iRacingRetro\diagnostics\`.

## Ouvrir un replay sans clic

L'application iRacing doit être installée et connectée à ton compte ; le simulateur doit être fermé.

```
python -m iretro.launch_replay              # le replay le plus récent de Documents\iRacing\replay
python -m iretro.launch_replay "nom.rpy"    # un replay précis
python -m iretro.launch_replay --liste      # la liste des replays
```

Le script démarre l'application iRacing si besoin, ouvre sa page Replays, trouve la ligne du fichier (recherche, puis page par page) et active son bouton Launch via l'interface d'accessibilité de Windows, puis attend que le simulateur ait chargé le replay. L'écran éteint se rallume, car l'application n'affiche rien sans lui ; la session Windows ne doit pas être verrouillée. Le jeu s'ouvre toujours à l'écran : si l'application est réglée sur le casque VR (OpenXR…), elle passe sur Monitor le temps de le lancer, puis ton choix revient, même si le programme est arrêté net. Si rien ne prouve que le jeu s'ouvre à l'écran, il est refermé et rien n'est filmé (`python -m iretro.iracing.display_mode` dit ce que l'application et le jeu indiquent). En cas d'échec, `python -m iretro.launch_replay --arbre` enregistre ce que le script voit de l'application dans `iRacingRetro\diagnostics\`.

## Rétrospective complète en une commande

```
python -m iretro.retro "oulton_park8.rpy"
```

Ouvre le replay, le lit en x16 pour extraire les données (`iretro.scan_replay`), calcule les événements de la course (`iretro.events`) et en choisit les moments forts (`iretro.highlights`), filme la course une seule fois avec la capture native d'iRacing (`iretro.course_entiere`), découpe les moments dans cette vidéo puis monte la vidéo dans `iRacingRetro\videos\<replay>.mp4`. Les données de travail vont dans `iRacingRetro\courses\<replay>\`. Ne rien toucher pendant que ça tourne.

Une fois la capture finie (ou en cas d'erreur), la chaîne referme iRacing elle-même, avant le montage. Elle ne ferme que ce qu'elle a ouvert : une application ou un simulateur déjà ouverts avant le lancement restent ouverts (c'est le cas avec `--deja-ouvert`), et rien n'est fermé si une voiture est en piste. `--garder-iracing` laisse tout ouvert.

`--sans-capture` ne filme pas (données et moments seulement). `--reprendre` saute ce qui est déjà fait (utile après un échec).

## Lot du soir

```
python -m iretro.lot --simulation     ce qui serait fait ce soir, sans rien lancer
python -m iretro.lot                  traiter les nouveaux replays
python -m iretro.lot --eteindre       ... puis éteindre le PC
python -m iretro.lot --etat           où en est chaque replay
```

Pour chaque nouveau replay (modifié depuis le dernier lot, ou depuis minuit le premier soir), du plus ancien au plus récent : copie du `.rpy` dans `iRacingRetro\replays\`, rétrospective habituelle, course entière filmée puis recompressée en HEVC sur la carte graphique (`course_entiere-hevc.mp4`, environ 10 fois plus léger, quasi identique à l'œil ; une fois vérifiée, elle remplace l'originale, sauf avec `--garder-original`), puis extraction des données pour l'appli (`iretro.course_data`). Chaque course tourne dans un processus à part : si elle plante ou dépasse 4 h, iRacing est refermé et le lot passe à la suivante. Une course ratée est retentée les soirs suivants en reprenant là où elle s'était arrêtée (3 essais au plus). `--replay "nom.rpy"` force un replay précis. À la fin, le lot remet à jour les données périmées des autres courses, sauf avec `--sans-rattrapage`.

Sécurités : si le simulateur est ouvert au lancement (course en cours), le lot attend qu'il soit fermé, 2 h au plus, sans jamais le fermer. Le lot s'arrête sous 30 Go libres, sans rien supprimer. Avec `--eteindre`, le PC ne s'éteint que si le lot a eu des replays à traiter, avec 5 minutes pour annuler (`shutdown /a` dans un terminal).

### Chaque soir, automatiquement

```
python -m iretro.planification installer --heure 23:30 --eteindre
python -m iretro.planification etat      la tâche et sa prochaine exécution
python -m iretro.planification lancer    la lancer tout de suite pour essayer
python -m iretro.planification retirer
```

Crée une tâche « iRacingRetro\Lot du soir » dans le Planificateur de tâches de Windows. Elle ne tourne que si ta session est ouverte, et ne filme que si elle n'est pas verrouillée (le lot pilote l'application iRacing à l'écran) ; une console « Lot du soir iRacing » s'ouvre pendant le traitement, la fermer arrête le lot. Le PC doit être allumé à l'heure prévue ; il ne se met pas en veille avant la fin. La tâche lance `python -m iretro.lot` avec le Python qui l'a programmée (lancer la commande avec celui du `.venv`), depuis ce dossier ; la page Analyses de l'appli la programme de la même façon. Après une mise à jour qui déplace le code, la reprogrammer (réenregistrer les réglages de la page Analyses suffit).

## Capturer en fond sur un écran virtuel (16/9)

Avec un écran virtuel, iRacing s'ouvre en fenêtre sans bordure sur un écran invisible : la capture sort en 16/9 (1920x1080, 60 i/s) et le PC reste utilisable pendant le traitement. Le pilotage passe par le SDK, iRacing n'a pas besoin d'être au premier plan.

1. Installer le pilote une fois : `winget install --id VirtualDrivers.Virtual-Display-Driver -e` (accepter la fenêtre administrateur).
2. Régler un seul écran en 1920x1080 à 60 Hz dans `C:\VirtualDisplayDriver\vdd_settings.xml`, posé à droite de l'écran principal, sans en faire l'écran principal.
3. Vérifier : `python -m iretro.ecran_capture` liste les écrans et celui qui servira.

Ensuite `iretro.retro` s'en sert tout seul : juste avant d'ouvrir le simulateur, il garde une copie de `rendererDX11Monitor.ini` et `app.ini` (dans `iRacingRetro\etat\ini-origine\`), y règle le placement sur l'écran virtuel et la capture en 60 i/s (`IMAGES_PAR_S` dans `iretro/ecran_capture.py`), puis remet les fichiers d'origine une fois iRacing fermé. Si un traitement a été interrompu, la copie est remise au lancement suivant. La capture vidéo d'iRacing (`vidCaptureEnable`) est activée de la même façon, puis remise comme avant. Sans écran virtuel 16/9, c'est le seul réglage changé. `--ecran principal` force les réglages habituels.

L'application iRacing (celle où l'on clique sur Launch) s'ouvre elle aussi directement sur l'écran virtuel : la position de sa fenêtre (`windowState` de `%APPDATA%\iracing-electron\config.json`) y est réglée avant son démarrage, puis le fichier est remis octet pour octet une fois l'appli fermée (gardien et RunOnce en filet, comme pour le son). En plus, une garde renvoie aussitôt sur l'écran virtuel toute fenêtre d'iRacing qui apparaîtrait ailleurs, et rend le premier plan à ta fenêtre. `python -m iretro.fenetres_ui` vérifie la garde sans iRacing ; `--remettre-appli` remet la position d'origine à la main.

L'écran virtuel n'existe que pendant le filmage : `iretro.retro` le fait apparaître avant d'ouvrir le simulateur et le retire une fois iRacing fermé. Après un plantage ou une coupure, un gardien ou l'ouverture de session suivante le retire. `python -m iretro.ecran_capture --essai` le vérifie sans iRacing. L'appli le retire aussi à son lancement s'il en reste un d'une ancienne version. `--retirer` le retire à la main. Si le réglage d'origine plaçait la fenêtre d'iRacing hors de tes écrans, elle est ramenée sur l'écran principal (copie d'avant dans `iRacingRetro\etat\ini-avant-reparation\`). Pendant le filmage, la souris est tenue sur les vrais écrans (`iretro/souris.py`) : elle ne peut pas glisser sur cet écran invisible.

## Son pendant la capture (sans l'entendre)

La capture native d'iRacing enregistre ce que joue la **sortie audio par défaut** de Windows (essais du 19/12 : couper iRacing dans le mélangeur, ou l'envoyer vers une autre sortie, donne une vidéo muette). Pour que le son soit enregistré sans sortir dans les enceintes, et sans toucher au son du reste du PC :

1. Installer une fois la sortie audio virtuelle gratuite **VB-CABLE** (vb-audio.com/Cable, pilote signé). Après l'installation, vérifier que ta sortie par défaut n'a pas changé (l'installeur prend parfois sa place).
2. C'est tout : `iretro.retro` envoie le simulateur, et lui seul, sur « CABLE Input » le temps du traitement (réglage « sortie par application » de Windows, comme dans Paramètres > Son > Volume des applications, posé dès que le simulateur ouvre son son), enregistre cette sortie pendant chaque capture (`iretro.enregistreur_son`) et remet le son dans chaque clip et dans la course entière.

Synchro : la capture d'iRacing démarre avec un retard variable (jusqu'à 1,3 s) qu'il ne signale pas. Chaque capture démarre donc un peu plus tôt sur une caméra « repère », puis passe sur la caméra prévue à un instant connu ; cette coupe, retrouvée dans la vidéo (`iretro.synchro`), date la première image : le son est recalé à environ 20 ms près, et `debut_s` (temps de session de la 1re image) est juste aussi.

Quand tu joues, rien ne change : ta sortie par défaut n'est jamais modifiée, et le simulateur est rendu juste avant d'être fermé à la sortie que tu lui avais choisie dans Windows (celle par défaut sinon). Un appareil choisi dans les options d'iRacing est mis de côté le temps du filmage, puis remis (`iretro/depart_sim.py`). Si rien ne s'entend sur la sortie virtuelle, la vidéo garde le son de la capture d'iRacing et le journal le dit. Windows ne laisse changer ce réglage que pendant que le simulateur tourne : après un plantage, un gardien attend donc le prochain lancement d'iRacing pour le remettre aussitôt, et si le PC est coupé net, une entrée « RunOnce » de Windows relance ce gardien à l'ouverture de session suivante. À la main : `python -m iretro.son_capture --remettre`.

`python -m iretro.son_capture` montre la sortie virtuelle trouvée. `python -m tests.essai_capture` essaie pour de vrai toute la capture, son compris (une douzaine de minutes, il faut une course déjà filmée). `python -m iretro.controle_son DOSSIER_DE_LA_COURSE` mesure le calage du son sur l'image, d'après le bruit du moteur et le régime de la télémétrie ; le lot le fait après chaque course filmée et l'écrit dans son journal. Sans VB-CABLE, rien n'est changé et le son sort dans les enceintes. `IRETRO_SORTIE_SON` impose une autre sortie virtuelle (morceau de son nom).

## Détection des moments forts

`python -m iretro.highlights trace.jsonl.gz` lit les données d'une course et écrit la liste horodatée des moments forts (départ, dépassements, batailles, incidents, incidents évités, arrivée serrée, action en sortie des stands), avec score, caméra suggérée et clips à capturer. Détails et format : [docs/moments-forts.md](docs/moments-forts.md).

Pour essayer sans iRacing : `python -m iretro.simulate course.jsonl.gz` puis `python -m iretro.highlights course.jsonl.gz`.

## Montage vidéo

Assemble les clips capturés en une rétrospective (overlay position, tour et écarts, ralentis, fondus, un chapitre par moment). Le format du plan de montage est décrit dans [docs/format-montage.md](docs/format-montage.md).

1. Installer ffmpeg une fois : `winget install Gyan.FFmpeg`, puis rouvrir le terminal.
2. Essai sans iRacing, avec des clips factices : `python -m iretro.montage_demo --monter`. La vidéo s'écrit dans `iRacingRetro\demo\retro.mp4`.
3. Sur un vrai plan : `python -m iretro.montage plan.json -o retro.mp4` (taille native des captures ; `--resolution 1080p` pour du 16:9).
4. Depuis la détection : `python -m iretro.plan_montage moments.json DOSSIER_DES_CLIPS --monter` construit le plan à partir de `moments.json` et des clips `c01.mp4`, `c02.mp4`..., puis lance le montage.


## Données de chaque course

```
python -m iretro.course_data iRacingRetro\courses\<nom du replay>
```

Écrit, sans iRacing, le jeu de données durable de la course : métadonnées (circuit, voiture, série, semaine, conditions, SOF estimé), résultat, tours et secteurs de toutes les voitures, tour théorique, moments forts (y compris ceux écartés de la vidéo), liens vers les clips, la vidéo de la course entière et le replay archivé, positions de toutes les voitures et tracé reconstitué du circuit. Le lot du soir l'appelle tout seul. Chaque fichier note la version d'iRacing qui a produit les données, et la lecture tolère les mises à jour d'iRacing (champ manquant, nouveau ou renommé). Format et versions : [docs/format-course.md](docs/format-course.md). Tous les formats de données, leurs versions et leurs schémas JSON : [docs/formats.md](docs/formats.md) (module `iretro/formats/`).

## Analyse de performance

```
python -m iretro.perf iRacingRetro\courses\<nom du replay>
```

Lit les données extraites (sans iRacing) et écrit `analyse.json` : circuit découpé en virages, temps de chaque passage dans chaque virage, régularité, et comparaison virage par virage aux autres pilotes de ma classe (points forts, points faibles, rang dans chaque virage). Chaque passage dit où le revoir dans la course entière et les clips. Le lot du soir la lance après l'extraction. Pour essayer sans iRacing : `python -m iretro.perf.synthetique` puis la commande affichée. Format : [docs/format-analyse.md](docs/format-analyse.md).

## Temps perdu face à un pilote plus rapide

```
python -m iretro.reference iRacingRetro\courses\<nom du replay>
```

Prend dans la course analysée un pilote environ 1 s plus rapide au tour, sur la même voiture, et écrit dans `reference_gap.json` le temps perdu face à lui dans chaque virage. Format : [docs/format-reference.md](docs/format-reference.md).

## Lancer l'appli

Double-clic sur `lancer-appli.bat` (Linux : `./lancer-appli.sh`) : démarre le serveur des données (port 8765) et l'interface (port 5173), puis ouvre http://localhost:5173 dans le navigateur. Les deux tournent en arrière-plan, sans fenêtre console ; leurs messages vont dans `iRacingRetro\logs\lanceur-*.log`. `npm ci` ne se lance que si `app\node_modules` manque.

```
lancer-appli.bat                 démarrer (si c'est déjà démarré, rouvre seulement la page)
arreter-appli.bat                tout arrêter (ou : lancer-appli.bat --arreter)
python -m iretro.lancer --etat   dit si ça tourne ; --sans-navigateur pour ne pas ouvrir la page
```

Le lanceur refuse de démarrer si un des deux ports est déjà pris par un autre programme, et dit clairement si Python ou Node manque. Il n'arrête que ce qu'il a lui-même démarré.

## Tests

Sous Windows comme sous Linux, avec ffmpeg dans le PATH :

```
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -n auto --dist loadfile
```

L'intégration continue (GitHub Actions) lance toute la suite sous Windows et Linux à chaque PR et à chaque push sur `main`. Un test qui a besoin de Windows se marque `@pytest.mark.windows`, un test qui a besoin d'iRacing lancé `@pytest.mark.iracing` (sauté sauf si `IRETRO_IRACING=1`) : tout le reste doit passer partout.

## Télémétrie de ma voiture (pédales, volant)

```
python -m iretro.telemetrie iRacingRetro\courses\<nom du replay>
python -m iretro.telemetrie iRacingRetro\courses\<nom du replay> --comparer V3
```

Lit, sans iRacing, les fichiers `.ibt` qu'iRacing enregistre pendant que je roule (`Documents\iRacing\telemetry\`, enregistrement automatique avec `irsdkEnableDisk=1` dans `app.ini`) : accélérateur, frein, volant, rapport et vitesse à 60 Hz. Les rattache à la course et à ses tours, les découpe avec les mêmes virages que l'analyse de performance, et écrit `telemetrie.json.gz` (les voies utiles, durables même si le `.ibt` disparaît) et `pilotage.json` (point de freinage, pression, vitesse mini, remise des gaz de chaque passage, et dans chaque virage mon meilleur passage comparé au pire). `--comparer V3` affiche ce qui distingue les deux, `--ibt fichier.ibt` analyse une séance d'essais seule. Le lot du soir la lance après l'analyse de performance. Pour essayer sans iRacing : `python -m iretro.telemetrie.synthetique` puis la commande affichée. Format : [docs/format-telemetrie.md](docs/format-telemetrie.md).

## Enregistreur (secours uniquement)

`iretro/logger.py` collecte des données pendant une course. Il n'est **pas** utilisé par défaut : rien de l'outil ne doit tourner pendant une course en VR. Toutes les données viennent du replay, lu en accéléré après la course. L'enregistreur ne servira que si le test montre qu'une donnée indispensable manque dans le replay, et seulement après accord.
