"""Télémétrie (.ibt) en ligne de commande.

  python -m iretro.telemetrie iRacingRetro/courses/<course>     rattacher et découper une course
  python -m iretro.telemetrie --tout                            toutes les courses
  python -m iretro.telemetrie <course> --comparer V3            mon meilleur et mon pire passage au V3
  python -m iretro.telemetrie <course> --comparer V3-T4 V3-T7   deux passages précis
  python -m iretro.telemetrie --ibt fichier.ibt                 un .ibt seul (essais), sans rien écrire
  python -m iretro.telemetrie --liste                           les .ibt trouvés et ce qu'ils contiennent
  python -m iretro.telemetrie.synthetique                       télémétrie synthétique pour essayer

Les .ibt sont cherchés dans Documents/iRacing/telemetry (ailleurs : --dossier-ibt, le
réglage `telemetrie` de config.toml, ou la variable IRETRO_TELEMETRIE).

Code de retour : 0 si tout va bien, 1 en cas d'échec, 2 si aucune télémétrie
ne correspond à la course (rien n'est écrit).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import AucuneTelemetrie, analyser_dossier, analyser_ibt, charger, comparer, extraction

AUCUNE = 2


def _m(x):
    return "?" if x is None else f"{x:.0f} m"


SOURCES = {"analyse.json": "ceux de l'analyse de performance", "circuit reference": "référence du circuit",
           "telemetry speed (provisional)": "provisoires, tirés de ma vitesse"}


def resume(doc: dict) -> str:
    ps = doc["passes"]
    src = doc["segmentation"]["source"]
    lignes = [f"{doc['race']} : {len(doc['segmentation']['corners'])} virages ({SOURCES.get(src, src)}), "
              f"{len({p['lap'] for p in ps})} tours, télémétrie {', '.join(doc['telemetry']['sources'])}."]
    for v in doc["corners"]:
        c = v.get("comparison")
        if not c:
            lignes.append(f"  {v['corner']} : {v['clean_passes']} passage(s) propre(s), pas de comparaison")
            continue
        lignes.append(f"  {v['corner']} : freinage médian à {_m(v.get('median_brake_start_m'))}, "
                      f"meilleur {v['best']}, pire {v['worst']} : " + " ".join(c["findings"][:3]))
    return "\n".join(lignes)


def montrer(c: dict) -> str:
    return "\n".join([f"{c['a']} (A) contre {c['b']} (B) :"] + [f"  - {x}" for x in c["findings"]])


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier", nargs="?", type=Path, help="iRacingRetro/courses/<course>/")
    p.add_argument("--tout", action="store_true", help="toutes les courses de iRacingRetro/courses")
    p.add_argument("--dossier-ibt", type=Path, help="dossier des .ibt (défaut : Documents/iRacing/telemetry)")
    p.add_argument("--reextraire", action="store_true", help="relire les .ibt même si telemetrie.json.gz existe")
    p.add_argument("--comparer", nargs="+", metavar="PASSAGE", help="V3 (meilleur contre pire) ou V3-T4 V3-T7")
    p.add_argument("--ibt", type=Path, help="analyser un .ibt seul, sans course (rien n'est écrit)")
    p.add_argument("--session", type=int, help="avec --ibt : numéro de session à garder (défaut : la dernière)")
    p.add_argument("--liste", action="store_true", help="lister les .ibt trouvés")
    a = p.parse_args(argv)

    if a.liste:
        d = a.dossier_ibt or extraction.dossier_ibt_defaut()
        fichiers = sorted(Path(d).glob("*.ibt")) if Path(d).is_dir() else []
        if not fichiers:
            print(f"Aucun .ibt dans {d}")
        for f in fichiers:
            i = extraction.infos(f)
            print(f"{f.name} : " + (f"sous-session {i['subsession_id']}, circuit {i['circuit_id']}, "
                                    f"sessions {i['sessions']}, {i['enregistrements']} enregistrements"
                                    if i else "illisible"))
        return 0
    if a.ibt:
        try:
            doc = analyser_ibt(a.ibt, a.session)
        except Exception as e:  # noqa: BLE001
            print(f"Échec : {type(e).__name__}: {e}", file=sys.stderr)
            return 1
        print(resume(doc))
        if a.comparer:
            v = next((x for x in doc["corners"] if x["corner"] == a.comparer[0]), None)
            if v and v.get("comparison"):
                print(montrer(v["comparison"]))
        return 0
    if a.comparer:
        if not a.dossier:
            p.error("--comparer : donner le dossier de la course")
        try:
            if len(a.comparer) == 1:
                doc = charger(a.dossier) or analyser_dossier(a.dossier, a.dossier_ibt)
                v = next((x for x in doc["corners"] if x["corner"] == a.comparer[0]), None)
                if not v or not v.get("comparison"):
                    print(f"Pas de comparaison possible au {a.comparer[0]} (moins de 2 passages propres ?)")
                    return 1
                c = v["comparison"]
            else:
                c = comparer(a.dossier, a.comparer[0], a.comparer[1])
        except AucuneTelemetrie as e:
            print(e, file=sys.stderr)
            return AUCUNE
        except Exception as e:  # noqa: BLE001
            print(f"Échec : {type(e).__name__}: {e}", file=sys.stderr)
            return 1
        print(montrer(c))
        return 0

    if a.tout:
        from ..common import DATA_DIR
        dossiers = sorted(f.parent for f in (Path(DATA_DIR) / "courses").glob("*/course.json"))
    elif a.dossier:
        dossiers = [a.dossier]
    else:
        p.error("donner le dossier de la course, ou --tout, --ibt, --liste")
    echecs = aucune = 0
    for d in dossiers:
        try:
            print(resume(analyser_dossier(d, a.dossier_ibt, reextraire=a.reextraire)))
        except AucuneTelemetrie as e:
            aucune += 1
            print(f"Pas de télémétrie : {e}")
        except Exception as e:  # noqa: BLE001 - une course ratée n'empêche pas les autres
            echecs += 1
            print(f"Échec de la télémétrie pour {d} : {type(e).__name__}: {e}", file=sys.stderr)
    if echecs:
        return 1
    return AUCUNE if aucune and len(dossiers) == 1 else 0


if __name__ == "__main__":
    sys.exit(main())
