"""Montage : assemble les clips capturés en une vidéo de rétrospective.

Entrée : un plan de montage JSON (format décrit dans docs/format-montage.md)
qui liste les moments forts, le clip capturé pour chacun et les données de
course (position, tour, écarts) à afficher en overlay.

Étapes :
1. Pour chaque moment : découpe du clip, mise au format de sortie (par
   défaut la taille native des captures, sans recadrage ; 16:9 en option),
   images par seconde fixes, overlay incrusté, ralentis.
2. Assemblage des segments avec un fondu court entre chaque moment, et un
   chapitre par moment dans le fichier final.

Son : celui du clip (bruit moteur, spotter s'il est capturé). Pas de musique,
conformément à la spécification.

Prérequis : ffmpeg et ffprobe dans le PATH (ou --ffmpeg / IRETRO_FFMPEG).

Usage : python -m iretro.montage plan.json [-o retro.mp4] [--resolution source|1080p|1440p]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .config import config
from .formats import MONTAGE_PLAN, FormatError, read_json

# « source » : taille du premier clip (ex. 1280x1024 sur un écran 5:4), sans
# recadrage ; les clips d'une autre taille reçoivent des bandes noires.
RESOLUTIONS = {"source": None, "540p": (960, 540), "720p": (1280, 720), "1080p": (1920, 1080),
               "1440p": (2560, 1440), "2160p": (3840, 2160)}

TITRES_PAR_TYPE = {
    "depart": "Départ",
    "depassement_fait": "Dépassement",
    "depassement_subi": "Dépassé",
    "bataille": "Bataille",
    "defense": "Défense",
    "incident": "Incident",
    "incident_evite": "Incident évité",
    "sortie_piste": "Sortie de piste",
    "dernier_tour": "Dernier tour",
    "arrivee": "Arrivée",
    "meilleur_tour": "Meilleur tour",
    "sortie_stand": "Sortie des stands",
}

# Coordonnées de l'overlay exprimées pour une hauteur de 1080 ; la largeur
# suit le ratio de la vidéo pour que libass ne déforme pas le texte.
ASS_H = 1080
DUREE_TITRE_S = 4.0
DUREE_FLASH_POSITION_S = 1.5


class ErreurPlan(ValueError):
    """Plan de montage invalide."""


# --------------------------------------------------------------------------
# Lecture du plan
# --------------------------------------------------------------------------

@dataclass
class Ralenti:
    debut_s: float
    fin_s: float
    facteur: float


@dataclass
class Moment:
    index: int
    type: str
    titre: str
    clip: Path
    clip_debut_session_s: float
    debut_s: float | None
    fin_s: float | None
    ralentis: list[Ralenti] = field(default_factory=list)
    donnees: list[dict] = field(default_factory=list)
    note: str = ""
    bandeaux: list[dict] = field(default_factory=list)


@dataclass
class Plan:
    moments: list[Moment]
    tours_total: int | None
    course: dict


def _nombre(d: dict, cle: str, ctx: str, defaut=None):
    v = d.get(cle, defaut)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ErreurPlan(f"{ctx} : « {cle} » doit être un nombre")
    return float(v)


def charger_plan(chemin: Path) -> Plan:
    chemin = Path(chemin)
    if not chemin.exists():
        raise ErreurPlan(f"plan introuvable : {chemin}")
    brut = read_json(chemin)
    if brut is None:
        raise ErreurPlan(f"{chemin} n'est pas un JSON valide")
    try:
        brut = MONTAGE_PLAN.check(brut)
    except FormatError as e:
        raise ErreurPlan(f"version de plan non prise en charge : {e}") from e
    course = brut.get("course") or {}
    tours_total = course.get("tours_total")
    moments_bruts = brut.get("moments")
    if not isinstance(moments_bruts, list) or not moments_bruts:
        raise ErreurPlan("le plan doit contenir une liste « moments » non vide")

    moments = []
    for i, m in enumerate(moments_bruts):
        ctx = f"moment {i + 1}"
        if "clip" not in m:
            raise ErreurPlan(f"{ctx} : « clip » manquant")
        clip = Path(m["clip"])
        if not clip.is_absolute():
            clip = (chemin.parent / clip).resolve()
        if not clip.exists():
            raise ErreurPlan(f"{ctx} : clip introuvable : {clip}")
        typ = m.get("type", "")
        debut = _nombre(m, "debut_s", ctx)
        fin = _nombre(m, "fin_s", ctx)
        if debut is not None and fin is not None and fin <= debut:
            raise ErreurPlan(f"{ctx} : fin_s doit être après debut_s")
        clip_t0 = _nombre(m, "clip_debut_session_s", ctx, debut if debut is not None else 0.0)
        if debut is not None and debut < clip_t0 - 1e-6:
            raise ErreurPlan(f"{ctx} : debut_s est avant le début du clip")
        ralentis = []
        for r in m.get("ralentis", []) or []:
            rd, rf = _nombre(r, "debut_s", ctx), _nombre(r, "fin_s", ctx)
            fac = _nombre(r, "facteur", ctx, 0.5)
            if rd is None or rf is None or rf <= rd:
                raise ErreurPlan(f"{ctx} : ralenti avec debut_s/fin_s invalides")
            if not 0.1 <= fac <= 1.0:
                raise ErreurPlan(f"{ctx} : facteur de ralenti entre 0,1 et 1 attendu")
            ralentis.append(Ralenti(rd, rf, fac))
        ralentis.sort(key=lambda r: r.debut_s)
        for a, b in zip(ralentis, ralentis[1:]):
            if b.debut_s < a.fin_s:
                raise ErreurPlan(f"{ctx} : deux ralentis se chevauchent")
        donnees = sorted((d for d in m.get("donnees", []) or [] if "t" in d), key=lambda d: d["t"])
        bandeaux = []
        for b in m.get("bandeaux", []) or []:
            t = _nombre(b, "t", ctx)
            if t is None or not b.get("titre"):
                raise ErreurPlan(f"{ctx} : chaque bandeau demande « t » et « titre »")
            bandeaux.append({"t": t, "titre": b["titre"], "note": b.get("note", "") or ""})
        bandeaux.sort(key=lambda b: b["t"])
        moments.append(Moment(
            index=i, type=typ, titre=m.get("titre") or TITRES_PAR_TYPE.get(typ, typ.replace("_", " ").capitalize()),
            clip=clip, clip_debut_session_s=clip_t0, debut_s=debut, fin_s=fin,
            ralentis=ralentis, donnees=donnees, note=m.get("note", "") or "", bandeaux=bandeaux,
        ))
    return Plan(moments=moments, tours_total=tours_total, course=course)


# --------------------------------------------------------------------------
# Temps : découpe et ralentis
# --------------------------------------------------------------------------

def bornes_session(m: Moment, duree_clip: float) -> tuple[float, float]:
    """Début et fin du moment en temps de session, bornés au clip."""
    fin_clip = m.clip_debut_session_s + duree_clip
    debut = m.debut_s if m.debut_s is not None else m.clip_debut_session_s
    fin = m.fin_s if m.fin_s is not None else fin_clip
    debut = max(debut, m.clip_debut_session_s)
    fin = min(fin, fin_clip)
    if fin - debut < 0.5:
        raise ErreurPlan(f"moment {m.index + 1} : moins de 0,5 s de vidéo disponible dans le clip")
    return debut, fin


def morceaux(m: Moment, debut: float, fin: float) -> list[tuple[float, float, float]]:
    """Découpe [debut, fin] en morceaux (début, fin, facteur), en secondes
    relatives au début du moment. Facteur 1 = vitesse normale."""
    res, t = [], debut
    for r in m.ralentis:
        a, b = max(r.debut_s, debut), min(r.fin_s, fin)
        if b - a < 0.1:
            continue
        if a - t > 0.05:
            res.append((t - debut, a - debut, 1.0))
        res.append((a - debut, b - debut, r.facteur))
        t = b
    if fin - t > 0.05 or not res:
        res.append((t - debut, fin - debut, 1.0))
    return res


def duree_sortie(pieces: list[tuple[float, float, float]]) -> float:
    return sum((b - a) / f for a, b, f in pieces)


def atempo_chaine(facteur: float) -> str:
    """atempo n'accepte que 0,5 à 2 par filtre : on enchaîne si besoin."""
    parts, f = [], facteur
    while f < 0.5:
        parts.append("atempo=0.5")
        f /= 0.5
    parts.append(f"atempo={f:.4f}")
    return ",".join(parts)


