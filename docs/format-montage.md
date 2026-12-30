# Plan de montage (`plan.json`) et clips filmés à part (`captures.json`)

Format `iretro.montage-plan`, version **1.3** ([schéma](schemas/montage-plan.schema.json)), lu et
écrit par `iretro.formats.MONTAGE_PLAN`. Les premiers plans notaient `"version": 1` sans champ
`format` : ils se lisent tels quels. Les clés restent en français (pas de renommage hors version
majeure). 1.1 (24/12/2026) : `tours_total` sur un moment, facultatif ; rien à compléter dans un plan 1.0. 1.2 : `rythme` sur un bandeau, facultatif. 1.3 : `place_devant` et `place_derriere` sur une donnée, facultatifs.

Le plan de montage fait le lien entre la détection des moments forts, la capture et le montage :

1. la **détection** lit le replay en accéléré et écrit la liste des moments (type, début, fin, données d'overlay) ;
2. la **capture** enregistre un clip vidéo par moment (avec un peu de marge avant et après) et note le temps de session au début du clip (`clip_debut_session_s`) ;
3. le **montage** (`python -m iretro.montage plan.json`) découpe, incruste l'overlay, applique les ralentis et assemble.

Tous les temps sont en **secondes de session iRacing** (`SessionTime` du SDK), sauf mention contraire. C'est la même horloge que celle des données du replay, ce qui évite toute conversion entre détection et montage. Une exception, rare : quand le jeu s'est figé pendant la course, les instants du plan sont à l'horloge de la vidéo, sans les secondes que le replay n'a pas ([les trous du replay](format-course-entiere.md#les-trous-du-replay), `plan_montage.on_tape`). Le montage, lui, n'a rien à savoir.

## Exemple

```json
{
  "format": "iretro.montage-plan",
  "version": "1.3",
  "course": {"serie": "GT3 Fixed", "circuit": "Spa", "date": "2026-12-19", "tours_total": 12},
  "moments": [
    {
      "type": "depassement_fait",
      "titre": "Dépassement sur M. Leroy",
      "clip": "clips/m02.mp4",
      "clip_debut_session_s": 412.0,
      "debut_s": 414.0,
      "fin_s": 427.0,
      "note": "Il perdait 0,4 s par tour depuis 3 tours",
      "ralentis": [{"debut_s": 420.5, "fin_s": 422.5, "facteur": 0.5}],
      "donnees": [
        {"t": 414.0, "position": 6, "tour": 4, "ecart_devant_s": 0.4, "devant": "M. Leroy",
         "ecart_derriere_s": 1.6, "derriere": "J. Dupont"},
        {"t": 421.5, "position": 5, "tour": 4, "ecart_devant_s": 2.1, "devant": "A. Martin",
         "ecart_derriere_s": 0.1, "derriere": "M. Leroy"}
      ]
    }
  ]
}
```

Un plan complet de démonstration : `python -m iretro.montage_demo DOSSIER` (clips factices compris).

## Champs

### `course` (facultatif)

| Champ | Rôle |
|---|---|
| `tours_total` | Affiché à côté du tour en cours (« Tour 4/12 »). |
| `serie`, `circuit`, `date` | Titre du fichier vidéo (métadonnées). Tout autre champ est ignoré, et peut servir à l'historique. |

### `moments` (obligatoire, dans l'ordre de la vidéo)

| Champ | Obligatoire | Rôle |
|---|---|---|
| `clip` | oui | Vidéo capturée, chemin absolu ou relatif au plan. N'importe quelle résolution : elle est remise au format de sortie (bandes noires si le ratio diffère). Un clip sans son reçoit un silence. |
| `type` | non | `depart`, `depassement_fait`, `depassement_subi`, `bataille`, `defense`, `incident`, `incident_evite`, `sortie_piste`, `dernier_tour`, `arrivee`, `meilleur_tour`, `sortie_stand`. Donne le titre par défaut. |
| `titre` | non | Bandeau affiché 4 s en bas à gauche au début du moment, et nom du chapitre. |
| `clip_debut_session_s` | non | Temps de session de la première image du clip. Par défaut : `debut_s` (le clip commence pile au moment). |
| `debut_s`, `fin_s` | non | Partie du clip à garder. Par défaut : tout le clip. |
| `ralentis` | non | Liste de `{debut_s, fin_s, facteur}`, facteur entre 0,1 et 1 (0,5 = deux fois plus lent). La détection n'en propose que sur un choc contre un mur ou un obstacle. |
| `note` | non | Ligne sous le titre : l'adversaire, le temps perdu. |
| `bandeaux` | non | Un titre par moment du clip (`t`, `titre`, `note`), à la place de `titre` et `note`. `rythme` (`s_par_tour`, `tours`) dit l'approche de l'adversaire avant une bataille ou un dépassement : « −0,7 s/tour », mon temps au tour face au sien (rouge s'il me rattrape, vert si je le rattrape). Calculé par `highlights/pace.py` sur les passages de la ligne : au moins 2 tours de suite où l'écart fond, 0,1 s à chaque tour et 0,2 s en moyenne, sans faute de ma part ni tour à plus de 3 s. |
| `tours_total` | non | Nombre de tours de la course de ce passage, quand le plan réunit plusieurs courses ; sinon celui de `course`. |
| `donnees` | non | Échantillons d'overlay, voir ci-dessous. |

### `donnees` : échantillons d'overlay

Chaque échantillon vaut jusqu'au suivant ; il suffit d'en écrire un quand une valeur change (écrire tous les échantillons à 10 Hz fonctionne aussi, le texte n'est redessiné que s'il change à l'arrondi près). Tous les champs sauf `t` sont facultatifs : ce qui manque n'est pas affiché.

| Champ | Affichage |
|---|---|
| `t` | Temps de session de l'échantillon. |
| `position`, `tour` | En haut à gauche, le classement autour de moi du lecteur de l'appli : « Tour 4 / 12 », puis la voiture devant, moi, la voiture derrière. Quand la position change, ma ligne passe en vert (gain) ou en rouge (perte) 1,5 s. |
| `ecart_devant_s`, `devant` | La ligne du dessus : « P4  M. Leroy  0,40 ». |
| `ecart_derriere_s`, `derriere` | La ligne du dessous : « P6  J. Dupont  1,60 ». |
| `place_devant`, `place_derriere` | La place de cette voiture, seulement quand ce n'est pas la mienne plus ou moins un : une voiture qui a quitté la course garde la sienne jusqu'à ce qu'on la dépasse. |

## Rendu

- Taille : par défaut celle des captures, sans recadrage (1280 × 1024 avec l'écran 5:4 actuel ; format accepté pour l'instant). Un clip d'une autre taille reçoit des bandes noires. `--resolution 1080p` ou `1440p` produit du 16:9, avec des bandes noires sur les côtés pour une capture 5:4.
- 60 images par seconde.
- Fondu enchaîné de 0,5 s entre deux moments (`--fondu 0` pour des coupes sèches).
- Un chapitre par moment dans le MP4 (VLC et la plupart des lecteurs permettent de sauter d'un moment à l'autre).
- Son : celui des clips (moteur, spotter s'il est capturé), pas de musique, conformément à la spécification. Pendant un ralenti, le son est étiré sans changer de hauteur.
- Encodage : NVENC (carte NVIDIA) si disponible, sinon x264 sur le processeur. Le résumé de la semaine, fait pour être envoyé, est plafonné à 16 Mbit/s ; la vidéo d'une course ne l'est pas.

## Depuis la détection

`python -m iretro.plan_montage moments.json CLIPS [--monter]` écrit `CLIPS/plan.json` à partir de la sortie de la détection (`docs/moments-forts.md`) :

- moments.json date de la capture : si la trace de la course est à côté, les textes, les places, les écarts et les ralentis sont recalculés au montage avec la détection actuelle (`plan_montage.actualiser`), sur les clips et les caméras filmés ; moments.json n'est pas modifié. Un moment que la détection ne trouve plus perd son bandeau, son clip reste (chapitre « Passage ») ;
- une entrée par **clip** de la détection, dans l'ordre de la course ; le fichier est `CLIPS/<id>.mp4` (`c01.mp4`...) ;
- si la capture écrit `CLIPS/captures.json` (voir plus bas), `debut_s` donne le temps de session réel de la première image ; sinon on suppose que le clip commence à `start_s` ;
- **prise unique** (décision du 20/12/2026) : un clip qui n'a pas été filmé à part est découpé dans la course entière (`course_entiere.json` du dossier de `moments.json`, [format-course-entiere.md](format-course-entiere.md)) : `clip` est le morceau qui contient son début, `clip_debut_session_s` le temps de session de la première image de ce morceau. Un clip filmé à part (courses d'avant) reste prioritaire ;
- un bandeau par moment du clip (`label` en titre ; l'approche de l'adversaire en `rythme`, une fois par clip ; en note, seulement ce que l'écran ne dit pas déjà : l'adversaire, le temps perdu, les points), à son `start_s` ;
- `slow_motion` du clip devient des ralentis ×0,5 ;
- `overlay` du clip devient `donnees` (position, tour, écarts et noms) ; à défaut, `position_before` et `position_after` des moments ;
- `race.laps` donne le nombre de tours. Un clip introuvable (ni filmé à part, ni dans la course entière) est sauté avec un avertissement.

## Résumé de la semaine

`python -m iretro.plan_semaine <clé> --monter` sort en un fichier (`videos/semaine-<clé>.mp4`) le résumé que
la page La semaine lit déjà bout à bout : pour le partager. À la demande, comme la vidéo d'une course ; sans
clé, la commande liste les semaines. Le plan (`semaines/<clé>/plan.json`) reprend le bloc `montage` du
[bilan de la semaine](format-semaine.md), une entrée par moment : la vidéo brute qui le montre, son adversaire
en note, et la place, le tour et les écarts tirés de la trace de sa course (sans trace, le passage est monté
sans eux).

## Clips filmés à part (`clips/captures.json`)

Format `iretro.clip-captures`, version **2.0** ([schéma](schemas/clip-captures.schema.json)), écrit
par l'ancien filmage clip par clip (courses d'avant la prise unique ; retiré le 22/12/2026, plus rien
ne l'écrit), lu par le plan de montage et l'extraction, toujours par `iretro.formats.clip_captures` :

```json
{"format": "iretro.clip-captures", "version": "2.0",
 "clips": {"c01": {"fichier": "c01.mp4", "debut_s": 93.85, "synchro": null}}}
```

- `fichier` : la vidéo du clip, relative au dossier `clips/` ; `debut_s` : temps de session de sa
  première image ; `synchro` : contrôle de la synchro fait à la capture.
- Version 1.0 (fichiers écrits avant le 21/12/2026) : les clips directement à la racine
  (`{"c01": {...}}`), sans champ `format`. Ils sont convertis en mémoire à la lecture.
