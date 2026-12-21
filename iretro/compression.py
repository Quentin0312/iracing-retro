"""Recompresse la vidéo de la course entière (HEVC, sur la carte graphique).

La capture native d'iRacing en 1080p60 pèse environ 75 Mbit/s, soit environ 7 Go
pour 13 minutes. Recompressée en HEVC avec NVENC (RTX), elle est environ 10 fois
plus légère avec une qualité quasi identique à l'œil (accord de Quentin le 19/12).

La version compressée est écrite à côté (course_entiere.mp4 -> course_entiere-hevc.mp4),
vérifiée (même durée, lisible), puis remplace l'originale, qui est supprimée : garder
les deux ne ferait qu'ajouter du stockage (décision de Quentin du 19/12).
--garder-original garde l'originale. course_entiere.json est mis à jour : chaque
segment pointe vers la version compressée (l'originale gardée est notée dans "original").

Usage : python -m iretro.compression DOSSIER_DE_LA_COURSE [--garder-original]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


SUFFIXE = "-hevc"
TOLERANCE_DUREE_S = 1.0
CQ_NVENC = "24"          # qualité constante : plus petit = meilleur et plus lourd
CRF_X265 = "23"


# ---------- fonctions pures ----------
def options_video(nvenc: bool) -> list[str]:
    if nvenc:
        return ["-c:v", "hevc_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", CQ_NVENC,
                "-b:v", "0", "-pix_fmt", "yuv420p", "-tag:v", "hvc1"]
    return ["-c:v", "libx265", "-preset", "fast", "-crf", CRF_X265, "-pix_fmt", "yuv420p", "-tag:v", "hvc1"]


def nom_compresse(p: Path) -> Path:
    return p.with_name(f"{p.stem}{SUFFIXE}.mp4")


def deja_compresse(seg: dict) -> bool:
    return Path(seg["fichier"]).stem.endswith(SUFFIXE) or seg.get("compresse") is True


def duree_ok(a: float, b: float) -> bool:
    return abs(a - b) <= TOLERANCE_DUREE_S


def nom_libre(p: Path) -> Path:
    """p s'il est libre, sinon nom-2.mp4, nom-3.mp4… (jamais d'écrasement)."""
    candidat, n = p, 2
    while candidat.exists():
        candidat = p.with_name(f"{p.stem}-{n}{p.suffix}")
        n += 1
    return candidat


# ---------- ffmpeg ----------
def _nvenc_hevc(ffmpeg: str) -> bool:
    r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                        "color=black:s=256x256:d=0.2", "-c:v", "hevc_nvenc", "-f", "null", "-"],
                       capture_output=True, text=True)
    return r.returncode == 0


def compresser_fichier(src: Path, outils, nvenc: bool, remplacer: bool, say=print) -> Path:
    """Compresse src, vérifie, renvoie le chemin de la version compressée.
    Jamais d'écrasement d'une vidéo existante ; l'originale n'est supprimée qu'avec remplacer."""
    dest = nom_compresse(src)
    if dest.exists():
        duree_src = outils.sonder(src)["duree"]          # source illisible : erreur, à juste titre
        try:
            meme = duree_ok(duree_src, outils.sonder(dest)["duree"])
        except (RuntimeError, KeyError, ValueError, TypeError):
            meme = False                                 # compressée corrompue : on n'y touche pas
        if meme:
            say(f"  {dest.name} existe déjà.")
            return dest
        # Autre vidéo sous ce nom (ex. : celle d'un essai court de 2 min, puis la vraie course
        # filmée) : ni la reprendre ni l'écraser, prendre le premier nom libre.
        dest = nom_libre(dest)
    tmp = dest.with_name(dest.stem + ".part.mp4")
    say(f"  compression de {src.name} ({src.stat().st_size / 1e9:.1f} Go, {'NVENC' if nvenc else 'CPU'})…")
    try:
        outils.lancer(["-i", str(src), "-map", "0", *options_video(nvenc), "-c:a", "copy",
                       "-movflags", "+faststart", str(tmp)])
    except BaseException:
        tmp.unlink(missing_ok=True)      # arrêtée (bouton Arrêter) ou ratée : pas de morceau qui traîne
        raise
    d_src, d_tmp = outils.sonder(src)["duree"], outils.sonder(tmp)["duree"]
    if not duree_ok(d_src, d_tmp):
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"durée différente après compression ({d_src:.1f} s -> {d_tmp:.1f} s)")
    tmp.replace(dest)
    say(f"  {dest.name} : {dest.stat().st_size / 1e9:.2f} Go "
        f"({src.stat().st_size / max(dest.stat().st_size, 1):.0f} fois plus léger)")
    if remplacer:
        src.unlink()
        say(f"  originale {src.name} supprimée (copie vérifiée).")
    return dest


def compresser_course(dossier: Path, remplacer: bool = True, outils=None, say=print) -> bool:
    """Compresse les segments de la course entière d'un dossier de course. True si tout est fait."""
    mf = dossier / "course_entiere.json"
    if not mf.exists():
        say("Pas de course entière dans ce dossier.")
        return False
    m = json.loads(mf.read_text(encoding="utf-8"))
    if outils is None:
        from .montage import trouver_outils
        outils = trouver_outils(None, "x264", False)
    nvenc = _nvenc_hevc(outils.ffmpeg)
    for seg in m.get("segments", []):
        if deja_compresse(seg):
            continue
        src = dossier / Path(seg["fichier"]).name
        if not src.exists():
            say(f"  {src.name} introuvable.")
            return False
        dest = compresser_fichier(src, outils, nvenc, remplacer, say)
        if not remplacer:
            seg["original"] = seg["fichier"]
        seg["fichier"] = str(Path(seg["fichier"]).with_name(dest.name).as_posix())
        seg["compresse"] = True
        # Manifeste réécrit après chaque segment : si le suivant échoue, il ne pointe pas
        # vers une originale déjà supprimée (la course serait refilmée pour rien).
        m["fichier"] = m["segments"][0]["fichier"]
        mf.write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    m["fichier"] = m["segments"][0]["fichier"]
    mf.write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    return True


def main(argv=None):
    from .common import arret_propre
    arret_propre()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier", type=Path)
    p.add_argument("--garder-original", action="store_true", help="garder aussi la vidéo originale")
    a = p.parse_args(argv)
    return 0 if compresser_course(a.dossier, not a.garder_original) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:      # bouton Arrêter : la vidéo partielle est déjà effacée
        print("Compression interrompue à la demande.")
        sys.exit(130)