# --------------------------------------------------------------------------
# Overlay (sous-titres ASS incrustés)
# --------------------------------------------------------------------------

def _t_ass(s: float) -> str:
    s = max(0.0, s)
    cs = int(round(s * 100))
    h, cs = divmod(cs, 360000)
    mi, cs = divmod(cs, 6000)
    se, cs = divmod(cs, 100)
    return f"{h}:{mi:02d}:{se:02d}.{cs:02d}"


def _txt(s) -> str:
    return str(s).replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def _temps_perdu_en_rouge(texte: str) -> str:
    """Un temps perdu s'écrit « +12,4 s », sans mot : le rouge dit qu'il est perdu."""
    return re.sub(r"\+\d+(,\d+)? s\b", lambda t: r"{\c&H006B6BFF&}" + t.group(0) + r"{\c}", texte)


def _ecart(v: float) -> str:
    return f"{abs(v):.1f}".replace(".", ",") + " s"


def _texte_position(d: dict, tours_total) -> str | None:
    pos, tour = d.get("position"), d.get("tour")
    parts = []
    if pos is not None:
        parts.append(r"{\b1\fs64}P" + str(pos) + r"{\b0\fs40}")
    if tour is not None:
        parts.append(f"Tour {tour}" + (f"/{tours_total}" if tours_total else ""))
    return "   ".join(parts) or None


