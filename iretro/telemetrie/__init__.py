"""Télémétrie de ma voiture (.ibt) : brique indépendante, sans interface.

Lit les fichiers .ibt qu'iRacing enregistre pendant que je roule (accélérateur,
frein, volant, rapport, vitesse, position sur le tour, à 60 Hz), les rattache
à la bonne course et à ses tours, et les découpe par virage avec le découpage
de l'analyse de performance (`iretro.perf`). Écrit dans le dossier de la course :

  telemetrie.json.gz   les voies utiles de la session de course (donnée durable,
                       le .ibt d'origine peut disparaître) ;
  pilotage.json        chaque passage dans chaque virage avec ses indicateurs
                       (point de freinage, pression, vitesse mini, remise des
                       gaz...), par virage mon meilleur passage comparé au pire, et mes
                       techniques de pilotage détectées, datées (`techniques`), les repères de la
                       voiture qui servent à les juger (`car`) et le budget d'adhérence (`grip`).

Ne dépend pas d'iRacing ; bibliothèque standard seulement (PyYAML s'il est là) :
tourne sous Windows et Linux. Formats (clés en anglais) : docs/format-telemetrie.md,
lus et écrits par `iretro.formats` (TELEMETRY, DRIVING).

    from iretro import telemetrie
    doc = telemetrie.analyser_dossier("iRacingRetro/courses/<course>")
    cmp = telemetrie.comparer("iRacingRetro/courses/<course>", "V3-T4", "V3-T7")

En ligne de commande : python -m iretro.telemetrie --help
"""
from __future__ import annotations

import bisect
import statistics
import time
from collections.abc import Callable
from pathlib import Path

from .. import weather
from ..formats import ANALYSE, COURSE, DECOUPAGE, DRIVING, video_sources, videos_covering
from ..perf.analyse import se_compare
from ..values import rounded
from ..version import code_version
from . import extraction, grip, pilotage, references, techniques
from .comparaison import comparer as comparer_passages
from .signals import Signals
from .usual import usual

FORMAT, VERSION, FICHIER = DRIVING.name, DRIVING.version, DRIVING.filename

__all__ = ["FORMAT", "VERSION", "FICHIER", "AucuneTelemetrie", "analyser_dossier", "analyser_ibt", "charger",
           "a_jour", "comparer", "garder"]


class AucuneTelemetrie(FileNotFoundError):
    """Aucun .ibt ne correspond à la course (enregistrement désactivé, fichier effacé...)."""


def _racine_de(dossier: Path) -> Path:
    return Path(dossier).resolve().parent.parent


# ---------------------------------------------------------------- virages

def _profil(ch: dict, longueur: float, tours: list[dict]) -> list[float]:
    """Profil de vitesse (tours par seconde) de mes tours, pour découper sans référence."""
    from ..perf.decoupage import LISSAGE_M, nb_cases
    n = nb_cases(longueur)
    cases: list[list[float]] = [[] for _ in range(n)]
    t, p, vit = ch["t"], ch["lap_pct"], ch.get("speed_kmh")
    if not vit:
        raise ValueError("pas de vitesse dans la télémétrie")
    # tours lancés seulement ; s'il n'y en a pas (un .ibt court : départ et un tour), tous les tours
    lances = [tr for tr in tours if tr["n"] > 1] or tours
    for tr in lances:
        for i in range(len(t)):
            if tr["debut_s"] <= t[i] <= tr["fin_s"] and p[i] is not None and vit[i] is not None:
                cases[int(p[i] * n) % n].append(vit[i] / 3.6 / longueur)
    prof = [statistics.median(c) if c else None for c in cases]
    connus = [i for i, x in enumerate(prof) if x is not None]
    if len(connus) < n // 2:
        raise ValueError("pas assez de tours pour découper le circuit")
    for i in range(n):
        if prof[i] is None:
            g = max((k for k in connus if k < i), default=connus[-1] - n)
            d = min((k for k in connus if k > i), default=connus[0] + n)
            prof[i] = prof[g % n] + (prof[d % n] - prof[g % n]) * (i - g) / (d - g)
    demi = max(1, round(LISSAGE_M / (longueur / n)))
    for _ in range(2):
        prof = [sum(prof[(i + k) % n] for k in range(-demi, demi + 1)) / (2 * demi + 1) for i in range(n)]
    return prof


