# Avancement d'une analyse en cours (`lot/etat.json`)

Fichier de la chaîne de capture (pas encore versionné, voir `docs/formats.md`), écrit après
chaque étape. La page Analyses lit `replays.<nom>.progress` pour montrer le vrai avancement.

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
- Étapes, dans l'ordre : `archive`, `capture` (course entière, d'où sont découpés les moments ; clips à part si la prise unique est désactivée),
  `compression`, `extraction`, `analyse`, `telemetrie`. Une étape sans objet (course entière
  désactivée, extraction échouée) est absente de `finished` ou notée aussitôt finie.
- `progress` est remis à zéro au début de chaque essai. Le statut du replay (`statut` : `en_cours`,
  `fait`, `echec`, `abandonne`) et `etapes` (résultat de chaque étape) restent inchangés.

## Le verrou du lot (`lot/lot.verrou`)

Présent tant qu'un lot tourne, lu par `lot.lire_verrou` ; abandonné au-delà de 12 h ou quand le processus `pid` n'existe plus (lot arrêté ou planté) :

```json
{"pid": 4242, "started": "2026-12-20T20:59:00", "replays": ["rf_1600_oulton_park8.rpy"]}
```

- `replays` : ce que ce lot va traiter, dans l'ordre. Tant qu'il n'en a commencé aucun (il démarre, ou
  attend qu'iRacing soit fermé), la page Analyses montre le premier en cours.
- Un verrou d'avant ce changement ne contient que le pid : `started` et `replays` sont alors inconnus.

## La demande d'arrêt (`lot/arret.demande`)

Posé par le bouton Arrêter de la page Analyses (`POST /api/analyses/stop`). Le lot le regarde chaque
seconde : il envoie CTRL+BREAK à l'étape en cours (KeyboardInterrupt dans la chaîne, qui referme iRacing et
remet son et écran ; arrêt net au-delà de 2 min), remet l'entrée de la course telle qu'avant le lot,
n'en commence aucune autre, n'éteint pas le PC, puis efface le fichier. Un fichier resté d'avant est effacé
au démarrage du lot suivant.
