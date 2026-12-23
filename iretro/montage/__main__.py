"""Monte une vidéo de rétrospective à partir de son plan de montage, en ligne de commande.

  python -m iretro.montage plan.json [-o retro.mp4] [--resolution source|1080p|1440p]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .plan import ErreurPlan
from .rendu import RESOLUTIONS, monter


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("plan", type=Path, help="plan de montage JSON")
    p.add_argument("-o", "--sortie", type=Path, help="vidéo produite (défaut : retro.mp4 à côté du plan)")
    p.add_argument("--resolution", choices=list(RESOLUTIONS), default="source",
                   help="source (défaut) : taille native du premier clip ; sinon 16:9 avec bandes noires")
    p.add_argument("--fps", type=int, default=60)
    p.add_argument("--fondu", type=float, default=0.5, help="durée du fondu entre moments, en s (0 = coupe sèche)")
    p.add_argument("--encodeur", choices=["auto", "nvenc", "x264"], default="auto",
                   help="auto : NVENC si une carte NVIDIA répond, sinon x264")
    p.add_argument("--ffmpeg", help="chemin de ffmpeg (sinon [outils] ffmpeg de config.toml, IRETRO_FFMPEG ou PATH)")
    p.add_argument("--police", default="Arial")
    p.add_argument("--garder-travail", action="store_true", help="conserver les segments intermédiaires")
    p.add_argument("-v", "--verbeux", action="store_true")
    a = p.parse_args(argv)
    sortie = a.sortie or a.plan.with_name("retro.mp4")
    try:
        monter(a.plan, sortie, a.resolution, a.fps, a.fondu, a.encodeur, a.ffmpeg, a.police,
               a.garder_travail, a.verbeux)
    except ErreurPlan as e:
        sys.exit(f"Plan invalide : {e}")


if __name__ == "__main__":
    main()
