"""Découpage du circuit en virages.

Le replay ne dit pas où sont les virages. Deux façons de le savoir :

- les **virages livrés avec l'appli** (`iretro.corner_names`), saisis une fois
  pour toutes pour chaque circuit connu : toujours les mêmes tronçons, avec
  leur numéro officiel et leur vrai nom, quelle que soit la première course ;
- pour un autre circuit, le **profil de vitesse** : la vitesse de toutes les
  voitures, déduite de leur avancement entre deux échantillons, moyennée
  (médiane) tous les ~10 m du tour sur leurs tours propres. Chaque creux
  marqué de ce profil est un virage ; les courbes passées à fond, sans perte
  de vitesse, n'en sont pas.

Chaque virage devient un tronçon du tour, qui va du point le plus rapide
avant son freinage jusqu'au point le plus rapide avant le virage suivant :
entrée, apex (son point le plus lent), sortie et la ligne droite qui suit (là
où se paie une mauvaise sortie). Le premier tronçon part de la ligne, le
dernier y arrive, si bien que les tronçons couvrent exactement le tour : la
somme des temps par virage est le temps du tour.

Pour que les virages restent les mêmes d'une course à l'autre (comparaison
d'une semaine à l'autre), le premier découpage d'un circuit est gardé comme
référence dans iRacingRetro/circuits/<id du circuit>/decoupage.json et
réutilisé ensuite. Ce fichier peut être corrigé à la main : noms des virages
(« Eau Rouge »), virages fusionnés ou ajoutés.
"""
from __future__ import annotations

import statistics
import time
from itertools import accumulate, pairwise
from pathlib import Path

from .. import corner_names
from ..circuit import turning
from ..formats import DECOUPAGE
from .donnees import EN_PISTE, Course

FORMAT, VERSION = DECOUPAGE.name, DECOUPAGE.version   # format décrit dans iretro.formats
PAS_M = 10.0               # largeur d'une case du profil de vitesse
CASES_MIN, CASES_MAX = 200, 1500
LISSAGE_M = 20.0           # demi-largeur de la moyenne glissante (deux passes)
PROFONDEUR_MIN = 0.03      # un creux doit faire perdre au moins 3 % de la vitesse maximale : le lissage gomme
                           # la moitié d'une courte remontée (Red Bull Ring, 9 et 10 : 20 km/h réels, 9 au profil)
MAX_SHIFT_PCT = 0.025      # la ligne d'arrivée d'iRacing n'est pas toujours à la place exacte de la vraie
MIN_MATCH = 0.75           # part des changements de direction du tracé qui doivent tomber, dans le bon sens, dans les
                           # virages livrés : mesuré, de 0,86 à 0,97 sur le bon tracé, 0,65 au plus sur un autre
MIN_DIP = 0.01             # creux qui donne l'apex d'un virage livré : le virage est connu, seul le bruit est à écarter
BY_SPEED = "profil de vitesse"     # `source` d'un découpage calculé, quand l'appli ne livre pas les virages du circuit
DOSSIER_REFERENCES = "circuits"
FICHIER_REFERENCE = DECOUPAGE.filename


# ---------------------------------------------------------------- profil de vitesse

def nb_cases(longueur_m: float | None) -> int:
    if not longueur_m:
        return 500
    return max(CASES_MIN, min(CASES_MAX, round(longueur_m / PAS_M)))


