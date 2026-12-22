"""Recompresse la vidéo de la course entière (HEVC, sur la carte graphique).

La capture native d'iRacing en 1080p60 pèse environ 75 Mbit/s, soit environ 7 Go
pour 13 minutes. Recompressée en HEVC avec NVENC (RTX), elle est environ 10 fois
plus légère avec une qualité quasi identique à l'œil (accord de Quentin le 19/12).

La version compressée est écrite à côté (course_entiere.mp4 -> course_entiere-hevc.mp4),
relue en entier (`defaut_copie`), puis remplace l'originale, qui est supprimée : garder
les deux ne ferait qu'ajouter du stockage (décision de Quentin du 19/12). La suppression
vient après la mise à jour du manifeste, qui la note ("original_to_delete") : coupé entre
les deux, le passage suivant relit la copie et termine. Une copie incomplète ne fait jamais
supprimer l'originale.
--garder-original garde l'originale. course_entiere.json est mis à jour : chaque
segment pointe vers la version compressée (l'originale gardée est notée dans "original").

Usage : python -m iretro.compression DOSSIER_DE_LA_COURSE [--garder-original]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

from .formats import COMPRESSED_SUFFIX, replace_file, segment_compressed

SUFFIXE = COMPRESSED_SUFFIX
TOLERANCE_DUREE_S = 1.0
CQ_NVENC = "24"          # qualité constante : plus petit = meilleur et plus lourd
CRF_X265 = "23"
RELECTURE_SIGNE_S = 300  # une ligne au journal toutes les 5 min : le chien de garde du lot voit que ça avance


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


def pistes(outils, p: Path) -> dict[str, float]:
    """Durée de chaque piste image et son, dans l'ordre : {"video0": 806.4, "audio0": 806.4}."""
    r = subprocess.run([outils.ffprobe, "-v", "error", "-show_entries", "stream=codec_type,duration",
                        "-of", "json", str(p)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"{p.name} illisible : {r.stderr.strip()[-300:]}")
    out: dict[str, float] = {}
    for s in json.loads(r.stdout).get("streams", []):
        genre = s.get("codec_type")
        if genre in ("video", "audio"):
            out[f"{genre}{sum(k.startswith(genre) for k in out)}"] = float(s.get("duration") or 0)
    return out


def erreurs_de_lecture(outils, p: Path, say=print) -> list[str]:
    """Relit toute la vidéo, image et son, et renvoie les erreurs. L'index d'un mp4 est en tête : la
    durée annoncée reste bonne quand la suite du fichier manque ou est vide, et ffmpeg finit quand
    même par un code 0 ; seules ses lignes d'erreur le disent."""
    cmd = [outils.ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "repeat+error", "-nostats", "-progress", "pipe:1",
           "-stats_period", str(RELECTURE_SIGNE_S), "-i", str(p), "-map", "0:v", "-map", "0:a?", "-f", "null", "-"]
    erreurs = []
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                          errors="replace") as proc:
        try:
            for ligne in proc.stdout:
                ligne = ligne.strip()
                if ligne.startswith("out_time="):
                    say(f"  {p.name} relue jusqu'à {ligne[9:17]}")
                # "[null @" : remarque de la sortie factice sur les horodatages, pas sur la vidéo
                elif ligne and not re.match(r"\w+=", ligne) and "[null @" not in ligne:
                    erreurs.append(ligne)
        except BaseException:
            proc.kill()
            raise
    if proc.returncode != 0 and not erreurs:
        erreurs.append(f"ffmpeg : code {proc.returncode}")
    return erreurs


def defaut_copie(outils, src: Path, copie: Path, say=print) -> str | None:
    """Pourquoi `copie` n'est pas une copie complète de `src` ; None si elle l'est. Seul contrôle qui
    autorise à supprimer une originale."""
    attendues = pistes(outils, src)
    if not any(k.startswith("video") for k in attendues):
        return f"pas d'image dans {src.name}"
    try:
        obtenues = pistes(outils, copie)
    except (RuntimeError, ValueError) as e:
        return str(e)
    if attendues.keys() != obtenues.keys():
        return f"pistes {', '.join(obtenues) or 'absentes'} au lieu de {', '.join(attendues)}"
    for k, duree in attendues.items():
        if not duree_ok(duree, obtenues[k]):
            return f"piste {k} de {obtenues[k]:.1f} s au lieu de {duree:.1f} s"
    say(f"  relecture complète de {copie.name}…")
    erreurs = erreurs_de_lecture(outils, copie, say)
    return f"{len(erreurs)} erreur(s) de lecture, dont : {erreurs[0][:300]}" if erreurs else None


def _effacer(p: Path) -> None:
    """Efface un provisoire, en réessayant : ffmpeg peut mettre un instant à lâcher son fichier."""
    for _ in range(5):
        try:
            p.unlink(missing_ok=True)
            return
        except OSError:
            time.sleep(0.3)


