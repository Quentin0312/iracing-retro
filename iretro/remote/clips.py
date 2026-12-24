"""Copie légère d'un moment : seulement son extrait, dans un format que tout navigateur lit.

L'original reste sur le PC. La copie est du H.264 en 1080p et 60 i/s, au plus 8 Mb/s : à l'œil, la même image
que l'original sur un écran de téléphone, et un moment d'une quinzaine de secondes pèse une quinzaine de Mo.
"""
from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

from ..ffmpeg import Outils

ENCODING = 1                # change quand les réglages ci-dessous changent : les copies sont alors refaites
MAX_VIDEO_KBPS, AUDIO_KBPS = 8000, 128
TAIL_S = 0.3                # au-delà de la fin : le lecteur boucle avant que la vidéo s'arrête


def clip_path(root: Path, moment: dict) -> str:
    """Le nom en ligne de la copie d'un moment. Il change avec ce qu'elle montre (extrait, vidéo d'origine) :
    une copie en ligne sous ce nom est donc toujours la bonne."""
    video = moment["video"]
    size = (Path(root) / video["path"]).stat().st_size
    shown = f"{ENCODING}|{video['path']}|{size}|{video['start_s']:.3f}|{video['end_s']:.3f}"
    return f"moments/{moment['race']}/{moment['event']}-{hashlib.sha256(shown.encode()).hexdigest()[:12]}.mp4"


def max_bytes(moment: dict) -> int:
    """Ce que sa copie peut peser au plus."""
    seconds = moment["video"]["end_s"] - moment["video"]["start_s"] + TAIL_S
    return int(seconds * (MAX_VIDEO_KBPS + AUDIO_KBPS) * 1000 / 8 * 1.02)      # 2 % : l'enveloppe mp4


def encode(tools: Outils, source: Path, start_s: float, end_s: float, target: Path, check: Callable[[], None] | None = None) -> None:
    """Écrit la copie de cet extrait. RuntimeError si ffmpeg échoue ; arrêté net si `check` lève une exception."""
    rate = ["-maxrate", f"{MAX_VIDEO_KBPS}k", "-bufsize", f"{2 * MAX_VIDEO_KBPS}k"]
    video = (["-c:v", "h264_nvenc", "-preset", "p6", "-tune", "hq", "-rc", "vbr", "-cq", "24", "-b:v", "0", *rate]
             if tools.encodeur == "nvenc" else ["-c:v", "libx264", "-preset", "medium", "-crf", "23", *rate])
    tools.lancer(["-ss", f"{max(0.0, start_s):.3f}", "-i", str(source), "-t", f"{end_s - start_s + TAIL_S:.3f}",
                  "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn", "-map_metadata", "-1",
                  "-vf", "scale=-2:'min(1080,ih)',format=yuv420p", *video, "-profile:v", "high", "-g", "60",
                  "-c:a", "aac", "-b:a", f"{AUDIO_KBPS}k", "-ac", "2", "-movflags", "+faststart", "-f", "mp4", str(target)], verifier=check)


def poster(tools: Outils, source: Path, at_s: float, target: Path) -> None:
    """L'image d'une course dans la liste : petite, pour s'afficher sans lire la vidéo du PC."""
    tools.lancer(["-ss", f"{max(0.0, at_s):.3f}", "-i", str(source), "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "4",
                  "-map_metadata", "-1", "-update", "1", "-f", "image2", str(target)])