def profil_vitesse(course: Course, n: int) -> list[float]:
    """Vitesse médiane (en tours par seconde) dans chacune des n cases du tour,
    sur les tours propres de toutes les voitures, lissée."""
    cases: list[list[float]] = [[] for _ in range(n)]
    t = course.t
    for v in course.voitures.values():
        d, surf = v.distance, v.surface
        for tour in v.tours:
            if not tour.get("propre") or tour.get("debut_s") is None or tour.get("fin_s") is None:
                continue
            k0, k1 = course.index_a(tour["debut_s"]), course.index_a(tour["fin_s"]) + 1
            for a in range(k0, min(k1, len(t) - 1)):
                b = a + 1
                if d[a] is None or d[b] is None or surf[a] != EN_PISTE or surf[b] != EN_PISTE:
                    continue
                dd, dt = d[b] - d[a], t[b] - t[a]
                if dt <= 0 or dd <= 0 or dd > 0.05:
                    continue
                p = ((d[a] + d[b]) / 2) % 1.0
                cases[int(p * n) % n].append(dd / dt)
    prof: list[float | None] = [statistics.median(c) if c else None for c in cases]
    connus = [i for i, x in enumerate(prof) if x is not None]
    if len(connus) < n // 4:
        raise ValueError("pas assez de tours propres pour tracer le profil de vitesse")
    # cases vides : interpolation circulaire entre les voisines connues
    for i in range(n):
        if prof[i] is None:
            g = max((k for k in connus if k < i), default=connus[-1] - n)
            dr = min((k for k in connus if k > i), default=connus[0] + n)
            vg, vd = prof[g % n], prof[dr % n]
            prof[i] = vg + (vd - vg) * (i - g) / (dr - g)
    demi = max(1, round(LISSAGE_M / ((course.longueur_m or n * PAS_M) / n)))
    lisse = [float(x) for x in prof]  # type: ignore[arg-type]
    for _ in range(2):
        lisse = [sum(lisse[(i + k) % n] for k in range(-demi, demi + 1)) / (2 * demi + 1) for i in range(n)]
    return lisse


# ---------------------------------------------------------------- virages

def creux(v: list[float], profondeur_min: float = PROFONDEUR_MIN) -> list[int]:
    """Indices des creux marqués du profil (circulaire) : un creux compte si,
    de chaque côté, la vitesse remonte d'au moins profondeur_min × la vitesse
    maximale avant de redescendre plus bas que lui (proéminence topographique)."""
    n = len(v)
    vmax = max(v)
    seuil = profondeur_min * vmax
    out = []
    for i in range(n):
        if not (v[i] < v[i - 1] and v[i] <= v[(i + 1) % n]):
            continue
        hauts = []
        for sens in (-1, 1):
            m = v[i]
            for s in range(1, n):
                x = v[(i + sens * s) % n]
                if x < v[i]:
                    break
                m = max(m, x)
            else:
                m = vmax
            hauts.append(m)
        if min(hauts) - v[i] >= seuil:
            out.append(i)
    return out


def _segment(v: list[float], longueur_m: float | None, corner_id: str, name: str | None,
             start: float, end: float, apex: float) -> dict:
    """Un virage du découpage, avec la vitesse du profil à l'apex et avant le freinage."""
    n = len(v)
    i = int(apex * n)
    before = [v[j % n] for j in range(int(start * n), i + 1)] or [v[i]]
    kmh = (longueur_m or 0) * 3.6
    return {
        "id": corner_id, "nom": name,
        "debut_pct": round(start, 4), "fin_pct": round(end, 4), "apex_pct": round(apex, 4),
        "vitesse_apex_kmh": round(v[i] * kmh, 1) if kmh else None,   # médiane de toutes les voitures
        "vitesse_max_avant_kmh": round(max(before) * kmh, 1) if kmh else None,
    }


def depuis_profil(v: list[float], longueur_m: float | None) -> list[dict]:
    """Virages (tronçons qui couvrent le tour) à partir du profil de vitesse, numérotés dans l'ordre."""
    n = len(v)
    apex = creux(v)
    if not apex:
        return [{"id": "V1", "nom": "V1", "debut_pct": 0.0, "fin_pct": 1.0, "apex_pct": None}]
    bornes = [0.0] + [(max(range(a, b + 1), key=lambda i: v[i]) + 0.5) / n for a, b in pairwise(apex)] + [1.0]
    return [_segment(v, longueur_m, f"V{k}", f"V{k}", debut, fin, (i + 0.5) / n)
            for k, (i, (debut, fin)) in enumerate(zip(apex, pairwise(bornes)), 1)]


# ---------------------------------------------------------------- virages livrés avec l'appli

