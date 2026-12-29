"""Verdict d'iRacing tour par tour, pour tous les pilotes d'une course.

iRacing est la source de vérité des limites de piste et des incidents. Ses
résultats officiels notent, pour chaque tour de chaque pilote, ce qui s'y est
passé (`results/lap_data` du service de données du site : sortie de piste,
contact avec une voiture, contact avec le mur ou un objet, perte de contrôle,
passage au stand, remorquage...), même quand l'incident vaut 0x. Un tour où
iRacing note un incident ne compte pas pour son meilleur tour.

Le replay, lui, ne garde rien de ce verdict (seulement la surface sous chaque
voiture, quatre fois par seconde, et le meilleur tour retenu) : sur les 8
courses d'Oulton Park du 19/12/2026, la règle tirée du replay se trompait sur
un tour sur dix (contacts sans sortie, relevés hors piste qu'iRacing ne compte
pas). D'où ce fichier, durable, dans le dossier de la course :

  iracing_laps.json   (format iretro.iracing-laps, docs/format-iracing-laps.md)

Récupération : iRacing ne délivre plus d'accès automatique à son service de
données pour l'instant (création des identifiants OAuth suspendue). Les
réponses du service se récupèrent donc depuis une session connectée au site
(voir la page du format), puis :

  python -m iretro.iracing_laps DOSSIER_DE_LA_COURSE REPONSES.json

Sans ce fichier, ma télémétrie dit encore ce qu'iRacing m'a compté, à moi seul (`counted_incidents`).

Brique indépendante, bibliothèque standard seulement : tourne sous Windows et Linux.
"""
from __future__ import annotations

import argparse
import bisect
import sys
import time
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

from . import compat
from .formats import IRACING_LAPS, read_json

# Bits de `flags` d'un tour (service de données d'iRacing), relevés en regard de
# `lap_events` sur de vraies courses. Noms en anglais, ceux d'iRacing en snake_case.
FLAG_EVENTS = {
    1: "invalid", 2: "pitted", 4: "off_track", 8: "black_flag", 32: "contact", 64: "car_contact",
    128: "lost_control", 256: "discontinuity", 2048: "tow", 8192: "first_lap", 16384: "checkered",
}
# ce qu'iRacing compte comme incident sur un tour (0x compris)
INCIDENT_EVENTS = ("off_track", "contact", "car_contact", "lost_control")
# un tour qui n'est pas un tour de course normal (iRacing ne le chronomètre pas ou l'invalide)
NOT_RACING_EVENTS = ("invalid", "pitted", "tow", "discontinuity")
MATCH_TOL_S = 1.0  # écart toléré entre le passage de la ligne d'iRacing et celui relevé dans le replay
SAME_INCIDENT_S = 3.0    # hausses du compteur aussi proches : le même enchaînement
RECORDING_SLACK_S = 2.0  # au-delà, un trou de l'enregistrement
COUNT_DELAY_S = 0.6      # iRacing compte une sortie de piste 0,2 à 0,5 s après (11 sorties mesurées, 7 courses)


def events_from_flags(flags: int) -> list[str]:
    return [name for bit, name in FLAG_EVENTS.items() if flags & bit]


def _event_name(text: str) -> str:
    return str(text).strip().lower().replace(" ", "_")


def lap_entry(row: dict) -> dict | None:
    """Un tour du service de données ; None pour la ligne 0 (la grille, avant le départ)."""
    n = row.get("lap_number")
    if not isinstance(n, int) or n < 1:
        return None
    flags = int(row.get("flags") or 0)
    events = [_event_name(e) for e in row["lap_events"]] if isinstance(row.get("lap_events"), list) \
        else events_from_flags(flags)
    lap_time, end = row.get("lap_time"), row.get("session_time")
    incident = row.get("incident")
    return {
        "n": n,
        # fin du tour (passage de la ligne), même horloge que le replay : secondes de session
        "end_s": round(end / 10000, 4) if isinstance(end, (int, float)) and end > 0 else None,
        "time_s": round(lap_time / 10000, 4) if isinstance(lap_time, (int, float)) and lap_time > 0 else None,
        "flags": flags,
        "events": events,
        "incident": bool(incident) if incident is not None else any(e in INCIDENT_EVENTS for e in events),
    }