def virages_de(dossier: Path | None, racine: Path | None, circuit_id, ch: dict, longueur: float,
               tours: list[dict]) -> tuple[list[dict], dict]:
    """Les virages, par ordre de préférence : ceux de analyse.json (les mêmes que
    l'analyse de performance), la référence du circuit, sinon un découpage
    provisoire tiré de ma vitesse (non gardé comme référence)."""
    from ..perf import decoupage
    if dossier:
        a = ANALYSE.read(dossier)
        if a and (a.get("decoupage") or {}).get("virages"):
            return a["decoupage"]["virages"], {"source": "analyse.json", "reference": a["decoupage"].get("reference")}
    if racine is not None:
        chemin = decoupage.chemin_reference(racine, circuit_id)
        ref = DECOUPAGE.read(chemin) if chemin else None
        if ref and ref.get("virages"):
            return ref["virages"], {"source": "circuit reference", "reference": chemin.relative_to(racine).as_posix()}
    virages, _ = decoupage.first_split(_profil(ch, longueur, tours), longueur, circuit_id)
    return virages, {"source": "telemetry speed (provisional)", "reference": None}


# ---------------------------------------------------------------- calcul

def _videos(debut: float, fin: float, sources: list[dict]) -> list[dict]:
    return [{"source": v["source"], "id": v["id"], "file": v["fichier"], "video_start_s": v["debut_video_s"],
             "video_end_s": v["fin_video_s"]} for v in videos_covering(sources, debut, fin)]


def _mediane(passes: list[dict], f) -> float | None:
    xs = [x for x in map(f, passes) if x is not None]
    return rounded(statistics.median(xs), 1) if xs else None


def _etat_de_la_piste(s: Signals, periodes: list[dict] | None) -> Callable[[float], int]:
    """L'état de la piste à un instant : 0 dans les périodes comparées, et un numéro par tranche entre elles. Tant qu'elle ne
    change pas (None), 0 toute la course. Il change entre deux gestes, jamais au milieu d'un seul."""
    bords = [s.quiet_from(x) for p in periodes or [] for x in (p["debut_s"], p["fin_s"])]

    def etat(t: float) -> int:
        rang = bisect.bisect_right(bords, t)
        return 0 if periodes is None or rang % 2 else rang + 1

    return etat


def _voiture(s: Signals, telem: dict, racine: Path | None, seule: str | None) -> dict:
    """Les repères de la voiture, donnés aussi à `s` : ceux de la course, complétés par mes autres courses avec elle. `seule` :
    la piste a changé, ou elle était mouillée (references.ALONE) ; la course ne s'appuie alors que sur elle-même."""
    voiture = {"vehicle": telem.get("vehicle") or {}, "source": "race" if s.car else None, "races": [], "bent_deg": rounded(s.bent_deg, 2)}
    if seule:
        return {**voiture, "source": seule, "measured": s.car}
    # sans les voies de l'équilibre (bent_deg absent), des repères ne serviraient à rien
    if racine and s.bent_deg is not None:
        reperes, voiture["source"], voiture["races"] = references.complete(racine, voiture["vehicle"], telem.get("race"), s.car)
        if voiture["races"]:
            s.use_car(reperes)
    return {**voiture, "measured": s.car}