def align(shipped: list[dict], outline: dict) -> float | None:
    """Petit décalage (en part de tour) qui pose les virages livrés sur le tracé relevé dans le replay
    (circuit.json) ; None s'ils ne lui vont pas : un virage sans nom vaut mieux qu'un virage mal nommé."""
    angles = turning(outline)
    n = len(angles)
    total = [0.0, *accumulate(angles * 3)]     # trois tours : une fois décalé, un virage peut passer la ligne

    def turned(start: float, end: float, k: int) -> float:
        return total[n + round(end * n) + k] - total[n + round(start * n) + k]

    tries = []
    for k in range(-round(MAX_SHIFT_PCT * n), round(MAX_SHIFT_PCT * n) + 1):
        expected = found = 0.0
        end = shipped[-1]["end_pct"] - 1.0
        for c in shipped:
            found += abs(turned(end, c["start_pct"], k))      # entre deux virages, la piste ne devrait pas tourner
            if "turn" in c:
                angle = turned(c["start_pct"], c["end_pct"], k)
                expected += angle if c["turn"] == "R" else -angle
                found += abs(angle)
            end = c["end_pct"]
        tries.append((expected, -abs(k), k, found))
    expected, _, k, found = max(tries)
    return k / n if expected >= MIN_MATCH * found else None


def from_shipped(shipped: list[dict], shift: float, v: list[float], longueur_m: float | None) -> list[dict]:
    """Virages (tronçons qui couvrent le tour) livrés avec l'appli. Ce qui n'y est pas déjà mesuré l'est sur le
    profil de vitesse : l'apex est le creux le plus lent du virage (son milieu s'il se passe à fond), et le tronçon
    commence au point le plus rapide depuis le dernier creux du virage d'avant."""
    n = len(v)
    slow: dict[float, list[int]] = {}       # creux de chaque virage, rangés sous son début
    for i in creux(v, MIN_DIP):
        c = corner_names.closest(shipped, (i + 0.5) / n - shift)
        if c:
            slow.setdefault(c["start_pct"], []).append(i)
    corners = [c for c in shipped if "id" in c]

    def cell(pct: float) -> int:
        return min(max(int((pct + shift) * n), 0), n - 1)

    def dips(c: dict, otherwise: float) -> list[int]:
        return slow.get(c["start_pct"]) or [cell(otherwise)]

    def apex_of(c: dict) -> float:
        return c.get("apex_pct") or (min(dips(c, (c["start_pct"] + c["end_pct"]) / 2), key=lambda i: v[i]) + 0.5) / n

    def start_of(previous: dict, c: dict) -> float:
        between = range(max(dips(previous, previous["end_pct"])), min(dips(c, c["start_pct"])) + 1)
        return c.get("from_pct") or (max(between, key=lambda i: v[i]) + 0.5) / n

    bounds = [0.0] + [start_of(a, b) for a, b in pairwise(corners)] + [1.0]
    return [_segment(v, longueur_m, c["id"], c.get("name"), start, end, apex_of(c))
            for c, (start, end) in zip(corners, pairwise(bounds))]


def first_split(v: list[float], longueur_m: float | None, circuit_id, outline: dict | None = None
                ) -> tuple[list[dict], str]:
    """Les virages d'un circuit encore sans référence, et d'où ils viennent : ceux livrés avec l'appli s'ils
    vont au tracé (sans tracé, rien à vérifier), sinon les creux du profil de vitesse."""
    shipped = corner_names.corners(circuit_id)
    if not shipped:
        return depuis_profil(v, longueur_m), BY_SPEED
    shift = align(shipped, outline) if outline else 0.0
    if shift is None:
        # nom : null, pour que personne n'en cherche un parmi des virages livrés qui ne sont pas ceux-là
        return [x | {"nom": None} for x in depuis_profil(v, longueur_m)], \
            f"{BY_SPEED} (le tracé n'est pas celui des virages livrés)"
    return from_shipped(shipped, shift, v, longueur_m), "virages livrés avec l'appli"


