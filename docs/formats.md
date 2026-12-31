# Formats de données : le contrat entre les briques

Les briques (parcours du replay, détection, extraction, analyse, bilan de la semaine, appli) ne s'appellent pas entre elles : elles se passent des **fichiers**. Ces fichiers vivent des années (le replay, lui, devient illisible à la première mise à jour d'iRacing), donc chacun a un nom de format, une version, une page de documentation et un schéma JSON.

Un seul module les connaît : **`iretro/formats/`**. Toute brique lit et écrit un fichier durable par lui, jamais avec son propre `json.loads` (un test le vérifie pour `perf` et `semaine`).

```python
from iretro.formats import COURSE, ANALYSE

course = COURSE.load(dossier)     # FileNotFoundError si absent, FormatError si autre format ou version trop récente
analyse = ANALYSE.read(dossier)   # None au lieu d'une erreur (pour lister sans qu'un fichier abîmé casse tout)
ANALYSE.write(dossier, doc)       # écriture atomique, JSON standard (NaN → null), « format » et « version » posés en tête
```

`dossier` peut être le dossier qui contient le fichier ou le fichier lui-même.

## Les formats

| Format | Fichier (dans `iRacingRetro/`) | Version | Écrit par | Lu par | Page | Schéma |
|---|---|---|---|---|---|---|
| `iretro.trace` | `courses/<course>/trace.jsonl.gz` | 1.1 | parcours du replay | détection, extraction | [format-trace.md](format-trace.md) | [trace.schema.json](schemas/trace.schema.json) |
| `iretro.moments` | `courses/<course>/moments.json` | 1.4 | montage (à partir d'events.json) | capture, plan de montage, extraction | [format-moments.md](format-moments.md) | [moments.schema.json](schemas/moments.schema.json) |
| `iretro.full-race` | `courses/<course>/course_entiere.json` | 1.3 | capture de la course entière, compression | reprise du lot, plan de montage, extraction | [format-course-entiere.md](format-course-entiere.md) | [full-race.schema.json](schemas/full-race.schema.json) |
| `iretro.car-frames` | `courses/<course>/car_frames.jsonl.gz` | 1.0 | capture de la course entière (`iretro.iracing.car_recorder`) | rien encore ; prévu pour `iretro.other_driver` | [format-car-frames.md](format-car-frames.md) | [car-frames.schema.json](schemas/car-frames.schema.json) |
| `iretro.iracing-laps` | `courses/<course>/iracing_laps.json` | 1.0 | `iretro.iracing_laps` (résultats officiels d'iRacing) | extraction, `iretro.events` | [format-iracing-laps.md](format-iracing-laps.md) | [iracing-laps.schema.json](schemas/iracing-laps.schema.json) |
| `iretro.events` | `courses/<course>/events.json` | 1.21 | `iretro.events`, seule étape qui l'écrit : `evenements` du lot, une fois par course, après l'extraction, l'analyse et la télémétrie (`retro` et l'extraction les calculent aussi pour choisir les moments, sans écrire le fichier) | appli et montage (`highlights`) | [format-events.md](format-events.md) | [events.schema.json](schemas/events.schema.json) |
| `iretro.course` | `courses/<course>/course.json` | 1.13 | extraction | analyse, semaine, télémétrie, appli | [format-course.md](format-course.md) | [course.schema.json](schemas/course.schema.json) |
| `iretro.positions` | `courses/<course>/positions.json.gz` | 1.1 | extraction | analyse, appli | [format-course.md](format-course.md#positionsjsongz) | [positions.schema.json](schemas/positions.schema.json) |
| `iretro.circuit` | `courses/<course>/circuit.json` | 1.1 | extraction | analyse, semaine, appli | [format-course.md](format-course.md#circuitjson) | [circuit.schema.json](schemas/circuit.schema.json) |
| `iretro.index` | `courses/index.json` | 1.3 | extraction | appli | [format-course.md](format-course.md#indexjson) | [index.schema.json](schemas/index.schema.json) |
| `iretro.analyse` | `courses/<course>/analyse.json` | 1.6 | analyse de performance | semaine, télémétrie, `iretro.events`, appli | [format-analyse.md](format-analyse.md) | [analyse.schema.json](schemas/analyse.schema.json) |
| `iretro.decoupage` | `circuits/<id>/decoupage.json` | 1.0 | analyse de performance | analyse, semaine | [format-analyse.md](format-analyse.md#découpage-en-virages) | [decoupage.schema.json](schemas/decoupage.schema.json) |
| `iretro.reference-gap` | `courses/<course>/reference_gap.json` | 1.2 | `iretro.reference` (étape `comparaison` du lot) | `iretro.server` (`race_view`, vue d'une course) | [format-reference.md](format-reference.md) | [reference-gap.schema.json](schemas/reference-gap.schema.json) |
| `iretro.semaine` | `semaines/<clé>/semaine.json` | 3.2 | bilan de la semaine | appli | [format-semaine.md](format-semaine.md) | [semaine.schema.json](schemas/semaine.schema.json) |
| `iretro.telemetrie` | `courses/<course>/telemetrie.json.gz` | 1.5 | télémétrie (.ibt), dès l'extraction | extraction, télémétrie, `iretro.events`, appli | [format-telemetrie.md](format-telemetrie.md#telemetriejsongz--les-voies-de-la-session-de-course) | [telemetrie.schema.json](schemas/telemetrie.schema.json) |
| `iretro.pilotage` | `courses/<course>/pilotage.json` | 1.11 | télémétrie (.ibt) | appli | [format-telemetrie.md](format-telemetrie.md#pilotagejson--virage-par-virage) | [pilotage.schema.json](schemas/pilotage.schema.json) |
| `iretro.driven-lap` | `courses/<course>/driven_lap.json`, `courses/<course>/seen_laps.json` | 1.1 | `iretro.driven_lap` (étape `tour` du lot) ; `seen_laps.json` : `iretro.seen_laps` (étape `plus_rapide`) | `iretro.server` (`race_view`, vue d'une course) | [format-tour.md](format-tour.md) | [driven-lap.schema.json](schemas/driven-lap.schema.json) |
| `iretro.track-edges` | `circuits/<id>/edges.json` | 1.0 | `iretro.driven_lap` | `iretro.server` (`race_view`, vue d'une course) | [format-tour.md](format-tour.md#les-bords-de-la-piste) | [track-edges.schema.json](schemas/track-edges.schema.json) |
| `iretro.track-photo` | `circuits/<id>/photo.json`, images dans `circuits/<id>/photo/` | 1.0 | `iretro.driven_lap.photo` | `iretro.server` (`race_view`, vue d'une course), page web privée | [format-tour.md](format-tour.md#la-photo-du-circuit) | [track-photo.schema.json](schemas/track-photo.schema.json) |
| `iretro.analysis-settings` | `lot/analysis_settings.json` | 1.1 | serveur local (page Analyses) | serveur local, planification | [format-analyses.md](format-analyses.md) | [analysis-settings.schema.json](schemas/analysis-settings.schema.json) |
| `iretro.clip-captures` | `courses/<course>/clips/captures.json` | 2.0 | plus écrit (ancien filmage clip par clip, retiré le 22/12/2026) | plan de montage, extraction | [format-montage.md](format-montage.md#clips-filmés-à-part-clipscapturesjson) | [clip-captures.schema.json](schemas/clip-captures.schema.json) |
| `iretro.montage-plan` | `courses/<course>/clips/plan.json`, `semaines/<clé>/plan.json` | 1.3 | plan de montage, `retro`, résumé de la semaine | montage | [format-montage.md](format-montage.md) | [montage-plan.schema.json](schemas/montage-plan.schema.json) |
| `iretro.batch-state` | `lot/etat.json` | 1.3 | lot de nuit | lot, page Analyses (par `iretro.batch_state`) | [format-lot-etat.md](format-lot-etat.md) | [batch-state.schema.json](schemas/batch-state.schema.json) |
| `iretro.replay-archive` | `courses/<course>/replay.json` | 1.0 | lot de nuit (archivage) | lot, extraction | [format-lot-etat.md](format-lot-etat.md#la-copie-archivée-du-replay-coursescoursereplayjson) | [replay-archive.schema.json](schemas/replay-archive.schema.json) |
| `iretro.favorites` | `favorites.json` | 1.0 | serveur local (étoile de la page Mes moments) | serveur local | [format-favoris.md](format-favoris.md) | [favorites.schema.json](schemas/favorites.schema.json) |
| `iretro.publication` | `publication.json` (sur le VPS) | 1.0 | page web privée (envoi du PC) | page web privée | [acces-distance.md](acces-distance.md) | [publication.schema.json](schemas/publication.schema.json) |

Les schémas (JSON Schema 2020-12) décrivent la structure et les types : champs obligatoires, valeurs `null` permises, et ils acceptent les champs en plus (une version mineure plus récente reste valide). Les tests vérifient que chaque fichier réellement écrit par la chaîne y est conforme ; les types TypeScript de l'appli en sont générés (`app/src/formats/generated/`, commande `npm run gen:types` dans `app/`).

Tous les fichiers durables ont un format, et tous s'écrivent et se lisent par `iretro.formats`.

## Versions

`"version": "majeur.mineur"`.

- **Mineure** (1.1 → 1.2) : champs ajoutés. Un fichier plus ancien est **complété en mémoire** à la lecture (la fonction `upgrade` du format met les nouveaux champs, souvent à `null`), sans être réécrit. Un fichier d'une mineure plus récente se lit tel quel : les champs inconnus sont ignorés.
- **Majeure** (1.x → 2.0) : changement incompatible (clé renommée ou retirée, sens qui change). Un fichier d'une majeure plus récente que l'outil est **refusé** avec un message clair. Un plus ancien est **converti** à la lecture par `upgrade` tant que le format sait le lire (`oldest_major`) ; on peut aussi le réécrire en relançant l'étape qui le produit (les traces sont gardées).
- Le champ `version` d'un document lu reste celui du fichier : c'est ce qui permet de savoir s'il faut recalculer (`perf.a_jour`).

## Langue des clés

Décision du 19/12/2026 : **clés en anglais** pour les nouveaux formats et pour la prochaine version **majeure** de chaque format existant ; **textes affichés en français**. On ne renomme pas une clé existante hors montée de version majeure (ce serait casser les anciens fichiers pour rien). Aujourd'hui `trace`, `moments`, `events`, `telemetrie`, `pilotage`, `reference-gap`, `driven-lap` et `track-edges` sont déjà en anglais ; `course`, `positions`, `circuit`, `index`, `analyse`, `decoupage` et `semaine` passeront en anglais à leur version 2.0, avec la conversion des fichiers 1.x dans `upgrade`.

## Changer un format

1. Modifier le producteur et monter la version dans `iretro/formats/<module>.py` (mineure si on ajoute, majeure si on casse), avec une ligne d'historique.
2. Compléter `upgrade` pour que les anciens fichiers se lisent (champ ajouté à `null`, ou conversion complète pour une majeure).
3. Mettre à jour la page `docs/format-*.md` (historique des versions), le schéma `docs/schemas/*.schema.json` et le tableau ci-dessus.
4. Ajouter un test de lecture d'un ancien fichier.
5. Régénérer les types de l'appli : `cd app && npm run gen:types` (la CI échoue s'ils ne suivent plus le schéma).
6. La PR change une interface entre briques : relecture indépendante avant fusion (règle de `CLAUDE.md`).