def _texte_ecarts(d: dict) -> str | None:
    lignes = []
    if d.get("ecart_devant_s") is not None:
        nom = f" {_txt(d['devant'])}" if d.get("devant") else ""
        lignes.append(f"Devant{nom}  {_ecart(d['ecart_devant_s'])}")
    if d.get("ecart_derriere_s") is not None:
        nom = f" {_txt(d['derriere'])}" if d.get("derriere") else ""
        lignes.append(f"Derrière{nom}  {_ecart(d['ecart_derriere_s'])}")
    return r"\N".join(lignes) or None


def generer_ass(m: Moment, debut: float, fin: float, tours_total, police: str = "Arial",
                ratio: float = 16 / 9) -> str:
    """Construit les sous-titres ASS de l'overlay d'un moment.
    Les temps sont relatifs au début du moment, avant ralenti."""
    duree = fin - debut
    entete = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {round(ASS_H * ratio)}
PlayResY: {ASS_H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Position,{police},40,&H00FFFFFF,&H00FFFFFF,&H64000000,&H64000000,0,0,0,0,100,100,0,0,3,14,0,1,60,60,60,1
Style: Ecarts,{police},32,&H00FFFFFF,&H00FFFFFF,&H64000000,&H64000000,0,0,0,0,100,100,0,0,3,10,0,1,60,60,165,1
Style: Titre,{police},54,&H00FFFFFF,&H00FFFFFF,&H50101010,&H50101010,1,0,0,0,100,100,0,0,3,16,0,7,60,60,50,1
Style: Note,{police},34,&H00FFFFFF,&H00FFFFFF,&H64000000,&H64000000,0,1,0,0,100,100,0,0,3,10,0,7,60,500,140,1
Style: Ralenti,{police},40,&H0000D7FF,&H0000D7FF,&H64000000,&H64000000,1,0,0,0,100,100,0,0,3,12,0,9,60,60,50,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []

    def ajout(style, a, b, texte, couche=0):
        a, b = max(0.0, a), min(duree, b)
        if b - a >= 0.05 and texte:
            ev.append(f"Dialogue: {couche},{_t_ass(a)},{_t_ass(b)},{style},,0,0,0,,{texte}")

    # Bandeaux : par défaut un seul, le titre du moment au début. Un clip qui
    # réunit plusieurs moments en a un par moment ; chacun s'efface avant le suivant.
    bandeaux = m.bandeaux or [{"t": debut, "titre": m.titre, "note": m.note}]
    for i, b in enumerate(bandeaux):
        a = max(0.0, b["t"] - debut)
        limite = (bandeaux[i + 1]["t"] - debut) if i + 1 < len(bandeaux) else duree
        ajout("Titre", a, min(a + DUREE_TITRE_S, limite), r"{\fad(250,400)}" + _txt(b["titre"]))
        if b.get("note"):
            debut_note, fin_note = a + 0.3, min(a + DUREE_TITRE_S + 2.0, limite)
            note = _txt(b["note"])
            rouge = _temps_perdu_en_rouge(note)
            if rouge == note:
                ajout("Note", debut_note, fin_note, r"{\fad(250,400)}" + note)
            else:
                # libass dessine un fond par morceau de couleur, et les fonds se chevauchent : le
                # fond vient de la ligne entière (texte invisible), le texte en couleur par-dessus
                ajout("Note", debut_note, fin_note, r"{\fad(250,400)\1a&HFF&}" + note)
                ajout("Note", debut_note, fin_note, r"{\fad(250,400)\3a&HFF&\4a&HFF&}" + rouge, couche=1)

    for r in m.ralentis:
        a, b = max(r.debut_s, debut) - debut, min(r.fin_s, fin) - debut
        fac = f"{r.facteur:g}".replace(".", ",")
        ajout("Ralenti", a, b, f"RALENTI ×{fac}")

    # Données : chaque échantillon vaut jusqu'au suivant. On n'émet un
    # événement que si le texte affiché change.
    for style, fabrique in (("Position", lambda d: _texte_position(d, tours_total)), ("Ecarts", _texte_ecarts)):
        courant, depuis = None, 0.0
        for d in m.donnees:
            t = d["t"] - debut
            texte = fabrique(d)
            if t <= 0:
                courant = texte
                continue
            if texte != courant:
                ajout(style, depuis, t, courant)
                courant, depuis = texte, t
        ajout(style, depuis, duree, courant)

    # Flash vert ou rouge quand la position change pendant le moment : le même encadré, coloré.
    # Il s'arrête au changement suivant : deux flashs en même temps s'empileraient sur les écarts.
    changements, precedente = [], None
    for d in m.donnees:
        pos = d.get("position")
        if pos is None:
            continue
        t = d["t"] - debut
        if precedente is not None and pos != precedente and t > 0:
            changements.append((t, pos < precedente))
        precedente = pos
    for i, (t, gain) in enumerate(changements):
        fin_flash = min(t + DUREE_FLASH_POSITION_S,
                        changements[i + 1][0] if i + 1 < len(changements) else duree)
        couleur = r"\3c&H0000B050&\4c&H0000B050&" if gain else r"\3c&H003030D0&\4c&H003030D0&"
        # un encadré par texte affiché pendant le flash (le tour peut changer pendant)
        textes = [(d["t"] - debut, _texte_position(d, tours_total)) for d in m.donnees]
        courant, depuis = None, t
        for quand, texte in textes:
            if quand <= t:
                courant = texte
            elif quand < fin_flash and texte != courant:
                if courant:
                    ajout("Position", depuis, quand, "{" + couleur + "}" + courant, couche=1)
                courant, depuis = texte, quand
        if courant:
            ajout("Position", depuis, fin_flash, "{" + couleur + "}" + courant, couche=1)

    return entete + "\n".join(ev) + "\n"


# --------------------------------------------------------------------------
# ffmpeg
# --------------------------------------------------------------------------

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
        r = subprocess.run(cmd, cwd=cwd, capture_output=not self.verbeux, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"ffmpeg a échoué ({r.returncode}) :\n{(r.stderr or '')[-3000:]}")

    def sonder(self, fichier: Path) -> dict:
        r = subprocess.run([self.ffprobe, "-v", "error", "-show_entries",
                            "format=duration:stream=codec_type,width,height,avg_frame_rate,duration",
                            "-of", "json", str(fichier)], capture_output=True, text=True)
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
        """qualite : 'intermediaire' (quasi sans perte) ou 'final'."""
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


def capture_conforme(info: dict, images_par_s_voulues: int) -> bool:
    """Un clip est filmé comme la chaîne le fait aujourd'hui : image 16/9 de 720 lignes ou
    plus (écran virtuel) et au moins 90 % des images par seconde réglées. Un clip d'essai
    filmé dans la petite fenêtre d'iRacing (920x720 à 30 i/s, 19/12) ne l'est pas."""
    w, h = info.get("taille") or (None, None)
    ips = info.get("images_par_s")
    return (bool(w and h) and w * 9 == h * 16 and h >= 720
            and ips is not None and ips >= 0.9 * images_par_s_voulues)


def trouver_outils(ffmpeg: str | None, encodeur: str, verbeux: bool) -> Outils:
    ff = ffmpeg or config().outils.ffmpeg
    if not ff or not Path(ff).exists() and not shutil.which(ff):
        raise SystemExit("ffmpeg introuvable. Sous Windows : winget install Gyan.FFmpeg, puis rouvrir le terminal.")
    ff_path = Path(shutil.which(ff) or ff)
    probe = ff_path.with_name(ff_path.name.replace("ffmpeg", "ffprobe"))
    fp = str(probe) if probe.exists() else shutil.which("ffprobe")
    if not fp:
        raise SystemExit("ffprobe introuvable (il est livré avec ffmpeg).")
    if encodeur == "auto":
        encodeur = "nvenc" if _nvenc_disponible(str(ff_path)) else "x264"
    return Outils(str(ff_path), fp, encodeur, verbeux)


def _nvenc_disponible(ffmpeg: str) -> bool:
    """Vrai si un encodage NVENC fonctionne réellement (carte NVIDIA présente)."""
    r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                        "color=black:s=256x256:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"],
                       capture_output=True, text=True)
    return r.returncode == 0


