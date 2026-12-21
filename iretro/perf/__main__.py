"""Analyse de performance en ligne de commande.

  python -m iretro.perf iRacingRetro/courses/<course>      une course
  python -m iretro.perf --tout                             toutes les courses de iRacingRetro/courses
  python -m iretro.perf <course> --redecouper              refaire le découpage en virages du circuit
  python -m iretro.perf.synthetique                        course synthétique pour essayer sans iRacing

Code de retour : 0 si tout va bien, 1 en cas d'échec.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import analyser_dossier


def _t(x):
    if x is None:
        return "?"
    m, s = divmod(x, 60)
    return f"{int(m)}:{s:06.3f}" if m else f"{s:.3f} s"


def resume(doc: dict) -> str:
    r, cmp_ = doc["resume"], doc["comparaison"]
    lignes = [
        f"{doc['course']} : {doc['decoupage']['nb_virages']} virages ({doc['decoupage']['source']}), "
        f"{r['tours_propres']} tours propres.",
        f"  meilleur tour {_t(r['meilleur_tour_s'])}, théorique {_t(r['tour_theorique_s'])} "
        f"(gain possible {r['gain_theorique_s']} s), régularité {r['regularite_tours_s']} s.",
    ]
    par_id = {e["virage"]: e for e in cmp_["virages"]}
    for titre, cle in (("points forts", "points_forts"), ("points faibles", "points_faibles")):
        if cmp_[cle]:
            lignes.append(f"  {titre} : " + ", ".join(
                f"{v} ({par_id[v]['ecart_a_rythme_egal_s']:+.2f} s, rang {par_id[v]['rang']}"
                f"/{par_id[v]['pilotes_compares'] + 1})" for v in cmp_[cle]))
    return "\n".join(lignes)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier", nargs="?", type=Path, help="iRacingRetro/courses/<course>/")
    p.add_argument("--tout", action="store_true", help="toutes les courses de iRacingRetro/courses")
    p.add_argument("--redecouper", action="store_true", help="refaire le découpage en virages du circuit")
    a = p.parse_args(argv)
    if a.tout:
        from ..common import DATA_DIR
        dossiers = sorted(f.parent for f in (Path(DATA_DIR) / "courses").glob("*/course.json"))
    elif a.dossier:
        dossiers = [a.dossier]
    else:
        p.error("donner le dossier de la course, ou --tout")
    echecs = 0
    for d in dossiers:
        try:
            print(resume(analyser_dossier(d, redecouper=a.redecouper)))
        except Exception as e:  # une course ratée n'empêche pas les autres
            echecs += 1
            print(f"Échec de l'analyse pour {d} : {type(e).__name__}: {e}", file=sys.stderr)
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
