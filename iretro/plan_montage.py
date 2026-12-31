"""Construit le plan de montage à partir de la détection et des clips capturés.

Entrées :
- moments.json, écrit par la détection (iretro.highlights, voir docs/moments-forts.md) ;
- le dossier des clips capturés : un fichier par clip, nommé d'après son id
  (c01.mp4, c02.mp4...) ;
- facultatif : captures.json dans ce dossier, des courses filmées clip par clip avant le 20/12, qui
  donne pour chaque clip le fichier et le temps de session réel de sa première image
  (la capture peut démarrer un peu avant ou après le temps demandé) :
  {"c01": {"fichier": "c01.mp4", "debut_s": 93.85}, ...}
- facultatif : le manifeste de la course entière (course_entiere.json, format
  iretro.full-race). Prise unique (décision du 20/12) : un clip qui n'a pas été
  filmé à part est découpé dans la course entière, filmée avec le même plan de
  caméras. Un clip filmé à part (courses filmées avant) reste prioritaire.

Sortie : plan.json au format de docs/format-montage.md, une entrée par clip,
dans l'ordre de la course. Un clip absent est sauté avec un avertissement.

moments.json date de la capture : quand la trace de la course est à côté, les textes, les places et
les écarts affichés, ainsi que les ralentis, sont recalculés avec la détection actuelle (`actualiser`). Les
clips et leurs caméras restent ceux qui ont été filmés ; moments.json n'est pas modifié.

Usage : python -m iretro.plan_montage moments.json [CLIPS] [-o plan.json] [--monter]
(le manifeste de la course entière est cherché dans le dossier de moments.json).
--monter fait la vidéo des moments à la demande (décision de Quentin du 20/12 : plus
la nuit), dans iRacingRetro/videos/<course>.mp4 comme retro.
"""
from __future__ import annotations

import argparse
from collections.abc import Iterable
from pathlib import Path

from .formats import MONTAGE_PLAN, TRACE, clip_captures, tape_time

# Types de la détection vers types du montage (même vocabulaire, sauf ceux-ci).
TYPES = {"depassement_gagne": "depassement_fait", "depassement_perdu": "depassement_subi", "erreur": "sortie_piste"}
DUELS = ("bataille", "depassement_gagne", "depassement_perdu")   # leur bandeau dit l'approche de l'adversaire
FAULTS = ("incident", "sortie_piste", "erreur")   # un tour avec une faute à moi ne dit rien du rythme
FACTEUR_RALENTI = 0.5
RALENTI_MIN_S = 0.2
EXTENSIONS = (".mp4", ".mkv", ".mov", ".avi")


def _trouver_clip(dossier: Path, cid: str, captures: dict) -> tuple[Path | None, float | None]:
    c = captures.get(cid) or {}
    if c.get("fichier"):
        f = Path(c["fichier"])
        f = f if f.is_absolute() else dossier / f
        return (f if f.exists() else None), c.get("debut_s")
    for ext in EXTENSIONS:
        if (dossier / f"{cid}{ext}").exists():
            return dossier / f"{cid}{ext}", c.get("debut_s")
    return None, None


def overlay_data(samples: list[dict]) -> list[dict]:
    """Les échantillons de `highlights.overlay` avec les noms du plan de montage."""
    res = []
    for e in samples:
        d = {"t": e["t"], "position": e.get("position"), "tour": e.get("lap"),
             "ecart_devant_s": e.get("gap_ahead_s"), "devant": e.get("ahead"),
             "ecart_derriere_s": e.get("gap_behind_s"), "derriere": e.get("behind"),
             "place_devant": e.get("ahead_position"), "place_derriere": e.get("behind_position")}
        res.append({k: v for k, v in d.items() if v is not None})
    return res


