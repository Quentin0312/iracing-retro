"""Trace d'un replay (`trace.jsonl.gz`) : docs/format-trace.md.

Écrite par le parcours du replay (`scan_replay`), lue par `iretro.trace`.
Une ligne JSON par enregistrement, chacune avec un champ « type » :
  header    première ligne : format, version, voiture du joueur, variables
            lues, caméras, infos de session, version d'iRacing ;
  s         un échantillon : SessionTime, variables scalaires, tableaux CarIdx*
            de toutes les voitures ;
  incident  un marqueur d'incident du replay (SessionTime, CarIdx) ;
  session   les infos de session relues à la fin du parcours (résultats).

Versions : 1.0 = en-tête sans « format » ni « version » ; 1.1 = bloc
« iracing » et « available_vars ». Une trace 1.0 se lit comme une 1.1
(son bloc « iracing » est complété depuis les infos de session).
"""
from __future__ import annotations

import gzip
import json
import zlib
from pathlib import Path

from .. import compat
from .core import Format

LINE_HEADER, LINE_SAMPLE, LINE_INCIDENT, LINE_SESSION = "header", "s", "incident", "session"


def _upgrade(header: dict) -> dict:
    # 1.0 → 1.1 : bloc « iracing » (version du simulateur), toujours les mêmes clés
    header["iracing"] = compat.merge_info(header.get("iracing"),
                                          compat.iracing_info(compat.as_dict(header.get("session"))))
    return header


TRACE = Format(name="iretro.trace", version="1.1", filename="trace.jsonl.gz", page="format-trace.md",
               legacy_unnamed=True, upgrade=_upgrade)


def _open(path: Path):
    return gzip.open(path, "rt", encoding="utf-8") if str(path).endswith(".gz") else open(path, encoding="utf-8")


def read_session(path: str | Path) -> dict:
    """Les infos de session de l'en-tête d'une trace, sans lire la suite ; vide si elles manquent."""
    try:
        with _open(Path(path)) as f:
            header = json.loads(f.readline())
    except (OSError, EOFError, ValueError, zlib.error):
        return {}
    return compat.as_dict(header.get("session")) if isinstance(header, dict) else {}


def read_raw(path: str | Path) -> tuple[dict, list[dict], list[tuple[float, int | None]]]:
    """Lit une trace sans la transformer : en-tête, échantillons, marqueurs.

    Une ligne {"type": "session", "session": {...}} (infos de session relues à
    la fin du parcours, avec les résultats) remplace les infos de l'en-tête.

    Lecture tolérante : une ligne illisible est sautée, une trace coupée net
    (PC éteint pendant l'écriture) est lue jusqu'à la coupure, un type de
    ligne inconnu est ignoré, et les variables renommées par iRacing sont
    remises sous leur nom habituel (compat.normalise_row). Ce qui a été sauté
    est noté dans header["read_issues"]. Une trace d'une version majeure plus
    récente que l'outil est refusée (FormatError).
    """
    header: dict = {}
    rows: list[dict] = []
    markers: list[tuple[float, int | None]] = []
    late_session = None
    bad, truncated = 0, False
    try:
        with _open(Path(path)) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    bad += 1
                    continue
                if not isinstance(obj, dict):
                    bad += 1
                    continue
                kind = obj.get("type")
                if kind == LINE_HEADER:
                    header = obj
                elif kind == LINE_INCIDENT:
                    t = compat.to_float(obj.get("SessionTime"))
                    if t is not None:
                        markers.append((t, compat.to_int(obj.get("CarIdx"))))
                elif kind == LINE_SAMPLE:
                    rows.append(compat.normalise_row(obj))
                elif kind == LINE_SESSION and isinstance(obj.get("session"), dict):
                    late_session = obj["session"]
    except (EOFError, zlib.error, gzip.BadGzipFile, UnicodeDecodeError) as e:
        if not header and not rows:
            raise ValueError(f"trace illisible : {path} ({e})") from e
        truncated = True
    header = dict(header)
    if late_session:
        merged = dict(compat.as_dict(header.get("session")))
        merged.update({k: v for k, v in late_session.items() if v})
        header["session"] = merged
    header = TRACE.check(header)   # FormatError si autre format ou version majeure plus récente
    if bad or truncated:
        header["read_issues"] = {"bad_lines": bad, "truncated": truncated}
    return header, rows, markers
