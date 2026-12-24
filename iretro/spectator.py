"""Analyser la course d'un autre pilote : replay enregistré en spectateur, ou pilote de ma propre course.

La trace d'un replay contient toutes les voitures, mais ses lecteurs racontent la course de
`player.car_idx`, la mienne. Ici, la même trace est récrite dans un dossier à part avec un autre pilote à cette
place, puis passe par les briques habituelles : course.json, analyse.json et events.json sont alors ceux
de ce pilote, dans les mêmes formats.

Le dossier va dans `iRacingRetro/spectateur/`, jamais dans `courses/` : mes statistiques, Mes courses et
La semaine ne le voient pas. Ce que le replay ne donne que pour la voiture de celui qui l'a enregistré (cap,
vitesse, compteur d'incidents) est ignoré : pas de tracé du circuit.

  python -m iretro.scan_replay -o trace.jsonl.gz                  (replay ouvert dans iRacing)
  python -m iretro.spectator trace.jsonl.gz                       les pilotes de la course
  python -m iretro.spectator trace.jsonl.gz --pilote 12           par numéro de voiture, ou par nom

Bibliothèque standard seulement : tourne sous Windows et Linux, sans iRacing.
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import shutil
import sys
from pathlib import Path

from . import compat
from .common import DATA_DIR
from .formats import TRACE
from .trace import race_drivers, read_raw


def find_driver(drivers: dict[int, dict], wanted: str) -> int:
    """La voiture d'un pilote désigné par son numéro, son nom, ou une partie de son nom que lui seul porte."""
    wanted = str(wanted).strip().lstrip("#")
    by_number = [c for c, d in drivers.items() if str(d.get("CarNumber")) == wanted]
    if len(by_number) == 1:
        return by_number[0]
    names = {c: str(d.get("UserName") or "").casefold() for c, d in drivers.items()}
    exact = [c for c, n in names.items() if n == wanted.casefold()]
    found = exact or [c for c, n in names.items() if wanted and wanted.casefold() in n]
    if len(found) != 1:
        what = "aucun pilote ne correspond" if not found else "plusieurs pilotes correspondent"
        raise ValueError(f"{what} à « {wanted} »")
    return found[0]


def follow(trace_file: Path, folder: Path, car: int) -> Path:
    """Écrit dans `folder` la trace de `trace_file` racontée du point de vue de `car`. Seul l'en-tête change :
    `player`. Le pilote qui a enregistré le replay reste dans `session.DriverInfo.DriverCarIdx`."""
    header, _, _ = read_raw(trace_file)
    driver = race_drivers(header.get("session")).get(car)
    if driver is None:
        raise ValueError(f"la voiture {car} n'a pas de pilote dans ce replay")
    player = {"car_idx": car, "car_number": driver.get("CarNumber"),
              "car_number_raw": driver.get("CarNumberRaw"), "name": driver.get("UserName")}
    out = TRACE.path(folder)
    if out.exists() and out.resolve() == Path(trace_file).resolve():
        raise ValueError("la trace d'origine ne se remplace pas : choisir un autre dossier")
    folder.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part")
    opened = gzip.open if str(trace_file).endswith(".gz") else open
    with opened(trace_file, "rt", encoding="utf-8") as src, gzip.open(tmp, "wt", encoding="utf-8") as dst:
        for line in src:
            if '"header"' in line[:200] and (row := json.loads(line)).get("type") == "header":
                line = json.dumps({**row, "player": player}, ensure_ascii=False) + "\n"
            dst.write(line)
    shutil.copystat(trace_file, tmp)   # la date de la course vient de celle du fichier
    tmp.replace(out)
    return out


def analyse(trace_file: Path, car: int, folder: Path, say=print) -> dict:
    """La course de `car`, de la trace à events.json, dans `folder` ; rend son course.json."""
    from . import course_data, events, perf
    follow(trace_file, folder, car)
    course = course_data.extraire(folder, say=say)
    perf.analyser_dossier(folder)
    events.build(folder, say=say)
    return course


def folder_name(trace_file: Path, driver: dict) -> str:
    """Le nom du dossier : celui de la course (ou du fichier, hors d'un dossier de course), puis le pilote."""
    race = trace_file.parent.name if trace_file.name == TRACE.filename else trace_file.name.split(".")[0]
    who = re.sub(r"\W+", "_", str(driver.get("UserName") or driver.get("CarNumber") or "pilote")).strip("_")
    return f"{race}-{who}"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("trace", type=Path)
    p.add_argument("--pilote", help="numéro de voiture ou nom ; sans lui, la liste des pilotes")
    p.add_argument("--dossier", type=Path, help="dossier de sortie (sinon iRacingRetro/spectateur/<course>-<pilote>)")
    a = p.parse_args(argv)
    try:
        header, _, _ = read_raw(a.trace)
        drivers = race_drivers(header.get("session"))
        if not a.pilote:
            for _, d in sorted(drivers.items(), key=lambda x: compat.to_int(x[1].get("CarNumberRaw")) or 0):
                print(f"{d.get('CarNumber') or '?':>4}  {d.get('UserName') or '?'}")
            return 0
        car = find_driver(drivers, a.pilote)
        analyse(a.trace, car, a.dossier or Path(DATA_DIR) / "spectateur" / folder_name(a.trace, drivers[car]))
    except (OSError, ValueError) as e:
        print(f"Échec : {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
