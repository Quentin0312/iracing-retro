# Fichiers du lot de nuit (`lot/etat.json`, `replay.json`, verrou, demande d'arrêt)

Le lot (`iretro.lot`) et la page Analyses se parlent par ces fichiers, jamais par des imports :
le serveur les lit et les écrit par **`iretro.batch_state`**, l'interface publique du lot (état,
verrou, demande d'arrêt, règle qui choisit les courses), qui passe par `iretro.formats`.

## L'état du lot (`lot/etat.json`)

Format `iretro.batch-state`, version **1.3** ([schéma](schemas/batch-state.schema.json)), écrit
après chaque étape (`essai.json` à la place pour un essai court, même format) :

```json
{"format": "iretro.batch-state", "version": "1.3",
 "dernier_lot": "2026-12-20T20:59:00",
 "replays": {
  "rf_1600_oulton_park8.rpy": {
   "statut": "fait", "essais": 1, "dernier_essai": "2026-12-20T21:00:12", "duree_min": 34.6,
   "etapes": {"archive": "ok", "retro": "ok", "course": "ok", "compression": "ok",
              "extraction": "ok", "analyse": "ok", "comparaison": "ok", "telemetrie": "ignoree", "evenements": "ok", "plus_rapide": "ok"},
   "progress": {"current": null, "current_since": null, "finished": {"archive": "2026-12-20T21:01:02"}}
  }}}
```

- `dernier_lot` : début du dernier lot complet (heure locale, sans fuseau) ; un replay modifié
  depuis est « nouveau ». Après un lot d'un seul replay (`--replay`), la date avance jusqu'au plus ancien
  replay nouveau resté en attente (ou au début du lot s'il n'en reste aucun). `null` avant le premier lot (on prend alors depuis minuit).
