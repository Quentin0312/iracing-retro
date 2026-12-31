# Page « Analyses » : réglages et vue

Deux contrats pour la page **Analyses** de l'appli (ce que le PC analyse, ce qui attend, l'historique,
l'analyse de chaque nuit). Vocabulaire de l'appli : « analyse » (jamais « traitement », « lot »,
« replay »). Les clés sont en anglais, les textes en français sont écrits par l'appli.

## `lot/analysis_settings.json` : l'analyse de chaque nuit

Format `iretro.analysis-settings`, version **1.1**. Schéma :
[schemas/analysis-settings.schema.json](schemas/analysis-settings.schema.json). Écrit par le serveur
local (`POST /api/analyses/settings`), lu par lui (`iretro.analyses_view`). Sous Windows, chaque
enregistrement reprogramme aussi la tâche (`iretro.planification.appliquer`).

```json
{"format": "iretro.analysis-settings", "version": "1.1", "nightly": true, "time": "00:00", "shutdown": true, "since": "2026-12-20T18:04:00"}
```

- `nightly` : analyser chaque nuit (la tâche programmée existe) ;
- `time` : heure de lancement, `HH:MM` ;
- `shutdown` : éteindre le PC à la fin (`--eteindre`, avec 5 minutes pour annuler) ;
- `since` (1.1) : depuis quand `nightly` et `time` ont cette valeur. Les nuits d'avant ne sont jamais
  dites sautées. Absent (1.0) : la date du fichier. Remis à maintenant par « Supprimer toutes les données ».

Sans fichier : `nightly` faux, `time` `00:00`, `shutdown` faux.

## Vue `iretro.analyses-view` (réponse de `GET /api/analyses`)

Version **1.5** (1.1 : `running.step` ; 1.2 : `running.stopping` ; 1.3 : `moving` ; 1.4 : `history[].missed` et `can_retry` ; 1.5 : étape `plus_rapide`, `running.ready_at` peut être `null`). Schéma : [schemas/analyses-view.schema.json](schemas/analyses-view.schema.json). Pas un
fichier : calculée par `iretro/analyses_view.py` à chaque demande (rapide), à partir de `lot/etat.json`
(où en est chaque replay, pas encore versionné : chaîne de capture), des réglages ci-dessus, de la liste
des replays d'iRacing et de l'espace disque.

| Champ | Contenu |
|---|---|
| `can_run` | Vrai sur le PC Windows seulement : sous Linux la page montre l'historique mais ne lance rien |
| `moving` | Le dossier des données se déplace (page Réglages) : aucune analyse ne se lance pendant ce temps |
| `disk` | `free_gb`, et `races_left` : combien de courses tiennent encore (taille moyenne des 20 dernières) |
| `running` | L'analyse en cours (le verrou du lot existe) : course (`id` `null` entre deux courses), `step` (l'étape réelle écrite par le lot dans `lot/etat.json` : `id`, `index`, `count` ; `null` entre deux étapes), `progress` (d'après les étapes réelles, pondérées par leur part habituelle, filmer étant de loin le plus long ; d'après la durée habituelle tant que le lot n'a rien écrit), `ready_at` (`null` si elle est déjà prête : le lot filme encore le tour du plus rapide, étape `plus_rapide`, avec une barre à elle), `stopping` (arrêt demandé, le lot termine proprement l'étape en cours) ; `null` sinon |
| `queue` | Ce que le prochain lot prendrait (mêmes règles que `iretro.lot`), du plus ancien au plus récent, avec l'heure où chaque course sera prête |
| `auto` | Les réglages, `next_run` (prochain passage) et `ready_at` (heure où tout sera prêt) |
| `history` | Une entrée par nuit (10 au plus) : ses courses, prêtes ou en échec, avec `reason` (`copy`, `filming`, `compression`, `data`, `unknown` : l'appli le dit en clair, jamais l'étape interne), `will_retry` et `can_retry` (abandonnée, mais iRacing a encore son replay : le bouton Réessayer). `missed` : l'analyse prévue n'a pas démarré alors qu'une course attendait |

Durée d'une analyse = médiane de celles déjà faites sur ce PC (35 min tant qu'aucune n'est faite). Le
circuit d'une course en attente est reconnu d'après le nom du replay et les circuits de mes courses
déjà analysées (`null` sinon).

Nuit sautée (`missed`) : aucun lot n'a tourné entre l'heure prévue (15 min de marge) et midi, d'après les
journaux du lot (`batch_state.runs`), et une course déjà courue attendait. Le PC était éteint, en veille ou
la session Windows fermée. Rien ne se rattrape tout seul au réveil du PC : ce serait au moment où
Quentin s'installe pour courir. Pas encore dits : iRacing resté ouvert plus de 2 h, disque plein (le lot
a démarré, puis renoncé).

Limite connue : `lot/etat.json` ne garde que le dernier essai de chaque replay ; une course reprise
avec succès n'apparaît donc que dans la nuit de sa réussite, pas dans celle de son échec.

## Historique des versions

- `iretro.analysis-settings` 1.1 : `since`.
- 1.0 : première version.
