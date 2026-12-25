"""Envoyer une belle action : son extrait dans un petit fichier, posé dans le presse-papiers de Windows.

« Mes moments » le demande d'un clic ; il ne reste qu'à coller (Ctrl+V) dans Discord, un mail ou un dossier.
L'extrait est exactement celui de la page (`moments_view`). La vidéo de la course, en HEVC, ne se lit pas partout :
la copie est en H.264, assez petite pour un compte Discord gratuit (20 Mo depuis le 13/08/2026,
https://www.dexerto.com/entertainment/discord-raises-free-upload-limit-to-20mb-after-lowering-it-two-years-ago-3398251/).

`partage/` ne garde que la dernière copie : la vidéo de la course reste l'originale, et rien ne s'entasse.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

from . import moments_view
from .ffmpeg import Outils, trouver_outils

FOLDER = "partage"
MAX_BYTES = 20_000_000
TARGET_BYTES = 0.9 * MAX_BYTES   # un encodeur dépasse un peu le débit demandé
AUDIO_BPS = 160_000
MAX_VIDEO_BPS = 14_000_000       # au-delà, un extrait court pèse plus sans se voir mieux
FULL_HD_BPS = 7_000_000          # en dessous, 60 images par seconde en 1080p se brouillent : 720p est plus net
RETRIES = 5
CLIPBOARD_TIMEOUT_S = 20

_lock = threading.Lock()


class ShareError(Exception):
    """L'extrait n'a pas pu être préparé ou copié ; le message est montré tel quel."""


def video_bps(duration_s: float) -> int:
    """Le débit de l'image qui fait tenir l'extrait dans la taille permise."""
    return int(min(MAX_VIDEO_BPS, TARGET_BYTES * 8 / duration_s - AUDIO_BPS))


def encode_args(source: Path, start_s: float, duration_s: float, bps: int, encoder: str, out: Path) -> list[str]:
    codec = (["-c:v", "h264_nvenc", "-preset", "p6", "-rc", "vbr", "-multipass", "fullres"] if encoder == "nvenc"
             else ["-c:v", "libx264", "-preset", "fast"])
    height = 1080 if bps >= FULL_HD_BPS else 720
    return ["-ss", f"{start_s:.3f}", "-t", f"{duration_s:.3f}", "-i", str(source), "-map", "0:v:0", "-map", "0:a:0?",
            "-vf", f"scale=-2:'min({height},ih)'", *codec, "-b:v", str(bps), "-maxrate", str(int(bps * 1.3)),
            "-bufsize", str(bps * 2), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", str(AUDIO_BPS),
            "-movflags", "+faststart", str(out)]


def file_name(moment: dict) -> str:
    """« Red Bull Ring 2026-12-22 20h51.mp4 » : le nom que verront ceux qui reçoivent la vidéo."""
    date, _, time = (moment.get("date") or "").partition("T")
    name = " ".join(filter(None, [moment.get("track") or "iRacing", date, time[:5].replace(":", "h")]))
    return "".join(c for c in name if c.isalnum() or c in " -_().'").strip() + ".mp4"


def _empty(folder: Path) -> None:
    """Enlève la copie d'avant ; celle qu'un autre programme lit encore partira la fois suivante."""
    for old in folder.glob("*.mp4"):
        try:
            old.unlink()
        except OSError:
            pass


def _free(path: Path) -> Path:
    n, candidate = 2, path
    while candidate.exists():
        candidate, n = path.with_name(f"{path.stem} ({n}){path.suffix}"), n + 1
    return candidate


def make_clip(root: Path, moment: dict, tools: Outils) -> Path:
    video = moment["video"]
    duration = video["end_s"] - video["start_s"]
    folder = Path(root) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    _empty(folder)
    out = _free(folder / file_name(moment))
    bps = video_bps(duration)
    try:
        for _ in range(RETRIES):
            tools.lancer(encode_args(Path(root) / video["path"], video["start_s"], duration, bps, tools.encodeur, out))
            size = out.stat().st_size
            if size <= MAX_BYTES:
                return out
            bps = int(bps * 0.9 * MAX_BYTES / size)
    except (RuntimeError, OSError) as e:
        out.unlink(missing_ok=True)
        raise ShareError("cette vidéo ne se lit pas") from e
    out.unlink(missing_ok=True)
    raise ShareError("la vidéo est trop longue")


def copy_file(path: Path) -> None:
    """Met le fichier lui-même dans le presse-papiers, comme Copier dans l'Explorateur."""
    if sys.platform != "win32":
        raise ShareError("la copie ne marche que sous Windows")
    try:
        # Le chemin passe par l'environnement : aucun guillemet ni accent à protéger dans la commande.
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-STA", "-Command",
                        "$ErrorActionPreference = 'Stop'; Set-Clipboard -LiteralPath $env:IRETRO_CLIP"],
                       env={**os.environ, "IRETRO_CLIP": str(path)}, check=True, capture_output=True,
                       timeout=CLIPBOARD_TIMEOUT_S, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        raise ShareError("le presse-papiers est occupé, réessaie") from e


def share(root: Path, body: dict, copy=copy_file) -> dict:
    """Prépare l'extrait du moment `id` et le copie. LookupError s'il n'existe pas (ou plus)."""
    moment = moments_view.find(Path(root), body.get("id"))
    with _lock:
        try:
            tools = trouver_outils(None, "auto", False)
        except SystemExit as e:
            raise ShareError("ffmpeg est introuvable") from e
        clip = make_clip(root, moment, tools)
        copy(clip)
        return {"id": moment["id"], "file": clip.name, "size_bytes": clip.stat().st_size}