- Clé de `replays` : le **nom de course**. C'est le nom du fichier du replay, sauf quand iRacing a
  réutilisé ce nom pour une autre course (l'ancien fichier effacé) : la nouvelle prend alors la date du
  fichier, `rf_1600_oulton_park-20261221-203000.rpy`, comme sa copie dans `replays/`. Le dossier de la
  course suit ce nom. `batch_state.identify` en décide, d'après la taille et l'empreinte de `replay.json`.
- Un replay choisi mais pas traité (arrêt demandé, plus assez de place) a une entrée vierge
  (`{"essais": 0, "etapes": {}}`) : il reste à analyser même si `dernier_lot` avance.
- `statut` : `en_cours`, `fait`, `echec` (retenté au lot suivant tant qu'il reste des essais,
  réglage `[lot] max_essais`), `abandonne`, `spectateur` (ma voiture n'y roule pas : replay
  enregistré en spectateur, ou course rejointe seulement pour la regarder ; il sort de la file sans être retenté ni
  montré dans l'historique ; 1.1),
  `sans_course` (séance d'essais libres ou de qualification seule, ou session quittée avant le départ : écarté de la même façon ; 1.2),
  `doublon` (course déjà filmée depuis un autre fichier de replay, voir « La même course dans deux replays » : écarté de la même façon ; 1.3). `erreur` : la cause du dernier échec. Un `en_cours` sans
  lot vivant (verrou absent ou pid disparu) vient d'un lot mort en route : le lot suivant remet en
  ordre ce qu'il a laissé, le passe en `echec` (« lot arrêté net pendant … ») et le reprend. Il remet aussi en ordre
  une lecture du plus rapide (`iretro.seen_laps`) tuée net, que `etat/seen-laps.json` signale : iRacing refermé,
  réglages et caméras remis, films effacés. Un iRacing rouvert depuis est à Quentin : il reste ouvert.
- `etapes` : `ok`, `echec`, `ignoree` (sans objet) ; `module absent` ne s'écrit plus, mais un état
  ancien peut le contenir pour l'extraction. `evenements` (events.json, dernière étape) n'existe
  que depuis le 21/12 : un état plus ancien ne l'a pas, l'étape est alors faite au lot suivant ; de même `comparaison`
  (reference_gap.json), depuis le 24/12, et `tour` (driven_lap.json, seulement après une télémétrie `ok`), depuis le 30/12.
- `plus_rapide` (seen_laps.json et la vidéo de son tour, `iretro.seen_laps`), depuis le 31/12 : faite une fois **toutes** les courses du
  lot analysées, car elle rouvre iRacing un quart d'heure pour chacune. La course est déjà `fait` et le reste : ratée, arrêtée ou coupée
  net, l'étape manque seulement (`echec`). `ignoree` s'il n'y a personne à lire (aucun plus rapide sur ma voiture, piste mouillée, pas
  assez de mes tours). Elle ne se rattrape pas sur les courses déjà analysées.
- Les clés d'origine restent en français (pas de renommage hors version majeure).

Historique : 1.3, statut `doublon` ; 1.2, statut `sans_course` ; 1.1, statut `spectateur`. Avant la 1.0 versionnée, le fichier notait `"version": 1` sans champ `format` ; il se
lit tel quel (`legacy_unnamed`) et prend le champ `format` à sa prochaine écriture.

### La même course dans deux replays

iRacing numérote chaque session (`SubSessionID`) et je n'y ai qu'une voiture : `iretro.same_race` reconnaît ainsi la
course d'un replay, quel que soit le nom du fichier, une fois le replay lu (2 minutes) et avant de filmer.

- **Enregistrée deux fois** (en sortant de la voiture, puis en quittant la session) : la vidéo de l'autre course montre
  déjà tout ce que ce replay montre de ma course. Il est écarté (`doublon`). Le relevé le plus long des deux sert aux
  deux : si je suis parti avant les autres, le replay enregistré en dernier a leur arrivée et les résultats définitifs, et
  les données de la course déjà filmée sont refaites avec lui à la fin du lot.
- **Rejointe après une coupure**, ou premier enregistrement fait en pleine course : aucune vidéo ne montre tout. Les deux
  replays sont filmés et analysés, chacun dans son dossier, et le journal le dit. [La semaine](format-semaine.md) n'y
  compte qu'une course. Mes courses en montre deux.
- **Rejointe seulement pour la regarder** (ma voiture absente, ou jamais sortie de son stand) : rien de moi à montrer, le
  replay est écarté (`spectateur`).
- Sans numéro de session (hors ligne), ou si l'autre vidéo manque, est coupée ou n'est pas datée : filmée, comme n'importe quelle course.

### Avancement d'une analyse en cours (`progress`)

La page Analyses lit `replays.<nom>.progress` pour montrer le vrai avancement.

```json
"progress": {
  "current": "compression",
  "current_since": "2026-12-20T21:14:03",
  "finished": {"archive": "2026-12-20T20:41:10", "capture": "2026-12-20T21:14:02"}
}
```

- `current` : étape en cours, `null` entre deux étapes ou une fois le replay fini.
- `current_since` : heure locale (ISO, sans fuseau) où elle a commencé, `null` si `current` l'est.
- `finished` : heure de fin de chaque étape terminée (réussie ou non : le résultat est dans `etapes`).
- Étapes, dans l'ordre : `archive`, `capture` (course entière, d'où sont découpés les moments),
  `compression`, `extraction`, `analyse`, `telemetrie`. Une étape sans objet (course entière
  désactivée, extraction échouée) est absente de `finished` ou notée aussitôt finie. L'étape
  `evenements` (quelques secondes) n'a pas d'entrée à elle : elle est comptée dans `telemetrie`, comme `tour`, et `comparaison` dans `analyse`.
- `plus_rapide` s'y ajoute à la fin du lot, sur une course déjà `fait` (`batch_state.FASTEST_STEP`).
- `progress` est remis à zéro au début de chaque essai. Le statut du replay (`statut` : `en_cours`,
  `fait`, `echec`, `abandonne`, `spectateur`, `sans_course`, `doublon`) et `etapes` (résultat de chaque étape) restent inchangés.

## Le verrou du lot (`lot/lot.verrou`)

Présent tant qu'un lot tourne, lu par `batch_state.read_lock` ; abandonné au-delà de 12 h ou quand le processus `pid` n'existe plus (lot arrêté ou planté) :

```json
{"pid": 4242, "started": "2026-12-20T20:59:00", "replays": ["rf_1600_oulton_park8.rpy"]}
```

- `replays` : ce que ce lot va traiter, dans l'ordre. Tant qu'il n'en a commencé aucun (il démarre, ou
  attend qu'iRacing soit fermé), la page Analyses montre le premier en cours.
- Un verrou d'avant ce changement ne contient que le pid : `started` et `replays` sont alors inconnus.
- Il est vérifié puis posé d'un seul tenant (un fichier vide du dossier temporaire, que le système verrouille
  le temps de l'opération) : de deux lots lancés au même moment, un seul démarre.

## Les journaux (`lot/journal/AAAA-MM-JJ_HHMM.log`)

Un par lot, nommé par son heure de départ. `batch_state.runs` en tire quels lots ont tourné et quand (jamais
leur contenu) : c'est ce qui dit à la page Analyses qu'une nuit a été sautée.

## La demande d'arrêt (`lot/arret.demande`)

Posé par le bouton Arrêter de la page Analyses (`POST /api/analyses/stop`). Le lot le regarde chaque
seconde : il envoie CTRL+BREAK à l'étape en cours (KeyboardInterrupt dans la chaîne, qui referme iRacing et
remet son et écran ; arrêt net au-delà de 2 min), remet l'entrée de la course telle qu'avant le lot,
n'en commence aucune autre, n'éteint pas le PC, puis efface le fichier. Pendant l'étape `plus_rapide`, la course reste `fait`. Un fichier resté d'avant est effacé
au démarrage du lot suivant.

## La copie archivée du replay (`courses/<course>/replay.json`)

Format `iretro.replay-archive`, version **1.0** ([schéma](schemas/replay-archive.schema.json)),
écrit par le lot quand il copie le replay dans `replays/` (l'original n'est jamais touché), lu par
l'extraction (`course.json`, bloc `replay`).

```json
{"format": "iretro.replay-archive", "version": "1.0", "replay": "rf_1600_oulton_park8.rpy",
 "replay_archive": "replays/rf_1600_oulton_park8.rpy", "origine": "<dossier des replays>/rf_1600_oulton_park8.rpy",
 "taille": 31457280, "sha256": "<64 caractères hexadécimaux>", "archive_le": "2026-12-20T21:00:40"}
```

Réécrit seulement si la copie change (autre contenu ou autre nom). Les premiers fichiers notaient
`"version": 1` sans champ `format` : ils se lisent tels quels.
