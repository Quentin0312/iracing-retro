# Mes moments préférés (`favorites.json`)

`"format": "iretro.favorites"`, version courante **1.0**. Schéma : [schemas/favorites.schema.json](schemas/favorites.schema.json). Contrat : `iretro/formats/favorites.py`.

Écrit à la racine de `iRacingRetro/` par le serveur local, quand je pose ou retire une étoile sur la page « Mes moments » (`POST /api/moments/favorite`, `iretro/moments_view.py`).

```json
{"format": "iretro.favorites", "version": "1.0",
 "favorites": [{"race": "rf_1600_oulton_park8", "type": "overtake", "peak_s": 382.2, "opponent_car_idx": 5}]}
```

- Une étoile est un choix de l'utilisateur, que rien ne sait recalculer. Elle ne vit donc pas dans le dossier de la course, refait à chaque analyse, et la suppression des données (page Analyses) la garde : elle retrouve son moment quand la course est analysée de nouveau.
- Elle désigne un moment par la course, l'adversaire et l'instant fort (à 5 s près), pas par le numéro de l'événement : ces numéros peuvent changer avec les règles de détection. `type` ne sert qu'à départager deux moments proches. Une étoile ne sert qu'à un moment.
- Une étoile dont le moment n'existe plus reste dans le fichier, sans effet.
- Un fichier illisible ou d'une version majeure plus récente n'est jamais réécrit : la page dit l'erreur.

## Versions

- **1.0** (22/12/2026) : première version.
