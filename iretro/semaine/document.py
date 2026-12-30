"""Le bilan complet d'une semaine (semaine.json, docs/format-semaine.md), assemblé à partir des calculs de
chaque module.

Principes : les métriques viennent avec leur contexte, les incidents ne sont qu'un contexte, rien ne
dépend de l'iRating. Les calculs sont des fonctions pures : l'appli peut en appeler un seul.
"""
from __future__ import annotations

import time

from ..formats import SEMAINE
from ..perf.progression import progression as progression_courses
from ..version import code_version
from .donnees import CourseSemaine, one_per_race
from .evenements import mes_erreurs, zones_de_depassement
from .evolution import evolution
from .faits import faits
from .moments import action_de_la_semaine, montage_semaine, tous_les_moments
from .virages import (carte_des_virages, comparaison_semaine, decoupage_commun, ecarts_aux_autres,
                      enchainements_semaine, passages_par_virage)

FORMAT, VERSION = SEMAINE.name, SEMAINE.version   # format décrit dans iretro.formats


def bilan(cle: str, courses: list[CourseSemaine], reference: dict | None = None,
          chemin_reference: str | None = None) -> dict:
    """Le bilan complet de la semaine `cle` (courses de la plus ancienne à la plus récente)."""
    if not courses:
        raise ValueError(f"aucune course pour la semaine {cle}")
    der = courses[-1].manifeste
    virages, ok, avert = decoupage_commun(courses, reference)
    avert += [f"{c.id} : pas d'événements lisibles, ses dépassements et mes fautes ne sont pas comptés (python -m iretro.events)"
              for c in courses if c.evenements is None]
    passages = passages_par_virage(courses, ok, virages)
    ecarts = ecarts_aux_autres(courses, ok)
    carte = carte_des_virages(virages, passages, ecarts)
    cmp_ = comparaison_semaine(virages, ecarts)
    races = one_per_race(courses)
    evo = evolution(races)
    ench = enchainements_semaine(courses, ok)
    prog = progression_courses([c.analyse for c in races if c.id in ok])
    trace = next((c for c in reversed(courses) if c.circuit), None)
    plan = trace.circuit if trace else None
    dep = zones_de_depassement(courses, ok, virages, plan)
    moments = tous_les_moments(courses)
    action = action_de_la_semaine(moments)
    circuit, voiture, serie = der.get("circuit") or {}, der.get("voiture") or {}, der.get("serie") or {}
    return {
        "format": FORMAT, "version": VERSION, "cle": cle,
        "calcul": {"le": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "outil": code_version(),
                   "courses": [{"id": c.id, "date": c.date, "analyse": c.analyse is not None, "virages": c.id in ok}
                               for c in courses]},
        "semaine": {"saison_id": serie.get("saison_id"), "semaine": serie.get("semaine"), "serie_id": serie.get("id"),
                    "categorie": serie.get("categorie"),
                    "circuit": {k: circuit.get(k) for k in ("id", "nom_affiche", "configuration", "longueur_m")},
                    "voiture": {k: voiture.get(k) for k in ("id", "nom", "classe")},
                    "du": courses[0].date, "au": courses[-1].date, "nb_courses": len(races)},
        "avertissements": avert,
        "carte": {"trace": f"courses/{trace.id}/circuit.json" if trace else None,
                  "decoupage": chemin_reference if reference else None, "virages": carte},
        "passages": passages,
        "comparaison": cmp_,
        "evolution": evo,
        "progression": prog,
        "enchainements": ench,
        "depassements": dep,
        "mistakes": mes_erreurs(courses, ok, virages, plan),
        "faits": faits(courses, carte, cmp_, evo, dep, action, circuit.get("longueur_m"), ench, prog),
        "action_de_la_semaine": action,
        "montage": montage_semaine(moments, action),
    }