def _donnees(clip: dict, moments: list[dict]) -> list[dict]:
    if clip.get("overlay"):
        return overlay_data(clip["overlay"])
    # Repli sans série d'overlay : position avant le moment, puis après son point fort.
    res = []
    for m in moments:
        if m.get("position_before") is not None:
            res.append({"t": m["start_s"], "position": m["position_before"], "tour": m.get("lap")})
        if m.get("position_after") is not None:
            res.append({"t": m.get("peak_s", m["end_s"]), "position": m["position_after"], "tour": m.get("lap")})
    res.sort(key=lambda d: d["t"])
    return [{k: v for k, v in d.items() if v is not None} for d in res]


def _note(m: dict) -> str:
    """Ce que le titre du bandeau et l'encadré (place, tour, écarts) ne disent pas déjà, en aussi peu
    de texte que possible (règle n° 1 de l'écran) ; rien si tout y est."""
    details = m.get("details") or {}
    opponent = (m.get("opponent") or {}).get("name") or ""
    kind = m.get("type")
    if kind == "depart":
        return ""
    if kind in ("incident", "sortie_piste", "erreur"):
        parts = []
        if details.get("temps_perdu_s", 0) >= 0.05:
            parts.append(f"+{details['temps_perdu_s']:.1f} s".replace(".", ","))
        if details.get("points"):
            parts.append(f"+{details['points']}x")
        tags = m.get("tags") or []
        if "choc_avec_degats" in tags:
            parts.append("Dégâts")
        if "contact_probable" in tags and opponent:
            parts.append(f"Contact {opponent}")
        return " · ".join(parts)
    if kind == "arrivee" and "ecart_s" in details and opponent:
        # comme l'encadré des écarts : « Derrière » = la voiture qui est derrière moi
        side = "Derrière" if details.get("devant") else "Devant"
        return f"{side} {opponent}  " + f"{details['ecart_s']:.3f} s".replace(".", ",")
    return opponent


def fault_windows(faults: Iterable[dict]) -> list[tuple[float, float]]:
    """Mes fautes, chacune de son instant à mon retour au rythme."""
    return [(f["peak_s"], max(f["peak_s"], f["end_s"])) for f in faults]


def pace_entry(pace: dict) -> dict:
    """Le résultat de `highlights.closing_pace` avec les noms du plan de montage."""
    return {"s_par_tour": pace["s_per_lap"], "tours": pace["laps"]}


def _bandeaux(moments: list[dict], debut: float) -> list[dict]:
    """Un titre par moment. L'approche d'un adversaire (`pace`) n'est dite qu'une fois par clip."""
    res, dits = [], set()
    for m in moments:
        b = {"t": max(m["start_s"], debut), "titre": m.get("label") or m.get("type", ""), "note": _note(m)}
        rival = (m.get("opponent") or {}).get("car_idx")
        if m.get("pace") and rival not in dits:
            dits.add(rival)
            b["rythme"] = pace_entry(m["pace"])
        res.append(b)
    # sans moment (plus détecté) : un bandeau vide, pour que « Passage » ne s'affiche pas
    return res or [{"t": debut, "titre": " "}]


def _ralentis(clip: dict, debut: float, fin: float) -> list[dict]:
    res = []
    for r in sorted(clip.get("slow_motion", []) or [], key=lambda r: r["from_s"]):
        a, b = max(r["from_s"], debut), min(r["to_s"], fin)
        if b - a < RALENTI_MIN_S:
            continue
        if res and a < res[-1]["fin_s"]:
            res[-1]["fin_s"] = max(res[-1]["fin_s"], b)
        else:
            res.append({"debut_s": a, "fin_s": b, "facteur": FACTEUR_RALENTI})
    return res