def build(subsession_id: int, drivers: list[dict], simsession_number: int = 0, source: str | None = None) -> dict:
    """Document iracing_laps.json. drivers : [{"cust_id", "name"?, "incidents"?, "laps": [lignes de
    results/lap_data]}]."""
    out = []
    for d in drivers:
        laps = sorted((x for x in map(lap_entry, d.get("laps") or []) if x), key=lambda x: x["n"])
        out.append({"cust_id": d["cust_id"], "name": d.get("name") or d.get("display_name"),
                    "incidents": d.get("incidents"), "laps": laps})
    return {
        "format": IRACING_LAPS.name, "version": IRACING_LAPS.version,
        "subsession_id": subsession_id, "simsession_number": simsession_number,
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "source": source or "iRacing data service: results/get, results/lap_data",
        "drivers": out,
    }


def from_responses(doc: dict) -> dict:
    """Document à partir des réponses du service de données rassemblées dans un fichier :
    {"results": <réponse de results/get>, "laps": {"<cust_id>": [lignes de results/lap_data]}}."""
    res = doc["results"]
    num = int(doc.get("simsession_number", 0))
    race = next(s for s in res["session_results"] if s.get("simsession_number") == num)
    laps = doc.get("laps") or {}
    drivers = [{"cust_id": r["cust_id"], "name": r.get("display_name"), "incidents": r.get("incidents"),
                "laps": laps.get(str(r["cust_id"])) or laps.get(r["cust_id"]) or []} for r in race["results"]]
    return build(res["subsession_id"], drivers, num)


# ---------------------------------------------------------------- lecture

def laps_by_driver(doc: dict | None) -> dict[int, dict]:
    """{cust_id: {"incidents": n, "laps": [tours]}} ; vide sans fichier."""
    if not doc:
        return {}
    return {d["cust_id"]: {"incidents": d.get("incidents"), "laps": [lap for lap in d.get("laps") or [] if isinstance(lap, dict)]}
            for d in doc.get("drivers") or [] if isinstance(d, dict) and d.get("cust_id") is not None}


def for_race(doc: dict | None, subsession_id) -> dict[int, dict]:
    """Comme `laps_by_driver`, mais vide si le fichier est celui d'une autre course (sous-session
    différente de celle du replay ; inconnue d'un côté : accepté). Seule règle de rapprochement,
    pour l'extraction et la détection des événements."""
    if doc and doc.get("subsession_id") is not None and compat.to_int(subsession_id) is not None \
            and compat.to_int(doc.get("subsession_id")) != compat.to_int(subsession_id):
        return {}
    return laps_by_driver(doc)


def lap_ending_at(laps: list[dict], end_s: float) -> dict | None:
    """Le tour d'iRacing qui finit au passage de la ligne relevé dans le replay à end_s.

    Rapprochés par l'heure de passage, pas par le numéro : après un remorquage, iRacing
    compte des tours que la voiture n'a pas parcourus, et les numéros ne se suivent plus."""
    best = min((lap for lap in laps if lap.get("end_s") is not None),
               key=lambda lap: abs(lap["end_s"] - end_s), default=None)
    return best if best is not None and abs(best["end_s"] - end_s) <= MATCH_TOL_S else None


def counts_for_best_lap(lap: dict) -> bool:
    """Le tour compte-t-il pour iRacing ? Ni incident (même 0x), ni stand, ni tour invalidé."""
    return not lap.get("incident") and not any(e in NOT_RACING_EVENTS for e in lap.get("events") or [])


class Rise(NamedTuple):
    """Une hausse du compteur de points d'incident gardé par ma télémétrie (voie `incident_count` de telemetrie.json.gz)."""
    since_s: float   # relevé d'avant
    at_s: float      # relevé qui la montre
    points: int      # points ajoutés
    # points de l'incident. 1 : sortie de piste ; 2 : perte de contrôle (ou choc contre un objet, qui vaut autant) ; au-delà : contact
    # fort avec une voiture. Un contact léger, à 0 point, n'y est pas (docs/connaissances/regles-des-simulateurs.md). D'un
    # enchaînement, seul le plus grave compte : le compteur monte alors de la différence (1 puis 2, 2 puis 4)
    total: int

    @property
    def dated(self) -> bool:
        """Faux pendant un trou de l'enregistrement : l'incident n'a pas d'instant."""
        return self.at_s - self.since_s <= RECORDING_SLACK_S


