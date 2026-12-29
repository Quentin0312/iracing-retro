"""Lecture des données d'une course pour l'analyse de performance.

Seule porte d'entrée de la brique vers les fichiers écrits par l'extraction
(`iretro.course_data`, format décrit dans docs/format-course.md) :
course.json, positions.json.gz et, s'ils existent, circuit.json et
telemetrie.json.gz (les incidents qu'iRacing m'a comptés), tous lus par
`iretro.formats` (noms, versions, montée de version). Rien ici ne dépend
d'iRacing ni de la trace brute : si le contenu des données change, c'est le
seul fichier de la brique à adapter.
"""
from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from pathlib import Path

from ..compat import as_dict, as_list
from ..formats import CIRCUIT, COURSE, POSITIONS, TELEMETRY
from ..iracing_laps import Rise, counted_rises

EN_PISTE = 3
HORS_PISTE = 0
SURFACES_STAND = (1, 2)
TROU_MAX_S = 2.0        # au-delà, un passage qui tombe dans un trou de données n'est pas daté


@dataclass
class Voiture:
    car_idx: int
    nom: str | None
    classe_id: int | None
    tours: list[dict]                   # tours de course.json (n, debut_s, fin_s, propre…)
    distance: list[float | None]        # en tours depuis le départ, un point par instant de `t`
    surface: list[int]
    stand: list[int]
    tour_theorique_s: float | None = None   # celui de course.json : ses meilleurs secteurs réunis, seul calcul


@dataclass
class Course:
    dossier: Path
    id: str
    manifeste: dict                     # course.json tel quel
    t: list[float]
    voitures: dict[int, Voiture]
    joueur: int
    longueur_m: float | None
    circuit: dict | None = None         # circuit.json (tracé), s'il existe
    incidents: list[Rise] = field(default_factory=list)  # ceux qu'iRacing m'a comptés, d'après ma télémétrie

    @property
    def moi(self) -> Voiture:
        return self.voitures[self.joueur]

    def index_a(self, t: float) -> int:
        """Indice de l'échantillon le plus proche avant t."""
        return max(0, min(len(self.t) - 1, bisect.bisect_right(self.t, t) - 1))


def charger(dossier: Path) -> Course:
    """Lit les données extraites d'une course. FileNotFoundError si elles
    manquent, ValueError (FormatError) si elles sont d'une version inconnue."""
    dossier = Path(dossier)
    try:
        manifeste = COURSE.load(dossier)   # complété au format courant (ex. bloc « iracing »)
    except FileNotFoundError:
        raise FileNotFoundError(f"course.json absent ou illisible dans {dossier} (lancer iretro.course_data)") from None
    pos = POSITIONS.load(dossier)
    t = pos.get("t")
    if not isinstance(t, list) or not t:
        raise ValueError(f"positions.json.gz sans instants dans {dossier}")
    series = as_dict(pos.get("voitures"))
    voitures = {}
    for v in as_list(manifeste.get("voitures")):
        if not isinstance(v, dict) or v.get("car_idx") is None:
            continue
        s = series.get(str(v["car_idx"]))
        if not isinstance(s, dict) or not isinstance(s.get("distance"), list):
            continue
        voitures[v["car_idx"]] = Voiture(
            car_idx=v["car_idx"], nom=v.get("nom"), classe_id=v.get("classe_id"), tours=v.get("tours") or [],
            distance=s["distance"], surface=s.get("surface") or [EN_PISTE] * len(t),
            stand=s.get("stand") or [0] * len(t),
            tour_theorique_s=as_dict(v.get("resume")).get("tour_theorique_s"))
    joueur = (manifeste.get("pilote") or {}).get("car_idx")
    if joueur not in voitures:
        raise ValueError("ma voiture est absente des positions")
    circuit = CIRCUIT.read(dossier)
    longueur = (manifeste.get("circuit") or {}).get("longueur_m") or (circuit or {}).get("longueur_officielle_m")
    return Course(dossier=dossier, id=manifeste.get("id") or dossier.name, manifeste=manifeste, t=t,
                  voitures=voitures, joueur=joueur, longueur_m=longueur, circuit=circuit,
                  incidents=counted_rises((TELEMETRY.read(dossier) or {}).get("channels")))


def instants(t: list[float], d: list[float | None], cibles: list[float]) -> list[float | None]:
    """Instant où la voiture atteint chaque distance de `cibles` (triées), par
    interpolation linéaire entre deux échantillons. None si elle ne l'atteint
    pas, ou si le passage tombe dans un trou de données de plus de TROU_MAX_S."""
    out: list[float | None] = []
    n = len(t)
    j = 1
    for cible in cibles:
        while j < n and (d[j] is None or d[j] < cible):
            j += 1
        if j >= n:
            out.append(None)
            continue
        a = j - 1
        while a >= 0 and d[a] is None:
            a -= 1
        if a < 0 or d[a] >= cible or t[j] - t[a] > TROU_MAX_S:
            out.append(None)
            continue
        w = (cible - d[a]) / (d[j] - d[a])
        out.append(t[a] + w * (t[j] - t[a]))
    return out