def on_tape(entry: dict, jumps: list[dict]) -> dict:
    """Un moment du plan, ses instants à l'horloge de la vidéo (`tape_time`) : le montage coupe et date sans rien savoir des
    trous du replay. Sans trou, rien ne change."""
    if not jumps:
        return entry

    def moved(d: dict, *keys: str) -> dict:
        return {**d, **{k: round(tape_time(d[k], jumps), 3) for k in keys if d.get(k) is not None}}

    out = moved(entry, "clip_debut_session_s", "debut_s", "fin_s")
    for name, keys in (("ralentis", ("debut_s", "fin_s")), ("bandeaux", ("t",)), ("donnees", ("t",))):
        if name in entry:
            out[name] = [moved(d, *keys) for d in entry[name]]
    if "ralentis" in out:
        out["ralentis"] = [r for r in out["ralentis"] if r["fin_s"] - r["debut_s"] >= RALENTI_MIN_S]
    return out


def _dans_la_course(course_entiere: dict | None, racine: Path | None, debut: float, fin: float,
                    ) -> tuple[Path | None, float | None, float, float]:
    """Le passage [debut, fin] dans la course entière (`iretro.formats.passage`) : fichier du morceau
    qui le contient, temps de session de sa première image, début et fin du passage (coupé si
    iRacing a coupé la capture pendant). (None, None, debut, fin) s'il n'y est pas."""
    from .formats import passage
    p = passage(course_entiere, debut, fin)
    if p is None:
        return None, None, debut, fin
    f = Path(p["fichier"])
    f = f if f.is_absolute() else (racine / f if racine is not None else f)
    if not f.exists():
        return None, None, debut, fin
    return f, p["debut_s"], p["start_s"], p["end_s"]


def actualiser(detection: dict, dossier_course: Path) -> tuple[dict, list[str]]:
    """moments.json avec les textes, les places, les écarts et les ralentis de la détection actuelle : mêmes
    clips, mêmes caméras, mêmes identifiants. Un moment que la détection ne trouve plus perd son bandeau, son
    clip reste. Sans la trace de la course, moments.json est repris tel quel, avec un avertissement.
    Rien n'est écrit."""
    from . import events
    from .course_data import merge_moments
    from .events import find_race
    from .highlights import closing_pace, detect, overlay
    from .trace import load

    trace_file = TRACE.path(dossier_course)
    if not trace_file.exists():
        return detection, [f"trace absente ({trace_file}) : textes et places repris de la capture"]
    trace = load(trace_file)
    full = detect(trace, events=events.for_moments(dossier_course, trace))
    moments, clips = merge_moments(detection, full)
    faults = fault_windows(m for m in moments if m["type"] in FAULTS)   # filmées ou non
    moments = [m for m in moments if m["retenu"]]
    for m in moments:
        if m["type"] in DUELS and m.get("opponent"):
            m["pace"] = closing_pace(trace, m["opponent"]["car_idx"], m["start_s"], faults)
    found = {m["id"]: m for m in moments}
    race = find_race(trace)
    clips = [{**c, "slow_motion": [r for i in c["moments"] for r in found[i].get("slow_motion") or []],
              "overlay": overlay(trace, race, c["start_s"], c["end_s"])} for c in clips]
    return {**detection, "race": full["race"], "moments": moments, "clips": clips}, []


