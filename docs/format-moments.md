# Moments forts (`moments.json`)

`"format": "iretro.moments"`, version courante **1.4**. Schéma : [schemas/moments.schema.json](schemas/moments.schema.json). Contrat : `iretro/formats/moments.py`.

Écrit par le montage (`iretro.highlights`, appelé par `retro`) dans `iRacingRetro/courses/<course>/`, après filtrage par score : ce sont les moments et clips de la vidéo. Les moments sont choisis parmi les événements de la course (`events.json`, brique `iretro.events`, seule à détecter) : `retro` écrit `events.json` juste avant ; `highlights` ne détecte rien. Lu par la capture (course entière et clips), le plan de montage et l'extraction (`course_data`, qui y ajoute les moments écartés pour la bibliothèque). Comment les moments sont trouvés et notés : [moments-forts.md](moments-forts.md).

## Contenu

```json
{
  "format": "iretro.moments", "version": "1.4",
  "iracing": {"version": "2026.12.16.02", "source": "installation", "build": "Release", "sdk": 2},
  "player": {"car_idx": 9, "name": "...", "car_number": "10"},
  "race": {"start_s": 30.2, "checkered_s": 930.2, "finish_s": 946.2, "laps": 10,
           "ref_lap_s": 91.0, "grid_position": 5, "finish_position": 4},
  "moments": [{
    "id": "m04", "event_id": "e04", "type": "depassement_gagne", "label": "Dépassement",
    "start_s": 123.2, "end_s": 135.2, "peak_s": 131.2, "lap": 2, "score": 80,
    "camera": {"role": "chase", "group": "Chase", "car_idx": 9, "car_number": "10"},
    "opponent": {"car_idx": 3, "name": "Bruno Petit", "car_number": "33"},
    "position_before": 5, "position_after": 4,
    "slow_motion": [], "tags": [], "details": {},
    "description": "Je dépasse Bruno Petit (n°33), tour 2 : P5 → P4."
  }],
  "clips": [{
    "id": "c02", "start_s": 93.8, "end_s": 148.6, "duration_s": 54.8, "score": 87,
    "moments": ["m02", "m04"],
    "camera_plan": [{"from_s": 93.8, "to_s": 96.4, "role": "chase", "group": "Chase"}],
    "slow_motion": [{"from_s": 944.7, "to_s": 947.2}],
    "overlay": [{"t": 127.9, "position": 5, "lap": 2, "gap_ahead_s": 0.12, "ahead": "Bruno Petit",
                 "gap_behind_s": 0.83, "behind": "Emma Durand"}]
  }],
  "race_camera_plan": [{"from_s": 0.3, "to_s": 101.3, "role": "chase_back", "group": "Far Chase"},
                       {"from_s": 101.3, "to_s": 791.1, "role": "chase", "group": "Chase"}]
}
```

`event_id` : l'`id` de l'événement d'[events.json](format-events.md) dont vient le moment. Les `id` des événements filmés ne dépendent que du replay : ils restent quand `events.json` est recalculé avec le verdict d'iRacing, l'analyse ou la télémétrie, qui requalifient un événement (son `kind` peut alors changer : un incident évité devenu contact, ou incident proche sans réaction) ou retirent une faute sans coût (son numéro reste vide). Ils changent dès qu'une règle de détection change (un événement de plus les décale tous) : l'extraction retrouve donc un moment filmé par sa scène (type, adversaire, instants), jamais par ce numéro. En ligne de commande (`python -m iretro.highlights trace`), ils renvoient aux événements calculés depuis la trace seule, non écrits. Le type du moment est celui de l'événement, traduit en français (`overtake` → `depassement_gagne`…), avec sa qualification par ma réaction et par le verdict d'iRacing (règles 1 et 3). Ne sont pas filmés : l'incident d'une voiture proche sans réaction de ma part (`nearby_incident`), l'attaque et la défense probables dans un virage, le côte à côte (montrés dans leur bataille). Une bataille prend le rôle de ses moments (`details.role`, étiquette `attaque` ou `defense`) quand ils disent tous la même chose ; sinon elle n'a pas de rôle (règle 4). L'incident où j'ai touché la voiture d'un autre porte l'étiquette `contact_probable` (ralenti). Les chiffres du jugement (`evidence` d'events.json) ne sont pas recopiés dans `details`.

Caméras : `role` vaut `chase` (Chase), `chase_back` (Chase reculée) ou `above` (Chopper, choc en chaîne seulement) ; `group` est le groupe iRacing filmé. La caméra d'un moment est celle de son clip à son point fort. Règle dans [moments-forts.md](moments-forts.md). `role` est une chaîne libre : une nouvelle caméra ne change pas la version du format.

`race_camera_plan` : le plan de caméras de **toute la course**, filmé par la prise unique (décision du 20/12/2026 : la course est filmée une fois, les moments y sont découpés, voir [format-course-entiere.md](format-course-entiere.md)). Hors des clips, la caméra selon l'écart avec mes voisins ; dans chaque clip, exactement le `camera_plan` du clip, pour qu'un moment découpé dans la course soit filmé comme son clip. Il couvre toute la trace (de l'ouverture de la session de course à sa fin) ; avant son début, la capture prend son premier plan, après sa fin le dernier. Il est calculé avant le filtrage par score : un moment écarté de la vidéo garde sa caméra (Chase sur incident).

`pit_stops` liste **tous** les arrêts aux stands de la course (toutes les voitures, avec ou sans action), pour une future analyse stratégique : `car_idx`, `name`, `entry_s`, `exit_s`, `duration_s`, `lap`, `position_before` (3 s avant l'entrée), `position_after` (5 s après la sortie), `places` (positif = places gagnées), `retired` (pas ressortie), et `exit_action` (`null`, ou l'adversaire proche à la sortie : `car_idx`, `start_s`, `end_s`, `peak_s`, `close_s`, `gap_at_exit_s`, `gap_min_s`, `ahead_at_exit`, `ahead_at_end`, `exchange`). Pour l'arrêt d'un autre, `exit_action` n'est rempli que s'il ressort près de moi. Calcul dans la brique `iretro/stands.py`, indépendante des moments forts.

## Versions

- **1.0** : `"version": 1`, sans champ `format`. Se lit comme une 1.1 (bloc `iracing` complété à `null`).
- **1.1** : champ `format` et bloc `iracing` (version du simulateur qui a produit la trace).
- **1.2** : `race_camera_plan`, plan de caméras de toute la course (prise unique). `null` dans un fichier plus ancien : la course avait été filmée clip par clip.
- **1.4** (25/12/2026) : `ahead_position` et `behind_position` dans `overlay`, facultatifs : la place de ces voitures quand ce n'est pas la mienne plus ou moins un (une voiture a quitté la course sans être encore dépassée).
- **1.3** (21/12/2026, étape 4 de la centralisation des événements) : les moments sont choisis parmi les événements d'`events.json` ; chacun renvoie à son événement (`event_id`). `null` dans un fichier plus ancien (moments détectés par le montage lui-même).

Les clés de ce format sont déjà en anglais. Règles communes à tous les formats : [formats.md](formats.md).
