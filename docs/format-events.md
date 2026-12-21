# Événements de ma course (`events.json`)

`"format": "iretro.events"`, version courante **1.5**. Schéma : [schemas/events.schema.json](schemas/events.schema.json). Contrat : `iretro/formats/events.py`.

Écrit par la brique `iretro.events` dans `iRacingRetro/courses/<course>/`, par une seule étape du lot du soir, `evenements`, une fois par course, après l'extraction, l'analyse de performance et la télémétrie : à partir de la trace du replay, du verdict d'iRacing tour par tour (`iracing_laps.json`, qui qualifie mes fautes), de la télémétrie de ma voiture (`telemetrie.json.gz`, qui précise ma réaction) et de l'analyse (`analyse.json`, dont les virages situent l'attaque et la défense), quand ils existent. Aucune autre brique ne l'écrit ni ne le déclenche ; `course.json` n'en dépend pas. Le fichier est à refaire (`events.is_up_to_date`) s'il manque, s'il est d'une version plus ancienne (nouvelles règles) ou plus ancien qu'une de ces entrées : seule cette étape est alors refaite au lot suivant. Recalcul à la main : `python -m iretro.events <dossier de la course>`.

C'est **la** liste des événements de ma course, pour toute l'appli : tous les événements détectés, pas seulement ceux retenus dans la vidéo. Les pages et le montage choisissent ce qu'ils montrent et comment le dire ; ils ne détectent rien eux-mêmes. Conception : [Détection d'événements : conception de la brique centrale](https://claude.ai/artifact/UbvuokvqX7QCkfACwhi6RM) (20/12/2026). Les règles de détection sont décrites dans [moments-forts.md](moments-forts.md).

## Contenu

```json
{
  "format": "iretro.events", "version": "1.5",
  "iracing": {"version": "2026.12.16.02", "source": "installation", "build": "Release", "sdk": 2},
  "sources": ["replay"],
  "settings": {"confirm_pass_s": 2.0, "battle_gap_s": 1.0, "...": "..."},
  "player": {"car_idx": 9, "name": "...", "car_number": "10"},
  "race": {"start_s": 42.73, "checkered_s": 772.33, "finish_s": 790.1, "laps": 7, "ref_lap_s": 105.639},
  "events": [{
    "id": "e07", "kind": "overtake", "start_s": 374.2, "end_s": 386.2, "peak_s": 382.2, "lap": 4, "score": 60,
    "opponent": {"car_idx": 5, "name": "Bruno Petit", "car_number": "6"},
    "position_before": 3, "position_after": 2,
    "tags": ["opponent_in_trouble"], "details": {"my_min_speed_pct": 72, "usual_min_speed_pct": 98, "compared_laps": 4,
    "reaction_delay_s": 1.6}, "key_windows": [],
    "my_reaction": "reaction", "cost_s": 0.91, "caused_by": "e08", "sources": ["replay"],
    "corner": null, "confidence": "measured", "children": [], "counted": false
  }, {
    "id": "e10", "kind": "off_track", "start_s": 485.26, "end_s": 504.53, "peak_s": 491.26, "lap": 5, "score": 86,
    "opponent": null, "position_before": 2, "position_after": 7,
    "tags": ["lost_control"],
    "details": {"time_lost_s": 5.8, "min_speed_pct": 0, "off_track": true, "pace_after_pct": 95, "time_lost_after_s": 0.0},
    "key_windows": [], "my_reaction": null, "cost_s": null, "caused_by": null, "sources": ["replay"],
    "corner": null, "confidence": "measured", "children": [], "counted": null
  }],
  "pit_stops": [],
  "laps": [{"n": 6, "start_s": 585.82, "end_s": 691.46, "pit": false, "first_lap": false,
            "pressing_share": 0.0, "pressed_share": 0.0, "pressing": false, "pressed": false,
            "disturbed_share": 0.0, "clear_air": true}]
}
```

Tous les temps sont en secondes de session (celles de la trace, de la vidéo et de la carte).

- `events` : triés par début (le plus important d'abord à égalité). Les `id` des événements que le montage connaît viennent d'abord, dans l'ordre (`e01`, `e02`…) ; les autres (attaque, défense, côte à côte, que le montage ne filme pas) prennent les numéros suivants. Le montage (`highlights`) choisit ses moments parmi ces événements (sans `nearby_incident`, ni attaque, défense ou côte à côte) ; chaque moment de `moments.json` renvoie au sien par `event_id`. Les `id` des événements du montage ne dépendent que du replay (le verdict d'iRacing, l'analyse et la télémétrie requalifient un événement sans le renuméroter) ; ceux des attaques, défenses et côte à côte dépendent de l'analyse.
- `kind` : `start` (départ), `overtake` (je dépasse), `overtaken` (je suis dépassé), `battle` (bataille), `mistake` (erreur), `off_track` (sortie de piste), `incident`, `attack`, `defense` (attaque, défense probables dans un virage), `side_by_side` (côte à côte), `avoidance` (incident d'une voiture devant moi, que j'évite : j'ai réagi), `nearby_incident` (incident d'une voiture devant moi sans réaction de ma part : pas un incident pour moi, rien d'affiché seul), `close_finish` (arrivée serrée), `pit_exit` (action en sortie des stands). Liste ouverte : un nouveau type est une version mineure.
- `score` : importance de l'événement, de 0 à 100 (le montage garde ceux au-dessus de son seuil).
- `opponent` : la voiture concernée, ou `null`.
- `tags` : `opponent_in_trouble` (je double une voiture en difficulté), `during_my_incident` (dépassé pendant mon incident), `attack` / `defense` (rôle d'une sortie des stands), `probable_contact`, `damage` (choc qui abîme la voiture), `after_damage` (suite d'un choc), `lost_control`, `replay_marker` (marqueur d'incident du replay), `last_lap`, `my_stop` / `opponent_stop`.
- `details` : les chiffres qui justifient l'événement, selon son type : `places_first_lap`, `duration_s`, `min_gap_s`, `position_changes`, `time_lost_s`, `min_speed_pct`, `off_track`, `pace_after_pct`, `time_lost_after_s`, `damage_lap`, `failure_after_s`, `incident_points`, `replay_marker`, `gap_s`, `opponent_time_lost_s`, `ahead`, `gap_at_exit_s`, `close_s`, `exchange` (`gained`, `lost` ou `null`), `stop_s`, `pit_entry_s`, `pit_exit_s`, `places_from_stop`.
- `key_windows` : pour une bataille, les passages les plus serrés (début, fin).
- **Attaque, défense, bataille** (règle 4 : par moment, pas par bataille). `attack` / `defense` : un virage de l'analyse de performance où je perds au moins 0,1 s face à mon temps médian, avec ma voisine directe à moins de 0,5 s devant (attaque) ou derrière (défense) ; `confidence: "probable"` (une erreur ou l'aspiration laissent la même trace), `corner` le virage, `cost_s` le temps perdu, `details.gap_s` l'écart le plus faible ; sans `analyse.json`, aucune. Un virage qui chevauche une de mes fautes ou un incident évité n'en est pas. `side_by_side` : ma voisine directe à moins de 0,1 s (moins d'une longueur) pendant au moins 0,5 s ; `details` : `duration_s`, `min_gap_s`. Une `battle` regroupe dans `children` les `id` de ces moments face au même pilote pendant la bataille ; elle n'a plus de rôle global (ni étiquette `attack` / `defense`, ni `details.role`).
- `counted` : pour un dépassement fait (`overtake`) ou subi (`overtaken`), s'il compte comme tel ; `null` pour les autres types. Faux pour une place perdue pendant mon erreur, ma sortie ou mon incident, ou pendant que j'évite l'incident d'une autre voiture (`caused_by`), et pour une place gagnée sur une voiture déjà en perdition avant que je la passe, avec ou sans réaction de ma part (règle 2). Décision de Quentin du 20/12 : une place gagnée sans réaction (`counted: false`, `my_reaction: none`) n'est pas un dépassement comme les autres ; l'événement reste, et la page qui le montre le dit en gris, avec le même symbole, seulement là où c'est pertinent. Avec réaction, la place se montre dans l'incident évité qui l'a causée (`caused_by`) ; sans incident évité (voiture partie à la faute à plus de 3 s devant moi), le dépassement porte lui-même `my_reaction`.
- `corner` : le virage (`V4`) d'une attaque ou d'une défense, sinon `null`. `confidence` : `measured`, ou `probable` pour ce qui est déduit sans être mesuré. `children` : voir la bataille ; `[]` sinon.
- `my_reaction` : ma réaction à l'incident d'une autre voiture, pour tout événement qui en est né (`avoidance`, `nearby_incident`, `overtake` d'une voiture en difficulté, `incident` avec une voiture qui avait perdu le contrôle avant moi) ; `null` sinon. `none` : je passe à mon rythme ; `reaction` : je lève, je freine ou je m'écarte ; `contact` : je la touche. Mesurée à l'endroit de l'incident, jusqu'à 4 s après y être arrivé : réaction si j'y perds au moins 0,2 s face à mes autres tours au même endroit, si ma vitesse mini y tombe 10 points sous mon habitude, ou (télémétrie) si mon volant s'écarte de plus de 15° ou mon frein de plus de 30 % de ce que je fais d'habitude là. Seuils dans `settings`, à régler sur de vraies courses.
- `cost_s` : temps que j'y perds face à mon rythme habituel à cet endroit (médiane de mes autres tours, hors premier tour, stand et mes propres incidents), ou `null`.
- `caused_by` : `id` de l'événement qui a causé celui-ci, ou `null`. Un événement causé est une conséquence : les pages le montrent dans sa cause, jamais seul. Une seule fenêtre par incident, de la perte de contrôle au retour à un rythme normal : une place perdue pendant mon erreur, ma sortie ou mon incident est causée par elle, pendant que j'évite l'incident d'une autre voiture par cet incident évité ; une voiture passée pendant son incident, par l'événement de son incident (`avoidance` ou `nearby_incident`) quand il existe ; un incident qui suit un choc avec dégâts, par ce choc.
- **Verdict d'iRacing** (règle 3) : quand `iracing_laps.json` donne le verdict du tour, il fait foi pour qualifier mes fautes (`mistake`, `off_track`, `incident`) : contact voiture, contact mur ou objet, perte de contrôle = `incident` ; sortie de piste seule = `off_track` ; rien de noté = `mistake`. Le verdict est par tour : avec plusieurs fautes dans un tour, il qualifie la plus grave (score le plus haut), les autres gardent le jugement du replay, sauf si iRacing n'a rien noté (toutes deviennent `mistake`). Sans verdict pour le tour (fichier absent ou d'une autre course, tour non rapproché), le jugement du replay reste. Un contact voiture noté par iRacing dans mon tour et dans celui de la voiture dont je passe l'incident, sans autre faute de ma part dans le tour avec une autre voiture, donne `my_reaction: contact` (heuristique : le verdict ne dit ni avec qui ni quand) ; l'incident évité devient alors mon `incident`, et les places perdues pendant lui en sont la conséquence (`caused_by`) ; un dépassement garde son type. `iracing_events` et la source `iracing` ne figurent que sur les événements dont le verdict a décidé. Détails : `iracing_events` (ce qu'iRacing a noté dans le tour), `replay_kind` (le type que donnait le replay, quand le verdict l'a changé).
- `sources` : d'où vient le jugement de l'événement (`replay`, `telemetry`, `iracing`). Au niveau du document : les données qui ont servi.
- Chiffres de la réaction, ajoutés aux `details` : `my_min_speed_pct` (ma vitesse mini à l'endroit, en % de ma vitesse habituelle), `usual_min_speed_pct` (la même chose dans mes autres tours), `compared_laps`, `reaction_delay_s` (délai entre sa perte de contrôle et mon ralentissement : une réaction « de dernier moment »), `steering_dev_deg` et `brake_dev` (télémétrie).
- `settings` : les seuils de la détection qui ont produit ce fichier, pour comprendre un résultat plus tard.
- `laps` : mes tours complets, du départ à l'arrivée (décision du 20/12 : tour propre et tour à l'air libre sont deux notions séparées ; le tour propre reste le verdict d'iRacing, dans `course.json`). `pit` : passage au stand dans le tour ; `first_lap` : le tour du départ. `pressing_share` / `pressed_share` : part du tour où ma voisine directe en course est à moins de 1 s devant (je mets la pression) / derrière (je suis sous pression) ; `pressing` / `pressed` : au moins la moitié du tour (règle de la vue d'une course). `disturbed_share` : part du tour où une voiture, quelle qu'elle soit (un attardé aussi), roule à moins de 1 s de moi en piste, devant ou derrière. `clear_air` : **tour à l'air libre**, aucune voiture à moins de 1 s de tout le tour ; `null` au tour 1 et pour un tour avec arrêt au stand. Chaque page choisit ce qui lui sert. `null` dans un fichier antérieur à 1.4.
- `pit_stops` : tous les arrêts aux stands de la course, comme dans [moments.json](format-moments.md) (`exchange` en anglais).

## Versions

| Version | Date | Changement |
| --- | --- | --- |
| 1.0 | 20/12/2026 | Première version : les détecteurs de `highlights.py` déplacés tels quels dans la brique (étape 1 de la centralisation). |
| 1.1 | 20/12/2026 | Ma réaction à l'incident d'une autre voiture (`my_reaction`, `cost_s`, type `nearby_incident`), l'événement cause (`caused_by`), d'où vient le jugement (`sources`) ; mesurés par le replay et la télémétrie quand elle existe. `null` (et `["replay"]`) dans un fichier 1.0. Les moments forts filmés ne changent pas. |
| 1.2 | 20/12/2026 | Le verdict d'iRacing tour par tour qualifie mes fautes (source `iracing`, détails `iracing_events` et `replay_kind`) ; un contact voiture noté des deux côtés est un contact. Rien à compléter dans un fichier 1.1. Les moments forts filmés ne changent pas. |
| 1.3 | 20/12/2026 | Attaque et défense probables par virage, côte à côte (`attack`, `defense`, `side_by_side`, numérotés après les événements du montage) ; `corner`, `confidence`, `children` ; la bataille perd son rôle global. Source `analyse`. `null`, `"measured"` et `[]` dans un fichier plus ancien. Les moments forts filmés ne changent pas. |
| 1.4 | 20/12/2026 | Mes tours (`laps`) : pression, part du tour gênée (`disturbed_share`), tour à l'air libre (`clear_air`). `null` dans un fichier plus ancien. Les moments forts filmés ne changent pas. |
| 1.5 | 20/12/2026 | `counted` : un dépassement fait ou subi compte-t-il comme tel (place gagnée sans réaction sur une voiture en perdition : non, décision de Quentin). `null` dans un fichier plus ancien. Les moments forts filmés ne changent pas. |