def construire(detection: dict, dossier_clips: Path, course_entiere: dict | None = None,
               racine: Path | None = None) -> tuple[dict, list[str]]:
    """course_entiere : manifeste de la course entière (FULL_RACE), où sont découpés les clips non
    filmés à part (prise unique) ; racine : dossier iRacingRetro/, base de ses chemins."""
    dossier_clips = Path(dossier_clips)
    captures = clip_captures(dossier_clips)
    jumps = (course_entiere or {}).get("time_jumps") or []
    par_id = {m["id"]: m for m in detection.get("moments", [])}
    race = detection.get("race", {}) or {}
    avertissements, entrees = [], []

    for clip in sorted(detection.get("clips", []), key=lambda c: c["start_s"]):
        debut, fin = clip["start_s"], clip["end_s"]
        # La course entière d'abord : un clip filmé à part (avant la prise unique) peut dater d'un essai
        # en petite fenêtre. Il ne sert que si la course entière n'a pas tout le passage.
        fichier, debut_capture, debut, fin = _dans_la_course(course_entiere, racine, debut, fin)
        if fichier is None or (debut, fin) != (clip["start_s"], clip["end_s"]):
            a_part, debut_a_part = _trouver_clip(dossier_clips, clip["id"], captures)
            if a_part is not None:
                fichier, debut_capture, debut, fin = a_part, debut_a_part, clip["start_s"], clip["end_s"]
        if fichier is None:
            avertissements.append(f"clip {clip['id']} introuvable (ni filmé à part dans {dossier_clips}, "
                                  "ni dans la course entière), sauté")
            continue
        if fin < clip["end_s"] or debut > clip["start_s"]:
            avertissements.append(f"clip {clip['id']} réduit à {debut:.1f}-{fin:.1f} s : la capture de la "
                                  "course entière a été coupée pendant")
        moments = sorted((par_id[i] for i in clip.get("moments", []) if i in par_id), key=lambda m: m["start_s"])
        meilleur = max(moments, key=lambda m: m.get("score", 0)) if moments else {}
        clip_t0 = debut_capture if debut_capture is not None else debut
        labels = []
        for m in moments:
            if m.get("label") and m["label"] not in labels:
                labels.append(m["label"])
        entrees.append(on_tape({
            "type": TYPES.get(meilleur.get("type", ""), meilleur.get("type", "")),
            "titre": " · ".join(labels) or "Passage",
            "clip": str(fichier.resolve()),
            "clip_debut_session_s": clip_t0,
            "debut_s": max(debut, clip_t0),
            "fin_s": fin,
            "ralentis": _ralentis(clip, max(debut, clip_t0), fin),
            "bandeaux": _bandeaux(moments, debut),
            "donnees": _donnees(clip, moments),
            "source": {"clip": clip["id"], "moments": [m["id"] for m in moments]},
        }, jumps))

    player = detection.get("player", {}) or {}
    plan = {"course": {"tours_total": race.get("laps"), "pilote": player.get("name"),
                       "position_depart": race.get("grid_position"), "position_arrivee": race.get("finish_position")},
            "moments": entrees}
    return plan, avertissements


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("detection", type=Path, help="moments.json de la détection")
    p.add_argument("clips", type=Path, nargs="?",
                   help="dossier des clips filmés à part (défaut : clips/ à côté de moments.json ; "
                        "vide ou absent en prise unique)")
    p.add_argument("-o", "--sortie", type=Path, help="plan produit (défaut : plan.json dans le dossier des clips)")
    p.add_argument("--monter", action="store_true",
                   help="lancer le montage ensuite (iRacingRetro/videos/<course>.mp4, à la demande)")
    p.add_argument("--resolution", default="source")
    a = p.parse_args()
    a.clips = a.clips or a.detection.parent / "clips"
    from .common import DATA_DIR
    from .formats import FULL_RACE, MOMENTS
    detection, stale = actualiser(MOMENTS.load(a.detection), a.detection.parent)
    plan, avert = construire(detection, a.clips, FULL_RACE.read(a.detection.parent), DATA_DIR)
    for w in stale + avert:
        print(f"Attention : {w}")
    if not plan["moments"]:
        raise SystemExit("Aucun clip trouvé : rien à monter.")
    sortie = a.sortie or a.clips / "plan.json"
    sortie.parent.mkdir(parents=True, exist_ok=True)   # prise unique : pas de dossier de clips filmés
    MONTAGE_PLAN.write(sortie, plan)
    print(f"Plan de montage : {sortie} ({len(plan['moments'])} clips)")
    if a.monter:
        from .montage import monter
        from .common import videos_dir
        video = videos_dir() / f"{a.detection.resolve().parent.name}.mp4"   # comme retro, à côté des autres
        monter(sortie, video, resolution=a.resolution)
        print(f"Vidéo : {video}")


if __name__ == "__main__":
    main()