def effacer_provisoires(dossier: Path) -> None:
    """Compressions inachevées (processus tué, PC éteint). Une compression encore en cours ailleurs
    perdrait au pire son travail : elle échoue, et son originale reste."""
    for p in dossier.glob(f"*{SUFFIXE}*.part.mp4"):
        try:
            p.unlink()
        except OSError:
            pass


def _copies_existantes(src: Path) -> list[Path]:
    """Versions compressées déjà là pour cette vidéo, écrites après elle (course refilmée : celles
    d'avant ne sont pas les siennes). Une compression coupée avant le manifeste en laisse une."""
    nom = re.compile(re.escape(src.stem + SUFFIXE) + r"(-\d+)?\.mp4")
    return sorted(p for p in src.parent.iterdir() if nom.fullmatch(p.name) and not plus_recente(src, p))


def compresser_fichier(src: Path, outils, nvenc: bool, say=print) -> Path:
    """Compresse src, relit la copie en entier, renvoie son chemin. RuntimeError si elle est incomplète.
    Jamais d'écrasement d'une vidéo existante ; src reste en place (`finir_remplacement`)."""
    for copie in _copies_existantes(src):
        defaut = defaut_copie(outils, src, copie, say)
        if defaut is None:
            say(f"  {copie.name} existe déjà.")
            sur_le_disque(copie)
            return copie
        say(f"  {copie.name} n'est pas reprise : {defaut}.")
    dest = nom_libre(nom_compresse(src))
    # Nom propre à ce passage : deux compressions en même temps n'écrivent pas dans le même fichier.
    tmp = dest.with_name(f"{dest.stem}.{uuid.uuid4().hex[:8]}.part.mp4")
    say(f"  compression de {src.name} ({src.stat().st_size / 1e9:.1f} Go, {'NVENC' if nvenc else 'CPU'})…")
    try:
        outils.lancer(["-i", str(src), "-map", "0", *options_video(nvenc), "-c:a", "copy",
                       "-movflags", "+faststart", str(tmp)])
        sur_le_disque(tmp)               # avant que l'originale puisse être supprimée
        defaut = defaut_copie(outils, src, tmp, say)
        if defaut is not None:
            raise RuntimeError(f"copie compressée incomplète, originale gardée : {defaut}")
        dest = nom_libre(nom_compresse(src))
        replace_file(tmp, dest)
    except BaseException:
        _effacer(tmp)                    # arrêtée (bouton Arrêter) ou ratée : pas de morceau qui traîne
        raise
    say(f"  {dest.name} : {dest.stat().st_size / 1e9:.2f} Go "
        f"({src.stat().st_size / max(dest.stat().st_size, 1):.0f} fois plus léger)")
    return dest


def reprendre_note(dossier: Path, manifeste: dict, seg: dict, outils, say=print) -> None:
    """Suppression notée par un passage précédent : relit la copie avant de la permettre. Si elle est
    absente ou incomplète, le segment pointe de nouveau vers l'originale, à recompresser."""
    from .formats import FULL_RACE
    nom = seg.get("original_to_delete")
    if nom is None:
        return
    original, copie = dossier / Path(nom).name, dossier / Path(seg["fichier"]).name
    if original == copie:                                    # manifeste abîmé : rien à supprimer
        del seg["original_to_delete"]
    elif original.exists() and not (copie.exists() and plus_recente(original, copie)):
        defaut = defaut_copie(outils, original, copie, say) if copie.exists() else "introuvable"
        if defaut is None:
            return
        say(f"  {copie.name} : {defaut}. Originale gardée, à recompresser.")
        seg["fichier"] = seg.pop("original_to_delete")
        seg.pop("compresse", None)
        manifeste["fichier"] = manifeste["segments"][0]["fichier"]
    else:
        return
    FULL_RACE.write(dossier, manifeste)


def finir_remplacement(dossier: Path, manifeste: dict, seg: dict, remplacer: bool, say=print) -> bool:
    """Supprime l'originale que le manifeste (déjà écrit) note à supprimer pour ce segment, puis
    retire la note. À n'appeler qu'après la relecture complète de la copie (`compresser_fichier` ou
    `reprendre_note`). L'originale est gardée et notée dans "original" avec remplacer=False, ou si
    elle est plus récente que la copie (autre capture). False si elle reste à supprimer."""
    from .formats import FULL_RACE
    nom = seg.get("original_to_delete")
    if nom is None:
        return True
    original = dossier / Path(nom).name
    if original.exists():
        if not remplacer:
            seg["original"] = nom
        elif plus_recente(original, dossier / Path(seg["fichier"]).name):
            say(f"  {original.name} est plus récente que sa version compressée : gardée.")
            seg["original"] = nom
        else:
            try:
                original.unlink()
            except OSError as e:                             # ouverte ailleurs : au prochain passage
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
    effacer_provisoires(dossier)
    nvenc = _nvenc_hevc(outils.ffmpeg)
    fini = True
    for seg in m.get("segments", []):
        reprendre_note(dossier, m, seg, outils, say)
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