def counted_rises(channels: dict | None, start_s: float = float("-inf"), end_s: float = float("inf")) -> list[Rise]:
    """Chaque incident qu'iRacing m'a compté entre deux instants."""
    out: list[Rise] = []
    total, last = 0, float("-inf")
    for (since, before), (at, now) in pairwise(_counter(channels, start_s - SAME_INCIDENT_S, end_s)):
        if now <= before or (since < start_s < at and at - since > RECORDING_SLACK_S):   # pendant un trou : avant start_s ?
            continue
        points = now - before
        total = total + points if at - last <= SAME_INCIDENT_S and total + points in (2, 4) else points
        rise = Rise(since, at, points, total)
        last = at if rise.dated else float("-inf")
        if at > start_s:
            out.append(rise)
    return out


def counted_between(rises: list[Rise], start_s: float, end_s: float) -> bool:
    """iRacing m'a-t-il compté un incident arrivé entre ces deux instants ? Le compteur monte un peu après lui (COUNT_DELAY_S) :
    au début d'un virage, l'incident est peut-être celui de la fin du précédent, et compte pour les deux. Compté pendant un trou
    de l'enregistrement, il ne l'est que si le trou y tient tout entier : sinon le replay juge, comme sans télémétrie."""
    return any(start_s <= r.at_s and r.at_s - COUNT_DELAY_S <= end_s if r.dated else start_s <= r.since_s and r.at_s <= end_s
               for r in rises)


def _counter(channels: dict | None, start_s: float, end_s: float) -> list[tuple[float, int]]:
    """Les relevés du compteur, du dernier avant start_s au dernier avant end_s : (instant, points)."""
    t, count = (channels or {}).get("t") or [], (channels or {}).get("incident_count") or []
    span = range(max(0, bisect.bisect_right(t, start_s) - 1), min(len(count), bisect.bisect_right(t, end_s)))
    return [(t[i], count[i]) for i in span if count[i] is not None]


def may_miss_incidents(channels: dict | None, start_s: float, end_s: float) -> bool:
    """Un trou de l'enregistrement (ou pas de compteur) a pu cacher un incident entre ces deux instants."""
    seen = [at for at, _ in _counter(channels, start_s, end_s) if at > start_s]
    return any(b - a > RECORDING_SLACK_S for a, b in pairwise([start_s, *seen, end_s]))


def counted_incidents(channels: dict | None, start_s: float, end_s: float) -> list[str] | None:
    """Ce qu'iRacing m'a compté entre deux instants (`counted_rises`), comme `events` d'un tour d'iracing_laps.json. Rien de
    compté : None si un trou de l'enregistrement a pu le cacher."""
    names = {1: "off_track", 2: "lost_control"}
    events = list(dict.fromkeys(names.get(r.total, "car_contact") for r in counted_rises(channels, start_s, end_s)))
    return events if events or not may_miss_incidents(channels, start_s, end_s) else None


def read(folder: Path) -> dict | None:
    return IRACING_LAPS.read(folder)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Range le verdict d'iRacing tour par tour dans le dossier d'une course.")
    ap.add_argument("course", type=Path, help="dossier de la course (iRacingRetro/courses/<course>)")
    ap.add_argument("reponses", type=Path, help="réponses du service de données d'iRacing (voir la page du format)")
    a = ap.parse_args(argv)
    raw = read_json(a.reponses)
    if not isinstance(raw, dict):
        print(f"Fichier illisible : {a.reponses}", file=sys.stderr)
        return 1
    doc = raw if raw.get("format") == IRACING_LAPS.name else from_responses(raw)
    IRACING_LAPS.write(a.course, doc)
    n = sum(len(d["laps"]) for d in doc["drivers"])
    print(f"{a.course.name} : verdict d'iRacing pour {len(doc['drivers'])} pilotes, {n} tours.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
