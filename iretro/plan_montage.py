"""Construit le plan de montage à partir de la détection et des clips capturés.

Entrées :
- moments.json, écrit par la détection (iretro.highlights, voir docs/moments-forts.md) ;
- le dossier des clips capturés : un fichier par clip, nommé d'après son id
  (c01.mp4, c02.mp4...) ;
- facultatif : captures.json dans ce dossier, écrit par la capture, qui donne
  pour chaque clip le fichier et le temps de session réel de sa première image
  (la capture peut démarrer un peu avant ou après le temps demandé) :
  {"c01": {"fichier": "c01.mp4", "debut_s": 93.85}, ...}

Sortie : plan.json au format de docs/format-montage.md, une entrée par clip,
dans l'ordre de la course. Un clip absent est sauté avec un avertissement.

Usage : python -m iretro.plan_montage moments.json CLIPS [-o plan.json] [--monter]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

# Types de la détection vers types du montage (même vocabulaire, sauf ceux-ci).
TYPES = {"depassement_gagne": "depassement_fait", "depassement_perdu": "depassement_subi", "erreur": "sortie_piste"}
FACTEUR_RALENTI = 0.5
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


def _donnees(clip: dict, moments: list[dict]) -> list[dict]:
    if clip.get("overlay"):
        res = []
        for e in clip["overlay"]:
            d = {"t": e["t"], "position": e.get("position"), "tour": e.get("lap"),
                 "ecart_devant_s": e.get("gap_ahead_s"), "devant": e.get("ahead"),
                 "ecart_derriere_s": e.get("gap_behind_s"), "derriere": e.get("behind")}
            res.append({k: v for k, v in d.items() if v is not None})
        return res
    # Repli sans série d'overlay : position avant le moment, puis après son point fort.
    res = []
    for m in moments:
        if m.get("position_before") is not None:
            res.append({"t": m["start_s"], "position": m["position_before"], "tour": m.get("lap")})
        if m.get("position_after") is not None:
            res.append({"t": m.get("peak_s", m["end_s"]), "position": m["position_after"], "tour": m.get("lap")})
    res.sort(key=lambda d: d["t"])
    return [{k: v for k, v in d.items() if v is not None} for d in res]


def _ralentis(clip: dict, debut: float, fin: float) -> list[dict]:
    res = []
    for r in sorted(clip.get("slow_motion", []) or [], key=lambda r: r["from_s"]):
        a, b = max(r["from_s"], debut), min(r["to_s"], fin)
        if b - a < 0.2:
            continue
        if res and a < res[-1]["fin_s"]:
            res[-1]["fin_s"] = max(res[-1]["fin_s"], b)
        else:
            res.append({"debut_s": a, "fin_s": b, "facteur": FACTEUR_RALENTI})
    return res


def construire(detection: dict, dossier_clips: Path) -> tuple[dict, list[str]]:
    dossier_clips = Path(dossier_clips)
    fichier_captures = dossier_clips / "captures.json"
    captures = json.loads(fichier_captures.read_text(encoding="utf-8")) if fichier_captures.exists() else {}
    par_id = {m["id"]: m for m in detection.get("moments", [])}
    race = detection.get("race", {}) or {}
    avertissements, entrees = [], []

    for clip in sorted(detection.get("clips", []), key=lambda c: c["start_s"]):
        fichier, debut_capture = _trouver_clip(dossier_clips, clip["id"], captures)
        if fichier is None:
            avertissements.append(f"clip {clip['id']} introuvable dans {dossier_clips}, sauté")
            continue
        moments = sorted((par_id[i] for i in clip.get("moments", []) if i in par_id), key=lambda m: m["start_s"])
        meilleur = max(moments, key=lambda m: m.get("score", 0)) if moments else {}
        debut, fin = clip["start_s"], clip["end_s"]
        clip_t0 = debut_capture if debut_capture is not None else debut
        labels = []
        for m in moments:
            if m.get("label") and m["label"] not in labels:
                labels.append(m["label"])
        entrees.append({
            "type": TYPES.get(meilleur.get("type", ""), meilleur.get("type", "")),
            "titre": " · ".join(labels) or clip["id"],
            "clip": str(fichier.resolve()),
            "clip_debut_session_s": clip_t0,
            "debut_s": max(debut, clip_t0),
            "fin_s": fin,
            "ralentis": _ralentis(clip, max(debut, clip_t0), fin),
            "bandeaux": [{"t": max(m["start_s"], debut), "titre": m.get("label") or m.get("type", ""),
                          "note": m.get("description", "")} for m in moments],
            "donnees": _donnees(clip, moments),
            "source": {"clip": clip["id"], "moments": [m["id"] for m in moments]},
        })

    player = detection.get("player", {}) or {}
    plan = {"version": 1,
            "course": {"tours_total": race.get("laps"), "pilote": player.get("name"),
                       "position_depart": race.get("grid_position"), "position_arrivee": race.get("finish_position")},
            "moments": entrees}
    return plan, avertissements


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("detection", type=Path, help="moments.json de la détection")
    p.add_argument("clips", type=Path, help="dossier des clips capturés")
    p.add_argument("-o", "--sortie", type=Path, help="plan produit (défaut : plan.json dans le dossier des clips)")
    p.add_argument("--monter", action="store_true", help="lancer le montage ensuite (retro.mp4)")
    p.add_argument("--resolution", default="source")
    a = p.parse_args()
    plan, avert = construire(json.loads(a.detection.read_text(encoding="utf-8")), a.clips)
    for w in avert:
        print(f"Attention : {w}")
    if not plan["moments"]:
        raise SystemExit("Aucun clip trouvé : rien à monter.")
    sortie = a.sortie or a.clips / "plan.json"
    sortie.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Plan de montage : {sortie} ({len(plan['moments'])} clips)")
    if a.monter:
        from .montage import monter
        monter(sortie, sortie.with_name("retro.mp4"), resolution=a.resolution)


if __name__ == "__main__":
    main()
