"""Découpage du circuit en virages.

Le replay ne dit pas où sont les virages. On les retrouve dans le **profil de
vitesse** : la vitesse de toutes les voitures, déduite de leur avancement
entre deux échantillons, moyennée (médiane) tous les ~10 m du tour sur leurs
tours propres. Chaque creux marqué de ce profil est un virage (son point le
plus lent est l'apex) ; les courbes passées à fond, sans perte de vitesse,
n'en sont pas.

Chaque virage devient un tronçon du tour, qui va du point le plus rapide
avant son freinage jusqu'au point le plus rapide avant le virage suivant :
entrée, apex, sortie et la ligne droite qui suit (là où se paie une mauvaise
sortie). Le premier tronçon part de la ligne, le dernier y arrive, si bien
que les tronçons couvrent exactement le tour : la somme des temps par virage
est le temps du tour.

Pour que les virages restent les mêmes d'une course à l'autre (comparaison
d'une semaine à l'autre), le premier découpage d'un circuit est gardé comme
référence dans iRacingRetro/circuits/<id du circuit>/decoupage.json et
réutilisé ensuite. Ce fichier peut être corrigé à la main : noms des virages
(« Eau Rouge »), virages fusionnés ou ajoutés.
"""
from __future__ import annotations

import statistics
import time
from pathlib import Path

from ..corner_names import official_number
from ..formats import DECOUPAGE
from .donnees import EN_PISTE, Course

FORMAT, VERSION = DECOUPAGE.name, DECOUPAGE.version   # format décrit dans iretro.formats
PAS_M = 10.0               # largeur d'une case du profil de vitesse
CASES_MIN, CASES_MAX = 200, 1500
LISSAGE_M = 20.0           # demi-largeur de la moyenne glissante (deux passes)
PROFONDEUR_MIN = 0.03      # un creux doit faire perdre au moins 3 % de la vitesse maximale : le lissage gomme
                           # la moitié d'une courte remontée (Red Bull Ring, 9 et 10 : 20 km/h réels, 9 au profil)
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


def depuis_profil(v: list[float], longueur_m: float | None) -> list[dict]:
    """Virages (tronçons qui couvrent le tour) à partir du profil de vitesse."""
    n = len(v)
    apex = creux(v)
    if not apex:
        return [{"id": "V1", "nom": "V1", "debut_pct": 0.0, "fin_pct": 1.0, "apex_pct": None}]
    bornes = [0.0]
    for a, b in zip(apex, apex[1:]):
        haut = max(range(a, b + 1), key=lambda i: v[i])
        bornes.append((haut + 0.5) / n)
    bornes.append(1.0)
    kmh = (longueur_m or 0) * 3.6
    out = []
    for k, i in enumerate(apex):
        deb, fin = bornes[k], bornes[k + 1]
        avant = [v[j % n] for j in range(int(deb * n), i + 1)] or [v[i]]
        out.append({
            "id": f"V{k + 1}", "nom": f"V{k + 1}",
            "debut_pct": round(deb, 4), "fin_pct": round(fin, 4), "apex_pct": round((i + 0.5) / n, 4),
            "vitesse_apex_kmh": round(v[i] * kmh, 1) if kmh else None,   # médiane de toutes les voitures
            "vitesse_max_avant_kmh": round(max(avant) * kmh, 1) if kmh else None,
        })
    return out


def numeroter(virages: list[dict], circuit_id) -> list[dict]:
    """Donne à chaque virage son numéro officiel (« V9 ») quand on les connaît tous.
    Une courbe prise à fond n'est pas un virage du découpage : sans cela, le virage 6 s'appellerait V4.
    Deux creux dans le même virage officiel n'en font qu'un, à l'apex du plus lent."""
    out: list[dict] = []
    numeros: list[int] = []
    for x in virages:
        n = official_number(circuit_id, x["apex_pct"])
        if n is None or (numeros and n < numeros[-1]):
            return virages
        if numeros and n == numeros[-1]:
            avant = out[-1]
            lent = min(avant, x, key=lambda y: y.get("vitesse_apex_kmh") or 0.0)
            out[-1] = lent | {"debut_pct": avant["debut_pct"], "fin_pct": x["fin_pct"],
                              "vitesse_max_avant_kmh": avant.get("vitesse_max_avant_kmh")}
        else:
            out.append(x)
            numeros.append(n)
    return [x | {"id": f"V{n}", "nom": f"V{n}"} for x, n in zip(out, numeros)]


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


def ecrire_reference(chemin: Path, course: Course, virages: list[dict]) -> dict:
    c = course.manifeste.get("circuit") or {}
    ref = {
        "format": FORMAT, "version": VERSION, "circuit_id": c.get("id"), "circuit": c.get("nom_affiche"),
        "configuration": c.get("configuration"), "longueur_m": course.longueur_m,
        "source": "profil de vitesse", "depuis_course": course.id, "cree_le": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "virages": virages,
    }
    DECOUPAGE.write(chemin, ref)
    return ref


def decouper(course: Course, racine: Path | None, redecouper: bool = False) -> tuple[list[dict], dict]:
    """Virages de la course : la référence du circuit si elle existe, sinon un
    découpage tiré du profil de vitesse, gardé comme référence. Renvoie les
    virages et la description de leur origine."""
    circuit_id = (course.manifeste.get("circuit") or {}).get("id")
    chemin = chemin_reference(racine, circuit_id) if racine else None
    ref = None if redecouper else lire_reference(chemin)
    n = nb_cases(course.longueur_m)
    profil = profil_vitesse(course, n)
    if ref:
        virages = ref["virages"]
        origine = "référence du circuit"
    else:
        virages = numeroter(depuis_profil(profil, course.longueur_m), circuit_id)
        origine = "profil de vitesse de cette course"
        if chemin:
            ecrire_reference(chemin, course, virages)
    info = {
        "source": origine,
        "reference": chemin.relative_to(racine).as_posix() if chemin and chemin.exists() else None,
        "profil_vitesse_kmh": [round(x * (course.longueur_m or 0) * 3.6, 1) for x in profil] if course.longueur_m else None,
    }
    return virages, info
