"""Bilan de la semaine en ligne de commande.

  python -m iretro.semaine                       liste des semaines
  python -m iretro.semaine --derniere            semaine de la course la plus récente
  python -m iretro.semaine <clé>                 une semaine (clé donnée par la liste)
  python -m iretro.semaine --tout                toutes les semaines
  python -m iretro.semaine.synthetique           semaine synthétique pour essayer sans iRacing

  --analyser    lance d'abord iretro.perf sur les courses dont l'analyse manque ou a vieilli
  --racine DIR  autre dossier iRacingRetro/ (par défaut celui de l'outil)

Code de retour : 0 si tout va bien, 1 en cas d'échec.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import calculer, lister


def _t(x):
    if x is None:
        return "?"
    m, s = divmod(x, 60)
    return f"{int(m)}:{s:06.3f}" if m else f"{s:.3f} s"


def resume(doc: dict) -> str:
    s = doc["semaine"]
    lignes = [f"{doc['cle']} : {s['circuit']['nom_affiche']} / {s['voiture']['nom']}, "
              f"{s['nb_courses']} course(s) du {s['du'][:10]} au {s['au'][:10]}."]
    lignes += [f"  ! {a}" for a in doc["avertissements"]]
    couleurs = [f"{v['id']} {v['couleur'] or '?'}" for v in doc["carte"]["virages"]]
    if couleurs:
        lignes.append("  virages : " + ", ".join(couleurs))
    lignes += [f"  - {f['titre']} : {f['texte']}" for f in doc["faits"]]
    m = doc["montage"]
    lignes.append(f"  montage de la semaine : {len(m['moments'])} moment(s), {m['duree_s']} s")
    return "\n".join(lignes)


def analyser_manquantes(racine: Path, noms: list[str]) -> None:
    """--analyser : l'analyse de performance (iretro.perf) des courses dont analyse.json manque ou
    n'est plus à jour, lancée ici, par la ligne de commande, et non par la brique de la semaine."""
    from .. import perf
    for nom in noms:
        d = racine / "courses" / nom
        if not perf.a_jour(d, racine):
            perf.analyser_dossier(d, racine)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cle", nargs="?", help="clé de la semaine (voir la liste)")
    p.add_argument("--derniere", action="store_true", help="semaine de la course la plus récente")
    p.add_argument("--tout", action="store_true", help="toutes les semaines")
    p.add_argument("--analyser", action="store_true", help="lancer d'abord l'analyse de performance si besoin")
    p.add_argument("--racine", type=Path, help="dossier iRacingRetro/")
    a = p.parse_args(argv)
    if a.racine:
        racine = a.racine
    else:
        from ..common import DATA_DIR
        racine = Path(DATA_DIR)
    semaines = lister(racine)
    if a.tout:
        cles = list(semaines)
    elif a.derniere:
        from .donnees import lire_course
        dates = {k: max((lire_course(racine / "courses" / n).date for n in v), default="") for k, v in semaines.items()}
        cles = [max(dates, key=dates.get)] if dates else []
    elif a.cle:
        if a.cle not in semaines:
            print(f"Semaine inconnue : {a.cle}", file=sys.stderr)
            return 1
        cles = [a.cle]
    else:
        for k, v in semaines.items():
            print(f"{k}  ({len(v)} course(s) : {', '.join(v)})")
        return 0
    echecs = 0
    for k in cles:
        try:
            if a.analyser:
                analyser_manquantes(racine, semaines.get(k) or [])
            print(resume(calculer(racine, k)))
        except Exception as e:  # une semaine ratée n'empêche pas les autres
            echecs += 1
            print(f"Échec du bilan de la semaine {k} : {type(e).__name__}: {e}", file=sys.stderr)
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