def rendre_segment(o: Outils, m: Moment, plan: Plan, travail: Path, w: int, h: int, fps: int,
                   police: str) -> tuple[Path, float]:
    info = o.sonder(m.clip)
    if not info["video"]:
        raise ErreurPlan(f"moment {m.index + 1} : le clip ne contient pas de vidéo")
    debut, fin = bornes_session(m, info["duree"])
    pieces = morceaux(m, debut, fin)
    nom = f"segment_{m.index + 1:02d}"
    (travail / f"{nom}.ass").write_text(generer_ass(m, debut, fin, plan.tours_total, police, w / h), encoding="utf-8")

    entrees = ["-ss", f"{debut - m.clip_debut_session_s:.3f}", "-t", f"{fin - debut:.3f}", "-i", str(m.clip)]
    if not info["audio"]:
        entrees += ["-f", "lavfi", "-t", f"{fin - debut:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    src_a = "[0:a]" if info["audio"] else "[1:a]"

    # Le nom du fichier .ass est relatif : ffmpeg tourne dans le dossier de
    # travail, ce qui évite l'échappement des chemins Windows (C\:) dans le filtre.
    g = [f"[0:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
         f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p,ass={nom}.ass[base]",
         f"{src_a}aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[abase]"]
    if len(pieces) == 1:
        g.append("[base]null[vc]")
        g.append("[abase]anull[ac]")
    else:
        n = len(pieces)
        g.append(f"[base]split={n}" + "".join(f"[vs{i}]" for i in range(n)))
        g.append(f"[abase]asplit={n}" + "".join(f"[as{i}]" for i in range(n)))
        for i, (a, b, f) in enumerate(pieces):
            g.append(f"[vs{i}]trim=start={a:.3f}:end={b:.3f},setpts=(PTS-STARTPTS)/{f:.4f}[v{i}]")
            tempo = "" if f == 1.0 else "," + atempo_chaine(f)
            g.append(f"[as{i}]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS{tempo}[a{i}]")
        g.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac]")
    g.append(f"[vc]fps={fps}[v]")

    sortie = travail / f"{nom}.mp4"
    o.lancer([*entrees, "-filter_complex", ";".join(g), "-map", "[v]", "-map", "[ac]",
              *o.options_video("intermediaire"), "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
              "-video_track_timescale", "90000", sortie.name], cwd=travail)
    return sortie, o.sonder(sortie)["duree_image"]


