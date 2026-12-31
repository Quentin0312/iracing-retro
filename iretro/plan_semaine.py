"""Monte le résumé de la semaine en un fichier vidéo à partager, à la demande.

L'appli lit déjà ce résumé (page La semaine, passages bout à bout, rien à encoder) : ce module ne sert
qu'à en sortir un fichier, avec le même habillage que la vidéo des moments forts d'une course.

Entrées, par les fichiers des autres briques :
- le bilan de la semaine (`iretro.semaine`), dont le bloc « montage » choisit les moments, leur ordre et la
  vidéo brute qui montre chacun ;
- la trace de chaque course, d'où viennent la place, le tour et les écarts affichés. Sans elle, le passage
  est monté sans ces données, avec un avertissement.

Sorties : semaines/<clé>/plan.json (docs/format-montage.md), puis videos/semaine-<clé>.mp4 avec --monter.

Usage : python -m iretro.plan_semaine [CLÉ] [--monter]   (sans clé : la liste des semaines)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import semaine
from .events import find_race
from .formats import COURSE, EVENTS, MONTAGE_PLAN, TRACE, time_jumps
from .highlights import LABELS, MOMENT_TYPES, closing_pace, overlay
from .plan_montage import DUELS, FAULTS, TYPES, fault_windows, on_tape, overlay_data, pace_entry
from .trace import load

KINDS = {"finish": "close_finish"}   # types de iretro.actions qui n'ont pas le nom de l'événement


def _race(folder: Path):
    """La trace d'une course et ce qu'on en tire, ou None si elle manque ou ne se lit pas."""
    file = TRACE.path(folder)
    if not file.exists():
        return None
    try:
        trace = load(file)
        return trace, find_race(trace)
    except (ValueError, OSError, EOFError):
        return None


def _pace(folder: Path, trace, moment: str) -> dict | None:
    """L'approche de l'adversaire avant ce moment (`highlights.pace`), d'après les événements de la course."""
    events = (EVENTS.read(folder) or {}).get("events") or []
    event = next((e for e in events if e["id"] == moment), None)
    if not event or not event.get("opponent") or MOMENT_TYPES.get(event["kind"]) not in DUELS:
        return None
    faults = fault_windows(e for e in events if MOMENT_TYPES.get(e["kind"]) in FAULTS)
    return closing_pace(trace, event["opponent"]["car_idx"], event["start_s"], faults)


def build(doc: dict, root: Path) -> tuple[dict, list[str]]:
    """Le plan de montage du résumé d'une semaine (`doc` : son bilan), et les avertissements."""
    root = Path(root)
    week = doc.get("semaine") or {}
    races: dict = {}
    entries, warnings = [], []
    for m in (doc.get("montage") or {}).get("moments") or []:
        video = m.get("video") or {}
        file = root / video["fichier"] if video.get("fichier") else None
        if file is None or not file.exists():
            warnings.append(f"moment {m['id']} sauté : vidéo introuvable ({file})")
            continue
        if m["course"] not in races:
            races[m["course"]] = _race(root / "courses" / m["course"])
            if races[m["course"]] is None:
                warnings.append(f"trace de {m['course']} absente ou illisible : place et écarts non affichés")
        start, end = m["debut_s"], m["fin_s"]
        kind = MOMENT_TYPES[KINDS.get(m["type"], m["type"])]
        entry = {"type": TYPES.get(kind, kind), "titre": LABELS[kind], "note": m.get("adversaire") or "",
                 "clip": str(file.resolve()), "debut_s": start, "fin_s": end,
                 "source": {"course": m["course"], "moment": m["moment"]}}
        if races[m["course"]] is not None:
            trace, race = races[m["course"]]
            entry["donnees"] = overlay_data(overlay(trace, race, start, end))
            entry["tours_total"] = race.laps
            pace = _pace(root / "courses" / m["course"], trace, m["moment"])
            if pace:
                entry["bandeaux"] = [{"t": start, "titre": entry["titre"], "note": entry["note"], "rythme": pace_entry(pace)}]
        entry = on_tape(entry, time_jumps(COURSE.read(root / "courses" / m["course"]) or {}))
        entries.append({**entry, "clip_debut_session_s": round(entry["debut_s"] - video["debut_video_s"], 3)})
    return {"course": {"circuit": (week.get("circuit") or {}).get("nom_affiche"),
                       "date": " au ".join(d[:10] for d in (week.get("du"), week.get("au")) if d)},
            "moments": entries}, warnings


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cle", nargs="?", help="clé de la semaine (voir la liste)")
    p.add_argument("--monter", action="store_true", help="faire la vidéo (videos/semaine-<clé>.mp4)")
    p.add_argument("--resolution", default="source")
    p.add_argument("--racine", type=Path, help="dossier iRacingRetro/ (par défaut celui de l'outil)")
    a = p.parse_args(argv)
    if a.racine is None:
        from .common import DATA_DIR
        a.racine = Path(DATA_DIR)
    weeks = semaine.lister(a.racine)
    if a.cle is None:
        for key, races in weeks.items():
            print(f"{key}  ({len(races)} course(s) : {', '.join(races)})")
        return 0
    if a.cle not in weeks:
        print(f"Semaine inconnue : {a.cle}", file=sys.stderr)
        return 1
    doc = semaine.charger(a.racine, a.cle) if semaine.a_jour(a.racine, a.cle) else None
    plan, warnings = build(doc or semaine.calculer(a.racine, a.cle, ecrire=False), a.racine)
    for w in warnings:
        print(f"Attention : {w}")
    if not plan["moments"]:
        print("Aucun moment filmé cette semaine : rien à monter.", file=sys.stderr)
        return 1
    file = semaine.chemin(a.racine, a.cle).with_name(MONTAGE_PLAN.filename)
    file.parent.mkdir(parents=True, exist_ok=True)
    MONTAGE_PLAN.write(file, plan)
    print(f"Plan de montage : {file} ({len(plan['moments'])} passages)")
    if a.monter:
        from .montage import ErreurPlan, monter
        try:
            monter(file, a.racine / "videos" / f"semaine-{a.cle}.mp4", resolution=a.resolution,
                   qualite="partage")
        except ErreurPlan as e:
            print(e, file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
