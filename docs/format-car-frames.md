# Toutes les voitures, image par image (`car_frames.jsonl.gz`)

`"format": "iretro.car-frames"`, version courante **1.0**. Schéma : [schemas/car-frames.schema.json](schemas/car-frames.schema.json) (une ligne = un objet). Contrat : `iretro/formats/car_frames.py`.

Avancement, volant, rapport, surface et tour de chaque voiture, 60 fois par seconde de course : tout ce qu'un replay montre d'un adversaire, et ce qu'il faut pour [lire son pilotage](connaissances-appliquees.md#lire-un-autre-pilote-dans-le-replay). La [trace](format-trace.md), lue en x16, n'en voit qu'une image sur 16. Le filmage de la course est la seule lecture en vitesse normale : le relevé se fait pendant ce temps (`iretro/iracing/car_recorder.py`, appelé par `course_entiere.filmer`) et s'écrit dans `iRacingRetro/courses/<course>/` dès que la capture s'arrête. Environ 8 Mo pour 25 minutes et 20 voitures.

**Le fichier peut manquer.** Les courses filmées avant lui n'en ont pas, et un relevé qui rate n'empêche jamais la vidéo : le journal du filmage dit combien de voitures et d'images ont été relevées, ou pourquoi il n'y en a pas. Une course refilmée est relevée de nouveau, le fichier d'avant est remplacé.

```python
from iretro.formats import read_car_frames

r = read_car_frames(dossier, cars=[7])     # None s'il n'y en a pas ; sans `cars`, toutes les voitures
r.frame, r.t                               # une valeur par image
r.cars[7]["steering_deg"]                  # pareil, pour chaque colonne d'une voiture
```

## Lignes

Une ligne JSON par enregistrement, chacune avec un champ `type` ; un type inconnu est ignoré.

```json
{"type":"header","format":"iretro.car-frames","version":"1.0","iracing":{"version":"2026.12.16.02","source":"installation","build":"Release","sdk":2},"session_num":2,"rate_hz":60}
{"type":"frames","frame":[54059,54060],"t":[291.1966,291.2133],"cars":{"7":{"lap_pct":[0.9537145,0.9538461],"steering_deg":[-1.03,-1.03],"gear":[3,3],"track_surface":[3,3],"lap":[0,0]}}}
```

- `header`, une fois : `iracing` (version du simulateur, comme dans la trace), `session_num` (la session de course, seule relevée), `rate_hz` (images du replay par seconde de course).
- `frames` : 30 images, une demi-seconde.
  - `frame` : le numéro de l'image (`ReplayFrameNum`). **C'est lui qui la date** : deux images se suivent à 1/60 s.
  - `t` : le temps de session lu avec elle, pour se caler sur les autres fichiers. Il se décale par moments d'une à trois images : une vitesse calculée avec lui serait fausse. Quand le jeu s'est figé pendant la course, il saute d'une ou deux secondes d'une image à la suivante ([les trous du replay](format-course-entiere.md#les-trous-du-replay)) : les voitures ont avancé d'autant.
  - `cars` : par `CarIdx`, chaque voiture dans le décor pendant ces images, voiture de sécurité comprise. Une colonne que cet iRacing ne donne pas est absente.

| Colonne | Variable d'iRacing | Contenu |
|---|---|---|
| `lap_pct` | `CarIdxLapDistPct` | avancement sur le tour, de 0 à 1 (sept décimales, 0,5 mm sur un tour de 5 km) ; −1 hors du décor |
| `steering_deg` | `CarIdxSteer` | volant en degrés, positif à gauche |
| `gear` | `CarIdxGear` | rapport ; 0 au point mort, −1 en marche arrière ou hors du décor |
| `track_surface` | `CarIdxTrackSurface` | −1 hors du décor, 0 hors piste, 1 à son stand, 2 voie des stands, 3 en piste |
| `lap` | `CarIdxLap` | tour en cours ; −1 hors du décor |

Ce que valent ces mesures, et combien d'images manquent : [format-trace.md](format-trace.md#ce-quun-replay-donne-mesuré-le-22122026).

**Une image peut manquer** : son numéro saute, rien n'est inventé. iRacing se fige un instant quand une capture part, et perd quelques images à ce moment-là.

`read_car_frames` met les lignes bout à bout, remet les images dans l'ordre, sans double, et donne à une voiture sortie du décor les valeurs qu'iRacing lui donne : −1 partout, volant à 0.

## Versions

- **1.0** : première version.

Règles communes à tous les formats : [formats.md](formats.md).