def valider(virages: list[dict]) -> list[dict]:
    """Vérifie qu'un découpage (référence ou fichier corrigé à la main) couvre le tour."""
    if not virages:
        raise ValueError("découpage vide")
    if virages[0]["debut_pct"] != 0.0 or virages[-1]["fin_pct"] != 1.0:
        raise ValueError("le découpage doit partir de la ligne (0) et y revenir (1)")
    for a, b in zip(virages, virages[1:]):
        if a["fin_pct"] != b["debut_pct"] or not a["debut_pct"] < a["fin_pct"]:
            raise ValueError(f"tronçons non contigus entre {a['id']} et {b['id']}")
    ids = [x["id"] for x in virages]
    if len(set(ids)) != len(ids):
        raise ValueError("identifiants de virage en double")
    return virages


# ---------------------------------------------------------------- référence du circuit

def chemin_reference(racine: Path, circuit_id) -> Path | None:
    if circuit_id is None:
        return None
    return Path(racine) / DOSSIER_REFERENCES / str(circuit_id) / FICHIER_REFERENCE


def lire_reference(chemin: Path | None) -> dict | None:
    """Référence des virages du circuit ; None s'il n'y en a pas encore.
    Un fichier présent mais illisible ou d'une version plus récente lève une
    erreur au lieu d'être recalculé : il a pu être corrigé à la main, et le
    recalcul l'écraserait."""
    if not chemin or not Path(chemin).exists():
        return None
    try:
        ref = DECOUPAGE.load(chemin)   # FormatError (ValueError) si autre format ou version trop récente
    except FileNotFoundError as e:
        raise ValueError(f"{chemin} illisible : le corriger, ou relancer avec --redecouper pour le refaire") from e
    valider(ref["virages"])
    return ref


def ecrire_reference(chemin: Path, course: Course, virages: list[dict], source: str) -> dict:
    c = course.manifeste.get("circuit") or {}
    ref = {
        "format": FORMAT, "version": VERSION, "circuit_id": c.get("id"), "circuit": c.get("nom_affiche"),
        "configuration": c.get("configuration"), "longueur_m": course.longueur_m,
        "source": source, "depuis_course": course.id, "cree_le": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "virages": virages,
    }
    DECOUPAGE.write(chemin, ref)
    return ref


def outdated(ref: dict, circuit_id) -> bool:
    """Référence calculée sur la vitesse, jamais renommée, alors que l'appli livre maintenant les virages du circuit :
    il a été découpé par une version plus ancienne. Un découpage figé dans les virages livrés (`from_pct`) ne bouge pas."""
    shipped = corner_names.corners(circuit_id)
    return bool(shipped) and not any("from_pct" in c for c in shipped) \
        and ref.get("source") == BY_SPEED and all(x.get("nom") == x["id"] for x in ref["virages"])


def decouper(course: Course, racine: Path | None, redecouper: bool = False) -> tuple[list[dict], dict]:
    """Virages de la course : la référence du circuit si elle existe, sinon un
    premier découpage, gardé comme référence. Renvoie les virages et la
    description de leur origine."""
    circuit_id = (course.manifeste.get("circuit") or {}).get("id")
    chemin = chemin_reference(racine, circuit_id) if racine else None
    ref = None if redecouper else lire_reference(chemin)
    n = nb_cases(course.longueur_m)
    profil = profil_vitesse(course, n)
    # sans tour propre, le tracé peut contenir un tête-à-queue : il ne prouve rien pour ou contre les virages livrés.
    # Ils servent alors tels quels, et la référence attend une course qui les contrôle.
    outline = course.circuit if any(x.get("propre") for x in course.moi.tours) else None
    if ref and outline and outdated(ref, circuit_id):
        ref = None        # refaite une seule fois ; le lot remet ensuite à jour les courses d'avant (`perf.a_jour`)
    if ref:
        virages = ref["virages"]
        origine = "référence du circuit"
    else:
        virages, origine = first_split(profil, course.longueur_m, circuit_id, outline)
        if chemin and (outline or not corner_names.corners(circuit_id)):
            ecrire_reference(chemin, course, virages, origine)
    info = {
        "source": origine,
        "reference": chemin.relative_to(racine).as_posix() if chemin and chemin.exists() else None,
        "profil_vitesse_kmh": [round(x * (course.longueur_m or 0) * 3.6, 1) for x in profil] if course.longueur_m else None,
    }
    return virages, info
