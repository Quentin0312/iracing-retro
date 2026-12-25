"""Le rendu : un segment par moment, puis leur assemblage en une vidéo avec ses chapitres."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from ..ffmpeg import Outils, trouver_outils
from ..formats import replace_file
from .overlay_ass import generer_ass
from .plan import ErreurPlan, Moment, Plan, bornes_session, charger_plan, morceaux

# « source » : taille du premier clip (ex. 1280x1024 sur un écran 5:4), sans
# recadrage ; les clips d'une autre taille reçoivent des bandes noires.
RESOLUTIONS = {"source": None, "540p": (960, 540), "720p": (1280, 720), "1080p": (1920, 1080),
               "1440p": (2560, 1440), "2160p": (3840, 2160)}


def atempo_chaine(facteur: float) -> str:
    """atempo n'accepte que 0,5 à 2 par filtre : on enchaîne si besoin."""
    parts, f = [], facteur
    while f < 0.5:
        parts.append("atempo=0.5")
        f /= 0.5
    parts.append(f"atempo={f:.4f}")
    return ",".join(parts)


def rendre_segment(o: Outils, m: Moment, plan: Plan, travail: Path, w: int, h: int, fps: int,
                   police: str) -> tuple[Path, float]:
    info = o.sonder(m.clip)
    if not info["video"]:
        raise ErreurPlan(f"moment {m.index + 1} : le clip ne contient pas de vidéo")
    debut, fin = bornes_session(m, info["duree"])
    pieces = morceaux(m, debut, fin)
    nom = f"segment_{m.index + 1:02d}"
    (travail / f"{nom}.ass").write_text(generer_ass(m, debut, fin, m.tours_total or plan.tours_total, police, w / h),
                                      encoding="utf-8")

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
              sortie: Path, travail: Path, fondu: float, qualite: str = "final") -> list[float]:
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
              *o.options_video(qualite), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
              str(sortie)])
    return debuts


def _montrables(o: Outils, moments: list[Moment]) -> tuple[list[Moment], tuple[int, int]]:
    """Les moments que leur clip montre vraiment, et la plus grande image parmi eux : un seul passage
    filmé en petite fenêtre, ou coupé avant son moment, ne gâche pas toute la vidéo."""
    gardes, tailles = [], []
    for m in moments:
        info = o.sonder(m.clip)
        try:
            bornes_session(m, info["duree"])
        except ErreurPlan as e:
            print(f"Attention : {e}, sauté")
            continue
        gardes.append(m)
        tailles.append(info["taille"])
    if not gardes:
        raise ErreurPlan("aucun moment à monter : leurs clips ne les montrent pas")
    return gardes, max(tailles, key=lambda t: (t[0] or 0) * (t[1] or 0))


def _mettre_en_place(finie: Path, sortie: Path) -> Path:
    """Remplace la vidéo d'avant. Ouverte dans un lecteur, Windows le refuse : la nouvelle est gardée à côté."""
    try:
        replace_file(finie, sortie)
        return sortie
    except PermissionError:
        a_cote = sortie.with_name(f"{sortie.stem}-nouvelle{sortie.suffix}")
        replace_file(finie, a_cote)
        print(f"Attention : {sortie.name} est ouverte ailleurs, la nouvelle vidéo est à côté")
        return a_cote


def monter(plan_chemin: Path, sortie: Path, resolution: str = "source", fps: int = 60,
           fondu: float = 0.5, encodeur: str = "auto", ffmpeg: str | None = None,
           police: str = "Arial", garder_travail: bool = False, verbeux: bool = False,
           qualite: str = "final") -> dict:
    plan = charger_plan(plan_chemin)
    o = trouver_outils(ffmpeg, encodeur, verbeux)
    plan.moments, (w, h) = _montrables(o, plan.moments)
    if RESOLUTIONS[resolution] is None:
        if not w or not h:
            raise ErreurPlan("taille des clips illisible ; préciser --resolution")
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
        # écrite à part puis mise en place : un montage interrompu n'abîme pas la vidéo d'avant
        finie = travail / f"finie{sortie.suffix}"
        debuts = assembler(o, segments, titres, plan.course, finie, travail, fondu, qualite)
        duree = o.sonder(finie)["duree"]
        sortie = _mettre_en_place(finie, sortie)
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
