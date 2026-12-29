# `iracing_laps.json` : le verdict d'iRacing tour par tour

Format `iretro.iracing-laps`, version **1.0**. Schéma : [schemas/iracing-laps.schema.json](schemas/iracing-laps.schema.json).
Écrit par `iretro.iracing_laps`, lu par l'extraction (`iretro.course_data`). Un fichier par course :
`iRacingRetro/courses/<course>/iracing_laps.json`.

## Pourquoi

iRacing est la source de vérité des limites de piste et des incidents (décision de Quentin, 20/12/2026).
Ses résultats officiels notent, pour **chaque tour de chaque pilote**, ce qui s'y est passé : sortie de
piste, contact avec une voiture, contact avec le mur ou un objet, perte de contrôle, passage au stand,
remorquage. Ces événements sont notés même quand l'incident vaut 0x. Un tour avec un incident ne compte
pas pour le meilleur tour d'iRacing.

Le replay ne garde rien de ce verdict : seulement la surface sous chaque voiture (quatre relevés par
seconde) et le meilleur tour retenu (`CarIdxBestLapTime`). Sur les 8 courses d'Oulton Park du 19/12/2026
(535 tours de course, hors stand et remorquage, 92 pilotes), comparé au verdict d'iRacing :

| Règle | Tours mal jugés |
|---|---|
| un relevé hors piste dans le replay exclut le tour (règle jusqu'à course.json 1.2) | 46 (8,6 %) |
| le meilleur tour d'iRacing quand il tranche (217 tours, tous justes), sinon le relevé hors piste | 33 (6,2 %) |
| le verdict d'iRacing (`iracing_laps.json`) | 0 |

Les erreurs du replay : des contacts sans sortie de piste (invisibles dans la surface), et des relevés
hors piste d'un quart de seconde qu'iRacing ne compte pas. Aucun seuil de durée ne les sépare.

## Contenu

```json
{
 "format": "iretro.iracing-laps", "version": "1.0",
 "subsession_id": 12345678, "simsession_number": 0,
 "fetched_at": "2026-12-20T12:12:02+0000",
 "source": "iRacing data service: results/get, results/lap_data",
 "drivers": [
  {"cust_id": 900010, "name": "Max Durand", "incidents": 7, "laps": [
    {"n": 1, "end_s": 153.7086, "time_s": 112.0399, "flags": 8192, "events": ["first_lap"], "incident": false},
    {"n": 4, "end_s": 471.7146, "time_s": 107.8912, "flags": 4, "events": ["off_track"], "incident": true}
  ]}
 ]
}
```

- `drivers[].cust_id` : identifiant iRacing du pilote, `UserID` dans le replay (c'est par lui que
  l'extraction retrouve la voiture). `incidents` : ses points d'incident officiels. Ceux que garde le
  replay sont parfois périmés (tous à 0 si le replay s'arrête avant la mise à jour des résultats) :
  l'extraction préfère ceux-ci.
- `laps[]` : un tour par passage de la ligne (la ligne 0 d'iRacing, la grille, n'est pas gardée).
  - `n` : numéro du tour chez iRacing. Après un remorquage, iRacing compte des tours que la voiture
    n'a pas parcourus : les numéros ne suivent plus ceux du replay. L'extraction rapproche donc les
    tours par `end_s`, l'heure du passage de la ligne (secondes de session, même horloge que le
    replay, à 1 s près).
  - `time_s` : temps au tour officiel, `null` s'il n'est pas chronométré.
  - `flags` : le champ brut d'iRacing. Bits relevés sur de vraies courses : 1 `invalid`, 2 `pitted`,
    4 `off_track`, 8 `black_flag`, 32 `contact` (mur, objet), 64 `car_contact`, 128 `lost_control`,
    256 `discontinuity`, 2048 `tow`, 8192 `first_lap`, 16384 `checkered`.
  - `events` : les mêmes en clair (les `lap_events` d'iRacing en snake_case, ou tirés de `flags`).
  - `incident` : iRacing a noté un incident sur le tour (`off_track`, `contact`, `car_contact` ou
    `lost_control`, même à 0x).

Un tour **compte pour iRacing** s'il n'a ni incident, ni `invalid`, `pitted`, `tow` ou
`discontinuity` (`iracing_laps.counts_for_best_lap`). C'est ce que l'extraction reprend dans le
`propre` de course.json (avec ses propres exclusions : premier tour, stand, chrono manquant), voir
[format-course.md](format-course.md).

## Récupération

Le service de données d'iRacing (`members-ng.iracing.com/data/...`) demande d'être connecté. Son accès
automatique passe par des identifiants OAuth dont iRacing a suspendu la création pour l'instant : pas de
récupération sans intervention, donc.

**Ne pas la refaire en attendant** (vérifié le 21/12/2026) : les conditions d'utilisation du site interdisent
les robots et l'extraction de données sans accord écrit d'iRacing. Sans ce fichier, l'outil juge avec le
meilleur tour d'iRacing, puis, pour mes tours et mes fautes, le compteur d'incidents de ma télémétrie
(`iracing_laps.counted_rises`), puis le replay. « Supprimer toutes les données » garde les fichiers déjà récupérés.

Pour mémoire, les 8 courses du 19/12/2026 ont été récupérées depuis une session connectée au site des membres
(par exemple le navigateur de l'appli Claude, une fois Quentin connecté), dans la console de la page :

```js
// réponses rassemblées pour une course ; SUB = subsession_id (course.json : session.subsession_id)
async function g(q) { const j = await (await fetch('/bff/pub/proxy/data/' + q)).json();
  return j.link ? (await fetch(j.link)).json() : j; }
async function laps(sub, cid) { const c = (await g(`results/lap_data?subsession_id=${sub}&simsession_number=0&cust_id=${cid}`)).chunk_info;
  let rows = []; for (const f of c?.chunk_file_names ?? []) rows = rows.concat(await (await fetch(c.base_download_url + f)).json());
  return rows; }
const results = await g(`results/get?subsession_id=${SUB}`);
const out = {results, laps: {}};
for (const r of results.session_results.find((s) => s.simsession_number === 0).results)
  out.laps[r.cust_id] = await laps(SUB, r.cust_id);
JSON.stringify(out);  // à enregistrer dans un fichier
```

puis `python -m iretro.iracing_laps iRacingRetro/courses/<course> reponses.json` écrit
`iracing_laps.json`, et la prochaine extraction (`python -m iretro.course_data <course>`) s'en sert.
Quand iRacing rouvrira les identifiants OAuth, la même conversion (`iracing_laps.from_responses`)
servira à une récupération automatique après la course.

## Historique

**1.0** (20/12/2026) : première version.
