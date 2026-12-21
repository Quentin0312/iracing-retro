# Page « Analyses » : réglages et vue

Deux contrats pour la page **Analyses** de l'appli (ce que le PC analyse, ce qui attend, l'historique,
l'analyse de chaque nuit). Vocabulaire de l'appli : « analyse » (jamais « traitement », « lot »,
« replay »). Les clés sont en anglais, les textes en français sont écrits par l'appli.

## `lot/analysis_settings.json` : l'analyse de chaque nuit

Format `iretro.analysis-settings`, version **1.0**. Schéma :
[schemas/analysis-settings.schema.json](schemas/analysis-settings.schema.json). Écrit par le serveur
local (`POST /api/analyses/settings`), lu par lui (`iretro.analyses_view`). Sous Windows, chaque
enregistrement reprogramme aussi la tâche (`iretro.planification.appliquer`).

```json
{"format": "iretro.analysis-settings", "version": "1.0", "nightly": true, "time": "00:00", "shutdown": true}
```

- `nightly` : analyser chaque nuit (la tâche programmée existe) ;
- `time` : heure de lancement, `HH:MM` ;
- `shutdown` : éteindre le PC à la fin (`--eteindre`, avec 5 minutes pour annuler).

Sans fichier : `nightly` faux, `time` `00:00`, `shutdown` faux.

## Vue `iretro.analyses-view` (réponse de `GET /api/analyses`)

Version **1.3** (1.1 : `running.step` ; 1.2 : `running.stopping` ; 1.3 : `resettable`). Schéma : [schemas/analyses-view.schema.json](schemas/analyses-view.schema.json). Pas un
fichier : calculée par `iretro/analyses_view.py` à chaque demande (rapide), à partir de `lot/etat.json`
(où en est chaque replay, pas encore versionné : chaîne de capture), des réglages ci-dessus, de la liste
des replays d'iRacing et de l'espace disque.

| Champ | Contenu |
|---|---|
| `can_run` | Vrai sur le PC Windows seulement : sous Linux la page montre l'historique mais ne lance rien |
| `disk` | `free_gb`, et `races_left` : combien de courses tiennent encore (taille moyenne des 20 dernières) |
| `running` | L'analyse en cours (le verrou du lot existe) : course (`id` `null` entre deux courses), `step` (l'étape réelle écrite par le lot dans `lot/etat.json` : `id`, `index`, `count` ; `null` entre deux étapes), `progress` (d'après les étapes réelles, pondérées par leur part habituelle, filmer étant de loin le plus long ; d'après la durée habituelle tant que le lot n'a rien écrit), `ready_at`, `stopping` (arrêt demandé, le lot termine proprement l'étape en cours) ; `null` sinon |
| `queue` | Ce que le prochain lot prendrait (mêmes règles que `iretro.lot`), du plus ancien au plus récent, avec l'heure où chaque course sera prête |
| `resettable` | Combien de courses « Supprimer toutes les analyses » remettrait à analyser : celles déjà passées par l'analyse (entrée dans `lot/etat.json` ou dossier de course) dont le replay est encore dans le dossier d'iRacing |
| `auto` | Les réglages, `next_run` (prochain passage) et `ready_at` (heure où tout sera prêt) |
| `history` | Une entrée par nuit (10 au plus) : ses courses, prêtes ou en échec, avec `reason` (`copy`, `filming`, `compression`, `data`, `unknown` : l'appli le dit en clair, jamais l'étape interne) et `will_retry` |

Durée d'une analyse = médiane de celles déjà faites sur ce PC (35 min tant qu'aucune n'est faite). Le
circuit d'une course en attente est reconnu d'après le nom du replay et les circuits de mes courses
déjà analysées (`null` sinon).

Limite connue : `lot/etat.json` ne garde que le dernier essai de chaque replay ; une course reprise
avec succès n'apparaît donc que dans la nuit de sa réussite, pas dans celle de son échec.

## Historique des versions

- 1.0 : première version.
- 1.1 : `running.step`.
- 1.2 : `running.stopping`.
- 1.3 : `resettable`.