def calculer(telem: dict, tours: list[dict], virages: list[dict], info_virages: dict,
             manifeste: dict | None = None, racine: Path | None = None, periodes: list[dict] | None = None) -> dict:
    """Le document pilotage.json à partir de la télémétrie, des tours et des virages. `periodes` : quand la piste change en
    pleine course, celles que compare l'analyse de performance (`periodes_comparees`) ; mes habitudes et mon adhérence n'en sortent
    pas, et mes techniques s'y jugent à part du reste."""
    ch = telem["channels"]
    longueur = (telem.get("track") or {}).get("length_m") \
        or ((manifeste or {}).get("circuit") or {}).get("longueur_m")
    if not longueur:
        raise ValueError("longueur du circuit inconnue")
    ps = pilotage.passages(ch, longueur, tours, virages)
    if manifeste:
        sources = video_sources(manifeste)
        for p in ps:
            p["videos"] = _videos(p["start_s"], p["end_s"], sources) if p.get("time_s") else []
    compares = [p for p in ps if se_compare(periodes, p["start_s"], p["end_s"])]
    adherence = grip.budget(ch, longueur, [t for t in tours if t.get("debut_s") is not None and t.get("fin_s") is not None], compares)
    s = Signals(ch, (telem.get("vehicle") or {}).get("front_weight"))
    etat = _etat_de_la_piste(s, periodes)
    etats = [etat(t) for t in s.t]
    # mesurés sur le sec et le mouillé mêlés, les repères de la voiture ne vaudraient ni pour l'un, ni pour l'autre
    selon = {0: s} if periodes is None else {k: s.measured_during([e == k for e in etats]) for k in {0, *etats}}
    voiture = _voiture(selon[0], telem, racine, references.PART_OF_RACE if periodes is not None
                       else references.WET_RACE if weather.is_wet(manifeste or {}) else None)
    par_tour = {t["n"]: t for t in tours}
    resume = []
    for vir in virages:
        propres = [p for p in compares if p["corner"] == vir["id"] and p.get("clean") and p.get("time_s")]
        e = {"corner": vir["id"], "name": vir.get("nom") or vir["id"], "clean_passes": len(propres),
             "best": None, "worst": None, "median_brake_start_m": None, "median_min_speed_kmh": None,
             "median_full_throttle_m": None, "comparison": None}
        if propres:
            e.update(median_brake_start_m=_mediane(propres, lambda p: (p.get("braking") or {}).get("start_m")),
                     median_min_speed_kmh=_mediane(propres, lambda p: p.get("min_speed_kmh")),
                     median_full_throttle_m=_mediane(propres, lambda p: p.get("full_throttle_m")))
        if len(propres) >= 2:
            a = min(propres, key=lambda p: p["time_s"])
            b = max(propres, key=lambda p: p["time_s"])
            xa, xb = vir["debut_pct"] * longueur, vir["fin_pct"] * longueur
            ta = pilotage.trace(ch, longueur, par_tour[a["lap"]], xa, xb)
            tb = pilotage.trace(ch, longueur, par_tour[b["lap"]], xa, xb)
            apex = a.get("min_speed_m") or (vir.get("apex_pct") or 0) * longueur or None
            e.update(best=a["id"], worst=b["id"], comparison=comparer_passages(a, b, ta, tb, apex))
        resume.append(e)
    gestes = sorted((m for k, s in selon.items() for m in techniques.detect(s, longueur, tours, virages) if etat(m["start_s"]) == k),
                    key=techniques.IN_ORDER)
    habitudes = usual(gestes, compares, virages, ch, longueur)
    for e in resume:
        e["usual"] = habitudes[e["corner"]]
    return {
        "format": DRIVING.name, "version": DRIVING.version, "race": telem.get("race"),
        "computed": {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": code_version(),
                     "telemetry_version": telem.get("version")},
        "iracing": telem.get("iracing"),
        "telemetry": {"sources": [s["file"] for s in telem.get("sources", [])],
                      "rate_hz": telem.get("rate_hz"), "channels": sorted(ch)},
        "track_length_m": longueur,
        "segmentation": {**info_virages, "corners": [
            {"id": x["id"], "name": x.get("nom") or x["id"], "start_pct": x["debut_pct"], "end_pct": x["fin_pct"],
             "apex_pct": x.get("apex_pct")} for x in virages]},
        "corners": resume,
        "passes": ps,
        "grip": adherence,
        "car": voiture,
        "techniques": gestes,
    }


def _extraire(manifeste: dict, dossier: Path, dossier_ibt: Path | None, garde: dict | None, ecrire: bool) -> dict:
    """La télémétrie tirée des .ibt. `garde` : celle déjà extraite par une version plus ancienne, sans les
    voies ajoutées depuis. C'est une donnée durable : elle n'est remplacée que si tous les .ibt d'où elle
    vient sont encore là et lisibles, et rendue telle quelle sinon."""
    fichiers = extraction.trouver(manifeste, dossier_ibt)
    if garde and not {s["file"] for s in garde["sources"]} <= {f.name for f in fichiers}:
        return garde
    if not fichiers:
        raise AucuneTelemetrie(f"aucun .ibt pour {dossier.name} dans {dossier_ibt or extraction.dossier_ibt_defaut()}")
    try:
        telem = extraction.extraire(fichiers, (manifeste.get("session") or {}).get("num_session_course"),
                                    manifeste.get("id") or dossier.name)
    except (OSError, ValueError):
        if garde:
            return garde
        raise
    lus = len(telem["channels"].get("t") or [])
    if garde and lus < len(garde["channels"]["t"]):
        return garde
    if not lus:
        raise AucuneTelemetrie(f"les .ibt de {dossier.name} ne contiennent pas la session de course")
    if ecrire:
        extraction.ecrire(dossier, telem)
    return telem


def garder(dossier: Path, manifeste: dict | None = None, dossier_ibt: Path | None = None, reextraire: bool = False,
           ecrire: bool = True) -> dict:
    """telemetrie.json.gz de la course, tiré de ses .ibt s'il manque ou date d'une version plus ancienne. Demandé d'abord par
    l'extraction, dont il juge les tours. AucuneTelemetrie si aucun .ibt ne correspond. `manifeste` : course.json."""
    dossier = Path(dossier)
    telem = None if reextraire else extraction.charger(dossier)
    if telem is None or not extraction.complete(telem):
        telem = _extraire(manifeste or COURSE.load(dossier), dossier, dossier_ibt, garde=telem, ecrire=ecrire)
    return telem


