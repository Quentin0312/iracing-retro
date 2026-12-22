"""Recompresse la vidéo de la course entière (HEVC, sur la carte graphique).

La capture native d'iRacing en 1080p60 pèse environ 75 Mbit/s, soit environ 7 Go
pour 13 minutes. Recompressée en HEVC avec NVENC (RTX), elle est environ 10 fois
plus légère avec une qualité quasi identique à l'œil (accord de Quentin le 19/12).

La version compressée est écrite à côté (course_entiere.mp4 -> course_entiere-hevc.mp4),
vérifiée (même durée, lisible), puis remplace l'originale, qui est supprimée : garder
les deux ne ferait qu'ajouter du stockage (décision de Quentin du 19/12). La suppression
vient après la mise à jour du manifeste, qui la note ("original_to_delete") : coupé entre
les deux, le passage suivant la termine.
--garder-original garde l'originale. course_entiere.json est mis à jour : chaque
segment pointe vers la version compressée (l'originale gardée est notée dans "original").

Usage : python -m iretro.compression DOSSIER_DE_LA_COURSE [--garder-original]
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from .formats import COMPRESSED_SUFFIX, segment_compressed

SUFFIXE = COMPRESSED_SUFFIX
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
    return segment_compressed(seg)


def duree_ok(a: float, b: float) -> bool:
    return abs(a - b) <= TOLERANCE_DUREE_S


def nom_libre(p: Path) -> Path:
    """p s'il est libre, sinon nom-2.mp4, nom-3.mp4… (jamais d'écrasement)."""
    candidat, n = p, 2
    while candidat.exists():
        candidat = p.with_name(f"{p.stem}-{n}{p.suffix}")
        n += 1
    return candidat


def plus_recente(a: Path, b: Path) -> bool:
    """a a été écrite après b : sous le même nom, c'est une autre capture (course refilmée)."""
    return a.stat().st_mtime > b.stat().st_mtime


def sur_le_disque(p: Path) -> None:
    """Force l'écriture du fichier sur le disque (Windows exige un accès en écriture)."""
    with open(p, "r+b") as f:
        os.fsync(f.fileno())


# ---------- ffmpeg ----------
def _nvenc_hevc(ffmpeg: str) -> bool:
    r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                        "color=black:s=256x256:d=0.2", "-c:v", "hevc_nvenc", "-f", "null", "-"],
                       capture_output=True, text=True)
    return r.returncode == 0


def compresser_fichier(src: Path, outils, nvenc: bool, say=print) -> Path:
    """Compresse src, vérifie, renvoie le chemin de la version compressée.
    Jamais d'écrasement d'une vidéo existante ; src reste en place (`finir_remplacement`)."""
    dest = nom_compresse(src)
    if dest.exists():
        duree_src = outils.sonder(src)["duree"]          # source illisible : erreur, à juste titre
        try:
            # Une course refilmée dure presque autant : la compressée d'avant n'est pas la sienne.
            meme = not plus_recente(src, dest) and duree_ok(duree_src, outils.sonder(dest)["duree"])
        except (RuntimeError, KeyError, ValueError, TypeError):
            meme = False                                 # compressée corrompue : on n'y touche pas
        if meme:
            say(f"  {dest.name} existe déjà.")
            sur_le_disque(dest)
            return dest
        # Autre vidéo sous ce nom (essai court de 2 min, ou capture d'avant une course refilmée,
        # puis la vraie course filmée) : ni la reprendre ni l'écraser, prendre le premier nom libre.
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
    sur_le_disque(tmp)          # avant que l'originale puisse être supprimée
    tmp.replace(dest)
    say(f"  {dest.name} : {dest.stat().st_size / 1e9:.2f} Go "
        f"({src.stat().st_size / max(dest.stat().st_size, 1):.0f} fois plus léger)")
    return dest


def finir_remplacement(dossier: Path, manifeste: dict, seg: dict, remplacer: bool, say=print) -> bool:
    """Supprime l'originale que le manifeste (déjà écrit) note à supprimer pour ce segment, puis
    retire la note ; avec remplacer=False, l'originale est gardée et notée dans "original".
    False si elle reste à supprimer."""
    from .formats import FULL_RACE
    nom = seg.get("original_to_delete")
    if nom is None:
        return True
    original = dossier / Path(nom).name
    compressee = dossier / Path(seg["fichier"]).name
    if not remplacer:
        seg["original"] = nom
    elif not compressee.exists():                            # seule copie restante : on la garde
        say(f"  version compressée introuvable, originale {original.name} gardée.")
        return False
    elif original.exists() and plus_recente(original, compressee):   # pas celle qui a été compressée
        say(f"  {original.name} est plus récente que sa version compressée : gardée.")
    else:
        try:
            original.unlink(missing_ok=True)
        except OSError as e:                                     # ouverte ailleurs : au prochain passage
            say(f"  originale {original.name} pas encore supprimée ({e}).")
            return False
        say(f"  originale {original.name} supprimée (copie vérifiée).")
    del seg["original_to_delete"]
    FULL_RACE.write(dossier, manifeste)
    return True


def compresser_course(dossier: Path, remplacer: bool = True, outils=None, say=print) -> bool:
    """Compresse les segments de la course entière d'un dossier de course. True si tout est fait."""
    from .formats import FULL_RACE
    m = FULL_RACE.read(dossier)
    if m is None:
        say("Pas de course entière dans ce dossier.")
        return False
    if outils is None:
        from .montage import trouver_outils
        outils = trouver_outils(None, "x264", False)
    nvenc = _nvenc_hevc(outils.ffmpeg)
    fini = True
    for seg in m.get("segments", []):
        if not deja_compresse(seg):
            src = dossier / Path(seg["fichier"]).name
            if not src.exists():
                say(f"  {src.name} introuvable.")
                return False
            dest = compresser_fichier(src, outils, nvenc, say)
            seg["original_to_delete" if remplacer else "original"] = seg["fichier"]
            seg["fichier"] = str(Path(seg["fichier"]).with_name(dest.name).as_posix())
            seg["compresse"] = True
            # Manifeste écrit après chaque segment et AVANT de supprimer l'originale : coupé à
            # n'importe quel moment, il pointe toujours vers une vidéo présente.
            m["fichier"] = m["segments"][0]["fichier"]
            FULL_RACE.write(dossier, m)
        fini = finir_remplacement(dossier, m, seg, remplacer, say) and fini
    m["fichier"] = m["segments"][0]["fichier"]
    FULL_RACE.write(dossier, m)
    return fini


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