def _metadonnees_chapitres(titres: list[str], debuts: list[float], total: float, course: dict) -> str:
    def esc(s):
        return "".join("\\" + c if c in "=;#\\\n" else c for c in str(s))
    lignes = [";FFMETADATA1"]
    titre = " · ".join(str(course[k]) for k in ("serie", "circuit", "date") if course.get(k))
    if titre:
        lignes.append(f"title={esc(titre)}")
    for i, (t, d) in enumerate(zip(titres, debuts)):
        f = debuts[i + 1] if i + 1 < len(debuts) else total
        lignes += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(d * 1000)}", f"END={int(f * 1000)}", f"title={esc(t)}"]
    return "\n".join(lignes) + "\n"


def assembler(o: Outils, segments: list[tuple[Path, float]], titres: list[str], course: dict,
              sortie: Path, travail: Path, fondu: float) -> list[float]:
    """Assemble les segments avec un fondu enchaîné. Renvoie le début de
    chaque moment dans la vidéo finale.

    Les durées sont celles de l'image : le son de chaque segment est complété (silence) ou coupé à
    la même durée, sinon chaque fondu avance le son de ce qui lui manque et les écarts s'additionnent."""
    n = len(segments)
    durees = [d for _, d in segments]
    # Le fondu ne doit pas manger plus d'un tiers d'un segment.
    fondu = max(0.0, min([fondu] + [d / 3 for d in durees]))
    debuts, t = [], 0.0
    for i, d in enumerate(durees):
        debuts.append(t)
        t += d - (fondu if i < n - 1 else 0)
    total = t

    meta = travail / "chapitres.txt"
    meta.write_text(_metadonnees_chapitres(titres, debuts, total, course), encoding="utf-8")

    entrees = []
    for p, _ in segments:
        entrees += ["-i", str(p)]
    entrees += ["-f", "ffmetadata", "-i", str(meta)]

    g = [f"[{i}:a]apad,atrim=end={d:.6f}[s{i}]" for i, d in enumerate(durees)]
    if n == 1 or fondu == 0:
        g.append("".join(f"[{i}:v][s{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][a]")
    else:
        v, a = "[0:v]", "[s0]"
        for i in range(1, n):
            vo, ao = (f"[x{i}]", f"[y{i}]") if i < n - 1 else ("[v]", "[a]")
            g.append(f"{v}[{i}:v]xfade=transition=fade:duration={fondu:.3f}:offset={debuts[i]:.3f}{vo}")
            g.append(f"{a}[s{i}]acrossfade=d={fondu:.3f}{ao}")
            v, a = vo, ao
    o.lancer([*entrees, "-filter_complex", ";".join(g), "-map", "[v]", "-map", "[a]",
              "-map_metadata", str(n), "-map_chapters", str(n),
              *o.options_video("final"), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
              str(sortie)])
    return debuts


def monter(plan_chemin: Path, sortie: Path, resolution: str = "source", fps: int = 60,
           fondu: float = 0.5, encodeur: str = "auto", ffmpeg: str | None = None,
           police: str = "Arial", garder_travail: bool = False, verbeux: bool = False) -> dict:
    plan = charger_plan(plan_chemin)
    o = trouver_outils(ffmpeg, encodeur, verbeux)
    if RESOLUTIONS[resolution] is None:
        w, h = o.sonder(plan.moments[0].clip)["taille"]
        if not w or not h:
            raise ErreurPlan("taille du premier clip illisible ; préciser --resolution")
        w, h = w - w % 2, h - h % 2  # x264 exige des dimensions paires
    else:
        w, h = RESOLUTIONS[resolution]
    sortie = Path(sortie).resolve()
    sortie.parent.mkdir(parents=True, exist_ok=True)
    travail = Path(tempfile.mkdtemp(prefix=f".{sortie.stem}_travail_", dir=sortie.parent))
    print(f"Encodeur : {o.encodeur}, {w}x{h} à {fps} i/s, {len(plan.moments)} moments")
    try:
        segments = []
        for m in plan.moments:
            print(f"  [{m.index + 1}/{len(plan.moments)}] {m.titre}")
            segments.append(rendre_segment(o, m, plan, travail, w, h, fps, police))
        print("  Assemblage...")
        titres = [m.titre for m in plan.moments]
        debuts = assembler(o, segments, titres, plan.course, sortie, travail, fondu)
        duree = o.sonder(sortie)["duree"]
    finally:
        if garder_travail:
            print(f"Dossier de travail conservé : {travail}")
        else:
            shutil.rmtree(travail, ignore_errors=True)
    print(f"Vidéo prête : {sortie} ({duree:.1f} s)")
    for t, titre in zip(debuts, titres):
        print(f"  {int(t // 60)}:{t % 60:04.1f}  {titre}")
    return {"sortie": str(sortie), "duree_s": duree,
            "chapitres": [{"debut_s": round(t, 2), "titre": ti} for t, ti in zip(debuts, titres)]}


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
