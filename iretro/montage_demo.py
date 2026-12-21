"""Génère des clips factices et un plan de montage, pour tester le montage
sans iRacing.

Chaque clip est une mire animée avec son numéro et un son de « moteur »
(onde dont la fréquence varie). Le plan couvre les cas utiles : départ,
dépassement avec changement de position, incident avec ralenti, clip sans son,
clip dans une autre résolution, arrivée. Les clips sont en 1280x1024 comme
les captures actuelles (écran 5:4).

Usage : python -m iretro.montage_demo [DOSSIER] [--monter] [--resolution 720p]
(défaut : iRacingRetro/demo)
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from .config import config

# (nom, durée du clip, début du clip en temps de session, taille, avec son)
CLIPS = [
    ("depart", 14.0, 0.0, "1280x1024", True),
    ("depassement", 16.0, 412.0, "1280x1024", True),
    ("incident", 14.0, 845.0, "2560x1440", True),
    ("bataille", 12.0, 1203.0, "1280x720", False),
    ("arrivee", 10.0, 1490.0, "1280x1024", True),
]


# Polices essayées pour drawtext hors Windows, dans l'ordre. On donne toujours un fichier
# explicite : sans lui, drawtext passe par Fontconfig, qui n'est pas configuré
# dans les ffmpeg Windows (Gyan) et fait planter ffmpeg (0xC0000005).
POLICES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
]


def police_systeme() -> Path | None:
    """Premier fichier de police trouvé ([outils] police de config.toml ou IRETRO_POLICE en priorité)."""
    candidats = [str(config().outils.police or "")]
    if sys.platform == "win32":
        racine = os.environ.get("WINDIR", "C:/Windows")
        candidats += [f"{racine}/Fonts/arial.ttf", f"{racine}/Fonts/segoeui.ttf"]
    candidats += POLICES
    for c in candidats:
        if c and Path(c).is_file():
            return Path(c)
    return None


def _option_police(police: Path | None) -> str:
    """Option fontfile pour drawtext, échappée pour un graphe de filtres
    (« C:/... » : le « : » sépare les options, il faut l'échapper)."""
    if police is None:
        return ""
    chemin = police.as_posix().replace("\\", "/").replace(":", "\\:").replace("'", "")
    return f"fontfile='{chemin}':"


def _clip(ffmpeg: str, chemin: Path, duree: float, taille: str, son: bool, etiquette: str) -> None:
    w, h = (int(x) for x in taille.split("x"))
    video = (f"testsrc2=size={taille}:rate=60:duration={duree},"
             f"drawbox=x=0:y={h // 2 - h // 12}:w={w}:h={h // 6}:color=black@0.6:t=fill,"
             f"drawtext={_option_police(police_systeme())}"
             f"text='{etiquette}  %{{pts\\:hms}}':fontcolor=white:fontsize={h // 12}:"
             f"x=(w-tw)/2:y=(h-th)/2")
    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", video]
    if son:
        # « Moteur » : fréquence qui monte et descend comme des rapports de boîte.
        args += ["-f", "lavfi", "-i",
                 f"aevalsrc='0.3*sin(2*PI*(120*t+40*sin(2*PI*0.25*t)/(2*PI*0.25))*1)':s=48000:d={duree}"]
    args += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    if son:
        args += ["-c:a", "aac", "-shortest"]
    args.append(str(chemin))
    subprocess.run(args, check=True)


def plan_demo() -> dict:
    return {
        "version": 1,
        "course": {"serie": "Démo GT3", "circuit": "Circuit factice", "date": "2026-12-19", "tours_total": 12},
        "moments": [
            {
                "type": "depart", "clip": "clips/depart.mp4", "clip_debut_session_s": 0.0,
                "debut_s": 1.0, "fin_s": 13.0,
                "donnees": [
                    {"t": 0.0, "position": 8, "tour": 1},
                    {"t": 6.0, "position": 7, "tour": 1, "ecart_devant_s": 0.3, "devant": "J. Dupont"},
                    {"t": 10.0, "position": 6, "tour": 1, "ecart_devant_s": 0.8, "devant": "M. Leroy",
                     "ecart_derriere_s": 0.2, "derriere": "J. Dupont"},
                ],
            },
            {
                "type": "depassement_fait", "titre": "Dépassement sur M. Leroy",
                "clip": "clips/depassement.mp4", "clip_debut_session_s": 412.0,
                "debut_s": 414.0, "fin_s": 427.0,
                "note": "Il perdait 0,4 s par tour depuis 3 tours",
                "donnees": [
                    {"t": 414.0, "position": 6, "tour": 4, "ecart_devant_s": 0.4, "devant": "M. Leroy",
                     "ecart_derriere_s": 1.6, "derriere": "J. Dupont"},
                    {"t": 418.0, "position": 6, "tour": 4, "ecart_devant_s": 0.2, "devant": "M. Leroy",
                     "ecart_derriere_s": 1.5, "derriere": "J. Dupont"},
                    {"t": 421.5, "position": 5, "tour": 4, "ecart_devant_s": 2.1, "devant": "A. Martin",
                     "ecart_derriere_s": 0.1, "derriere": "M. Leroy"},
                    {"t": 425.0, "position": 5, "tour": 4, "ecart_devant_s": 2.0, "devant": "A. Martin",
                     "ecart_derriere_s": 0.5, "derriere": "M. Leroy"},
                ],
            },
            {
                "type": "incident", "titre": "Contact au virage 1",
                "clip": "clips/incident.mp4", "clip_debut_session_s": 845.0,
                "debut_s": 846.0, "fin_s": 856.0,
                "ralentis": [{"debut_s": 849.0, "fin_s": 852.0, "facteur": 0.5}],
                "donnees": [
                    {"t": 846.0, "position": 5, "tour": 7, "ecart_derriere_s": 0.3, "derriere": "M. Leroy"},
                    {"t": 851.0, "position": 6, "tour": 7, "ecart_devant_s": 0.4, "devant": "M. Leroy"},
                ],
            },
            {
                "type": "bataille", "clip": "clips/bataille.mp4", "clip_debut_session_s": 1203.0,
                "donnees": [{"t": 1203.0, "position": 6, "tour": 10, "ecart_devant_s": 0.3, "devant": "M. Leroy"}],
            },
            {
                "type": "arrivee", "titre": "Arrivée : 6e à 0,1 s", "clip": "clips/arrivee.mp4",
                "clip_debut_session_s": 1490.0, "debut_s": 1492.0, "fin_s": 1500.0,
                "ralentis": [{"debut_s": 1497.0, "fin_s": 1499.0, "facteur": 0.25}],
                "donnees": [{"t": 1492.0, "position": 6, "tour": 12, "ecart_devant_s": 0.1, "devant": "M. Leroy"}],
            },
        ],
    }


def generer(dossier: Path, ffmpeg: str | None = None) -> Path:
    ffmpeg = ffmpeg or config().outils.ffmpeg
    if not ffmpeg:
        raise SystemExit("ffmpeg introuvable")
    clips = dossier / "clips"
    clips.mkdir(parents=True, exist_ok=True)
    for nom, duree, _, taille, son in CLIPS:
        _clip(ffmpeg, clips / f"{nom}.mp4", duree, taille, son, nom.upper())
    plan = dossier / "plan.json"
    plan.write_text(json.dumps(plan_demo(), indent=2, ensure_ascii=False), encoding="utf-8")
    return plan


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier", type=Path, nargs="?", help="défaut : iRacingRetro/demo")
    p.add_argument("--monter", action="store_true", help="lancer le montage ensuite")
    p.add_argument("--resolution", default="source")
    a = p.parse_args()
    if a.dossier is None:
        from .common import data_dir
        a.dossier = data_dir("demo")
    plan = generer(a.dossier)
    print(f"Plan de démo : {plan}")
    if a.monter:
        from .montage import monter
        monter(plan, a.dossier / "retro.mp4", resolution=a.resolution)


if __name__ == "__main__":
    main()
