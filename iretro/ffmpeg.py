"""ffmpeg et ffprobe : les trouver, les lancer, sonder une vidéo, choisir l'encodeur."""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import config


@dataclass
class Outils:
    ffmpeg: str
    ffprobe: str
    encodeur: str  # "x264" ou "nvenc"
    verbeux: bool = False

    def lancer(self, args: list[str], cwd: Path | None = None) -> None:
        cmd = [self.ffmpeg, "-hide_banner", "-y", "-loglevel", "info" if self.verbeux else "error", *args]
        if self.verbeux:
            print(" ".join(cmd))
        r = subprocess.run(cmd, cwd=cwd, capture_output=not self.verbeux, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError(f"ffmpeg a échoué ({r.returncode}) :\n{(r.stderr or '')[-3000:]}")

    def sonder(self, fichier: Path) -> dict:
        r = subprocess.run([self.ffprobe, "-v", "error", "-show_entries",
                            "format=duration:stream=codec_type,width,height,avg_frame_rate,duration",
                            "-of", "json", str(fichier)], capture_output=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError(f"ffprobe ne peut pas lire {fichier} : {r.stderr.strip()}")
        info = json.loads(r.stdout)
        streams = info.get("streams", [])
        v = next((s for s in streams if s.get("codec_type") == "video"), {})
        duree = float(info["format"]["duration"])
        # durée de l'image seule : en mkv, ffprobe ne la donne pas par piste
        duree_image = v.get("duration")
        return {"duree": duree, "duree_image": float(duree_image) if duree_image not in (None, "N/A") else duree,
                "taille": (v.get("width"), v.get("height")),
                "images_par_s": images_par_s(v.get("avg_frame_rate")),
                "audio": any(s.get("codec_type") == "audio" for s in streams),
                "video": any(s.get("codec_type") == "video" for s in streams)}

    def options_video(self, qualite: str) -> list[str]:
        """qualite : 'intermediaire' (quasi sans perte), 'final', ou 'partage' (fichier à envoyer : au plus
        16 Mbit/s, au-dessus de ce que YouTube conseille en 1080p à 60 i/s)."""
        if qualite == "partage":
            plafond = ["-maxrate", "16M", "-bufsize", "32M", "-pix_fmt", "yuv420p"]
            if self.encodeur == "nvenc":
                return ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "23", "-b:v", "0", *plafond]
            return ["-c:v", "libx264", "-preset", "medium", "-crf", "20", *plafond]
        if self.encodeur == "nvenc":
            cq = "16" if qualite == "intermediaire" else "20"
            return ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", cq, "-b:v", "0", "-pix_fmt", "yuv420p"]
        if qualite == "intermediaire":
            return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p"]
        return ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"]


def images_par_s(fraction: str | None) -> float | None:
    """« 60000/1001 » (forme de ffprobe) -> 59.94 ; None si illisible."""
    try:
        n, _, d = (fraction or "").partition("/")
        return float(n) / float(d or 1)
    except (ValueError, ZeroDivisionError):
        return None


def chemin_ffmpeg() -> str:
    """Le ffmpeg de la configuration (le réglage, celui livré avec l'appli, celui du PATH), sinon son nom seul."""
    return config().outils.ffmpeg or "ffmpeg"


def ffprobe_voisin(ffmpeg: str | Path) -> Path:
    """Le ffprobe livré dans le même dossier que ce ffmpeg (il peut ne pas exister)."""
    path = Path(ffmpeg)
    return path.with_name(path.name.replace("ffmpeg", "ffprobe"))


def trouver_outils(ffmpeg: str | None, encodeur: str, verbeux: bool) -> Outils:
    ff = ffmpeg or config().outils.ffmpeg
    if not ff or not Path(ff).exists() and not shutil.which(ff):
        raise SystemExit("ffmpeg introuvable. Sous Windows : winget install Gyan.FFmpeg, puis rouvrir le terminal.")
    ff_path = Path(shutil.which(ff) or ff)
    probe = ffprobe_voisin(ff_path)
    fp = str(probe) if probe.exists() else shutil.which("ffprobe")
    if not fp:
        raise SystemExit("ffprobe introuvable (il est livré avec ffmpeg).")
    if encodeur == "auto":
        encodeur = "nvenc" if nvenc_available(str(ff_path), "h264_nvenc") else "x264"
    return Outils(str(ff_path), fp, encodeur, verbeux)


def nvenc_available(ffmpeg: str, codec: str) -> bool:
    """Vrai si un encodage NVENC (« h264_nvenc », « hevc_nvenc ») fonctionne réellement (carte NVIDIA présente)."""
    r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                        "color=black:s=256x256:d=0.2", "-c:v", codec, "-f", "null", "-"],
                       capture_output=True)
    return r.returncode == 0