def analyser_dossier(dossier: Path, dossier_ibt: Path | None = None, racine: Path | None = None,
                     reextraire: bool = False, ecrire: bool = True) -> dict:
    """Rattache la télémétrie à la course, la découpe par virage et écrit
    telemetrie.json.gz et pilotage.json. AucuneTelemetrie si aucun .ibt ne correspond."""
    dossier = Path(dossier)
    racine = Path(racine) if racine else _racine_de(dossier)
    manifeste = COURSE.load(dossier)
    telem = garder(dossier, manifeste, dossier_ibt, reextraire, ecrire)
    tours = extraction.mes_tours(manifeste) or pilotage.tours_depuis_telemetrie(telem["channels"])
    longueur = (telem.get("track") or {}).get("length_m") or (manifeste.get("circuit") or {}).get("longueur_m")
    virages, info = virages_de(dossier, racine, (manifeste.get("circuit") or {}).get("id"), telem["channels"],
                               longueur, tours)
    doc = calculer(telem, tours, virages, info, manifeste, racine, (ANALYSE.read(dossier) or {}).get("periodes_comparees"))
    if ecrire:
        DRIVING.write(dossier, doc)   # la télémétrie précise ma réaction aux incidents : étape des événements du lot
    return doc


def analyser_ibt(chemin: Path, session: int | None = None, racine: Path | None = None) -> dict:
    """Un .ibt seul (essais libres, sans course.json), sans rien écrire. session :
    numéro de session à garder (par défaut la dernière du fichier)."""
    from ..common import DATA_DIR
    chemin = Path(chemin)
    info = extraction.infos(chemin)
    if not info:
        raise ValueError(f"{chemin} n'est pas un .ibt lisible")
    if session is None and info["sessions"]:
        session = info["sessions"][-1]
    telem = extraction.extraire([chemin], session, chemin.stem)
    tours = pilotage.tours_depuis_telemetrie(telem["channels"])
    longueur = telem["track"]["length_m"]
    virages, inf = virages_de(None, Path(racine) if racine else Path(DATA_DIR), info["circuit_id"],
                              telem["channels"], longueur, tours)
    return calculer(telem, tours, virages, inf)


def charger(dossier: Path) -> dict | None:
    """pilotage.json relu ; None s'il est absent, abîmé ou d'une version incompatible."""
    return DRIVING.read(dossier)


def a_jour(dossier: Path, racine: Path | None = None) -> bool:
    """pilotage.json existe, à la version courante au moins, et est plus récent que tout ce dont il est tiré. Une course
    qui n'a pas pu mesurer toute la voiture est aussi à refaire quand mes autres courses ont de nouveaux repères à lui prêter."""
    if not DRIVING.up_to_date(dossier, [f.path(dossier) for f in (COURSE, extraction.TELEMETRY, ANALYSE)]):
        return False
    doc = DRIVING.read(dossier)
    voiture = doc.get("car") or {}
    if voiture.get("bent_deg") is None or voiture["source"] in references.ALONE:
        return True
    mesures = voiture["measured"] if voiture["source"] == "race" else None
    return references.settled(racine or _racine_de(dossier), voiture["vehicle"], doc.get("race"), mesures, voiture["races"])


def comparer(dossier: Path, a: str, b: str) -> dict:
    """Compare deux passages quelconques (ex. "V3-T4" et "V3-T7") d'une course déjà analysée."""
    doc = charger(dossier)
    telem = extraction.charger(dossier)
    if not doc or not telem:
        raise FileNotFoundError(f"pilotage.json ou telemetrie.json.gz absent dans {dossier}")
    par_id = {p["id"]: p for p in doc["passes"]}
    if a not in par_id or b not in par_id:
        raise KeyError(f"passage inconnu : {a if a not in par_id else b}")
    pa, pb = par_id[a], par_id[b]
    if pa["corner"] != pb["corner"]:
        raise ValueError("les deux passages doivent être dans le même virage")
    vir = next(x for x in doc["segmentation"]["corners"] if x["id"] == pa["corner"])
    L = doc["track_length_m"]
    manifeste = COURSE.read(dossier) or {}
    tours = {t["n"]: t for t in (extraction.mes_tours(manifeste) or pilotage.tours_depuis_telemetrie(telem["channels"]))}
    xa, xb = vir["start_pct"] * L, vir["end_pct"] * L
    ta = pilotage.trace(telem["channels"], L, tours[pa["lap"]], xa, xb)
    tb = pilotage.trace(telem["channels"], L, tours[pb["lap"]], xa, xb)
    return comparer_passages(pa, pb, ta, tb, pa.get("min_speed_m") or (vir.get("apex_pct") or 0) * L or None)
