"""Vidéo de contrôle du moteur de détection : la course avec mes pédales, mon volant et ce que
`techniques.py` a reconnu, pour juger à l'œil si la détection est juste.

  python -m iretro.telemetrie.controle iRacingRetro/courses/<course> --extraits 347.5-399 444.5-456

Lit pilotage.json, telemetrie.json.gz et la vidéo de la course entière (jamais modifiée) ; écrit une
vidéo à part dans iRacingRetro/essais/controle-pilotage/. Un extrait se donne en secondes de session,
l'horloge de tous les fichiers. À relancer après chaque réglage de seuil : c'est un outil de réglage,
pas l'affichage de l'appli.

Lecture du bandeau : « maintenant » est au bord droit, les quatre dernières secondes défilent vers la
gauche. Dessiné en sous-titres ASS par ffmpeg, comme l'overlay du montage.
"""
from __future__ import annotations

import argparse
import bisect
import math
import sys
import tempfile
from pathlib import Path

from ..common import DATA_DIR
from ..formats import DRIVING, FULL_RACE, TELEMETRY, video_time
from ..formats.telemetrie import BALANCE, BRAKE, TECHNIQUES, THROTTLE
from ..ffmpeg import trouver_outils

L, H = 1920, 1080
FENETRE_S = 4.0                         # passé visible dans le bandeau
IMAGE_S = 1 / 30                        # rythme de dessin du volant et des pédales
# bandeau en haut de l'image : la voiture et la piste sont au centre et en bas
X0, Y0, LARGEUR, HAUTEUR = 40, 24, 1840, 318
BX, BL = 600, 900                       # zone qui défile
VITESSE = BL / FENETRE_S                # pixels par seconde
Y_PEDALES, H_PEDALES = Y0 + 16, 72
Y_VOLANT, H_VOLANT = Y0 + 98, 74
Y_LIGNES, H_LIGNE = Y0 + 184, 31        # une ligne par famille de détection
VOLANT_MAX_DEG = 100.0
TENUE_S = 1.2                           # un nom reste lisible après la fin d'un moment bref
VOLANT_X, VOLANT_Y, VOLANT_R = 150, Y0 + 168, 76
BARRE_Y, BARRE_H, BARRE_L = Y0 + 72, 180, 44
BARRES = (("brake", "Frein", 330), ("throttle", "Accélérateur", 470))

# couleurs de l'appli (app/src/design/tokens.css), en RVB
TEXTE, DISCRET, FOND, RAIL = "e8ecf1", "aab4c0", "0a0c10", "354150"
AMBRE, BLEU, VIOLET, JAUNE = "c48a1a", "3aa0f5", "b57af0", "f7d046"
SARCELLE, ROSE = "5cc8c8", "f08bb4"     # propres à cette vidéo : ni un sous-virage, ni un survirage
SOMBRE = {AMBRE: "7a5a1c", BLEU: "28608f"}
COULEURS = {
    "straight_braking": SOMBRE[AMBRE], "light_braking": SOMBRE[AMBRE], "trail_braking": AMBRE, "corner_braking": AMBRE,
    "clean_throttle": BLEU, "hesitant_throttle": BLEU, "lift": SOMBRE[BLEU], "coasting": RAIL,
    "understeer": VIOLET, "oversteer": "dde5ee", "four_wheel_drift": SARCELLE, "brake_release_rotation": ROSE,
    "wheel_lock": JAUNE, "spin": JAUNE,
}
# une ligne par famille ; le blocage a la sienne, car il arrive souvent en même temps qu'un survirage.
# Un début de blocage isolé n'apprend rien (retour de Quentin) : il reste dans les données, sans être dessiné
LIGNES = (("Frein", BRAKE, None), ("Accélérateur", THROTTLE, None),
          ("Adhérence", BALANCE, ("understeer", "oversteer", "four_wheel_drift", "brake_release_rotation", "spin")), ("Roues", BALANCE, ("wheel_lock",)))
# certains moments ne se reconnaissent qu'en cours de route : leur nom d'ici là
EN_COURS = {"clean_throttle": "Reprise", "hesitant_throttle": "Reprise", "spin": "Survirage"}

ENTETE = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {L}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: D,{{police}},26,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _c(rvb: str) -> str:
    return f"&H{rvb[4:6]}{rvb[2:4]}{rvb[0:2]}&".upper()


def _temps(s: float) -> str:
    cs = round(s * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _rect(w: float, h: float) -> str:
    return f"m 0 0 l {w:.1f} 0 {w:.1f} {h:.1f} 0 {h:.1f}"


class Dessin:
    """Le bandeau d'un extrait [debut, fin] (secondes de session), en événements ASS."""

    def __init__(self, telem: dict, doc: dict, debut: float, fin: float):
        ch = telem["channels"]
        i, j = bisect.bisect_left(ch["t"], debut - FENETRE_S), bisect.bisect_right(ch["t"], fin)
        self.ch = {k: ch[k][i:j] for k in ("t", "brake", "throttle", "steering_deg")}
        self.t, self.doc, self.debut, self.fin = self.ch["t"], doc, debut, fin
        self.ev: list[str] = []

    def ajout(self, a: float, b: float, texte: str, couche: int = 1) -> None:
        a, b = max(0.0, a - self.debut), min(self.fin, b) - self.debut
        if round(b * 100) > round(a * 100):
            self.ev.append(f"Dialogue: {couche},{_temps(a)},{_temps(b)},D,,0,0,0,,{texte}")

    def texte(self, a, b, x, y, mots, taille=24, couleur=TEXTE, ancre=4, gras=False, couche=3) -> None:
        self.ajout(a, b, f"{{\\an{ancre}\\pos({x:.0f},{y:.0f})\\fs{taille}\\b{int(gras)}\\1c{_c(couleur)}}}{mots}", couche)

    def forme(self, a, b, x, y, trace, couleur, alpha=0, couche=1, extra="") -> None:
        self.ajout(a, b, f"{{\\an7\\pos({x:.1f},{y:.1f})\\1c{_c(couleur)}\\1a&H{alpha:02X}&{extra}\\p1}}{trace}", couche)

    def defile(self, t0: float, t1: float, y: float, contenu: str, style: str, couche: int = 2,
               depuis: float = 0.0) -> None:
        """Un dessin dont l'origine est l'instant t0 : entre par la droite à t0 (visible dès `depuis`), sort
        par la gauche."""
        a, b = max(t0, depuis, self.debut), min(t1 + FENETRE_S, self.fin)
        if b <= a:
            return
        a = self.debut + round((a - self.debut) * 100) / 100       # l'ASS compte en centièmes
        b = self.debut + round((b - self.debut) * 100) / 100
        xa, xb = (BX + BL - (t - t0) * VITESSE for t in (a, b))
        self.ajout(a, b, f"{{\\an7\\move({xa:.2f},{y:.1f},{xb:.2f},{y:.1f})\\clip({BX},{Y0},{BX + BL},{Y0 + HAUTEUR})"
                         f"{style}}}{contenu}", couche)

    # ------------------------------------------------ morceaux du bandeau

    def fixe(self) -> None:
        a, b = self.debut, self.fin
        self.forme(a, b, X0, Y0, _rect(LARGEUR, HAUTEUR), FOND, alpha=0x30, couche=0)
        for cle, nom, x in BARRES:
            self.forme(a, b, x, BARRE_Y, _rect(BARRE_L, BARRE_H), RAIL)
            self.texte(a, b, x + BARRE_L / 2, Y0 + 276, nom, 24, AMBRE if cle == "brake" else BLEU, 5)
        for y, h in ((Y_PEDALES, H_PEDALES), (Y_VOLANT, H_VOLANT)):
            self.forme(a, b, BX, y, _rect(BL, h), RAIL, alpha=0xA0)
        self.forme(a, b, BX, Y_VOLANT + H_VOLANT / 2, _rect(BL, 1), DISCRET, alpha=0x80)
        self.texte(a, b, BX + BL + 20, Y_PEDALES + H_PEDALES / 2, "Pédales", 24, DISCRET)
        self.texte(a, b, BX + BL + 20, Y_VOLANT + H_VOLANT / 2, "Volant", 24, DISCRET)
        for k in range(len(LIGNES)):
            self.forme(a, b, BX, Y_LIGNES + k * H_LIGNE + 3, _rect(BL, H_LIGNE - 6), RAIL, alpha=0xC0)

    def commandes(self) -> None:
        """Volant qui tourne et pédales qui montent, image par image."""
        n = max(1, round((self.fin - self.debut) / IMAGE_S))
        r = VOLANT_R
        k = 0.5523 * r
        cercle = (f"m {r} 0 b {r + k:.0f} 0 {2 * r} {r - k:.0f} {2 * r} {r} b {2 * r} {r + k:.0f} {r + k:.0f} {2 * r} {r} {2 * r} "
                  f"b {r - k:.0f} {2 * r} 0 {r + k:.0f} 0 {r} b 0 {r - k:.0f} {r - k:.0f} 0 {r} 0")
        self.ajout(self.debut, self.fin, f"{{\\an7\\pos({VOLANT_X - r},{VOLANT_Y - r})\\1a&HFF&\\3c{_c(TEXTE)}\\bord7\\p1}}{cercle}", 2)
        for i in range(n):
            a, b = self.debut + i * IMAGE_S, self.debut + (i + 1) * IMAGE_S
            j = min(len(self.t) - 1, bisect.bisect_left(self.t, a))
            angle = self.ch["steering_deg"][j] or 0.0
            # branches et repère du haut, tournés autour du centre (positif : à gauche, comme \\frz)
            branches = f"m -{r - 4} -6 l {r - 4} -6 {r - 4} 6 7 6 7 {r - 4} -7 {r - 4} -7 6 -{r - 4} 6"
            repere = f"m -9 -{r + 9} l 9 -{r + 9} 9 -{r - 9} -9 -{r - 9}"
            for forme, couleur in ((branches, TEXTE), (repere, JAUNE)):
                pts = _tourner(forme, angle)
                self.ajout(a, b, f"{{\\an7\\pos({VOLANT_X},{VOLANT_Y})\\1c{_c(couleur)}\\p1}}{pts}", 3)
            self.texte(a, b, VOLANT_X, Y0 + 276, f"{abs(angle):.0f}°", 24, TEXTE, 5)
            for cle, _, x in BARRES:
                v = max(0.0, min(1.0, self.ch[cle][j] or 0.0))
                if v > 0.005:
                    self.forme(a, b, x, BARRE_Y + BARRE_H * (1 - v), _rect(BARRE_L, BARRE_H * v),
                               AMBRE if cle == "brake" else BLEU, couche=2)

    def courbes(self) -> None:
        """Pédales et volant sur les dernières secondes, par tranches d'une demi-seconde."""
        def y_pedale(v):
            return (H_PEDALES - 6) * (1 - max(0.0, min(1.0, v or 0.0))) + 3

        def y_volant(v):
            return H_VOLANT / 2 * (1 - max(-1.0, min(1.0, (v or 0.0) / VOLANT_MAX_DEG)))
        traces = (("throttle", y_pedale, Y_PEDALES, BLEU), ("brake", y_pedale, Y_PEDALES, AMBRE),
                  ("steering_deg", y_volant, Y_VOLANT, TEXTE))
        pas = 30
        for i in range(0, len(self.t) - 1, pas):
            j = min(len(self.t) - 1, i + pas + 1)          # un point de recouvrement : pas de coupure visible
            t0 = self.t[i]
            for cle, f, y, couleur in traces:
                pts = [((self.t[k] - t0) * VITESSE, f(self.ch[cle][k])) for k in range(i, j + 1)]
                haut = " ".join(f"{px:.1f} {py - 1:.1f}" for px, py in pts)
                bas = " ".join(f"{px:.1f} {py + 1:.1f}" for px, py in reversed(pts))
                premier, _, reste = haut.partition(" ")
                py, _, reste = reste.partition(" ")
                self.defile(t0, self.t[j], y, f"m {premier} {py} l {reste} {bas}", f"\\1c{_c(couleur)}\\3c{_c(couleur)}\\bord1.2\\p1")

    def detections(self) -> None:
        for ligne, (famille, track, types) in enumerate(LIGNES):
            y = Y_LIGNES + ligne * H_LIGNE
            milieu, x = y + H_LIGNE / 2, BX + BL + 20
            moments = [m for m in self.doc.get("techniques") or [] if m["track"] == track
                       and (types is None or m["kind"] in types)
                       and m["end_s"] > self.debut - FENETRE_S and m["start_s"] < self.fin]
            libre = self.debut                      # le nom de la ligne s'affiche quand il n'y a pas de moment
            for k, m in enumerate(moments):
                a, b = m["start_s"], m["end_s"]
                couleur, titre = COULEURS[m["kind"]], TECHNIQUES[m["kind"]][1]
                suivant = moments[k + 1]["start_s"] if k + 1 < len(moments) else math.inf
                self.defile(a, b, y + 3, _rect((b - a) * VITESSE, H_LIGNE - 6), f"\\1c{_c(couleur)}\\p1")
                connu = _reconnu(m)
                largeur_s = (9.5 * len(titre) + 16) / VITESSE
                if b - a >= largeur_s:              # le nom dans la barre, sinon juste après s'il y a la place
                    self.defile(a + 8 / VITESSE, b, milieu - 12, titre, f"\\fs22\\1c{_c(_sur(couleur))}", 3, connu)
                elif suivant - b >= largeur_s:
                    self.defile(b + 8 / VITESSE, b + largeur_s, milieu - 12, titre, f"\\fs22\\1c{_c(_clair(couleur))}", 3)
                fin = min(max(b, connu + TENUE_S), suivant)
                if fin <= self.debut:
                    continue
                self.texte(libre, a, x, milieu, famille, 24, DISCRET)
                if connu > a:
                    self.texte(a, min(connu, fin), x, milieu, EN_COURS[m["kind"]], 28, _clair(couleur), gras=True)
                self.texte(connu, fin, x, milieu, titre, 28, _clair(couleur), gras=True)
                libre = max(libre, fin)
            self.texte(libre, self.fin, x, milieu, famille, 24, DISCRET)

    def titre(self) -> None:
        for p in self.doc["passes"]:
            if p.get("time_s") and p["end_s"] > self.debut and p["start_s"] < self.fin:
                self.texte(p["start_s"], p["end_s"], X0 + 20, Y0 + 32, f"Tour {p['lap']}, {p['corner']}", 28, gras=True)

    def ass(self, police: str = "Arial") -> str:
        for f in (self.fixe, self.commandes, self.courbes, self.detections, self.titre):
            f()
        return ENTETE.replace("{police}", police) + "\n".join(self.ev) + "\n"


def _reconnu(m: dict) -> float:
    """L'instant où le moment mérite son nom : une reprise n'est hésitante qu'une fois redescendue."""
    if m["kind"] == "hesitant_throttle":
        return (m.get("measures") or {}).get("first_drop_s") or m["start_s"]
    return m["end_s"] if m["kind"] in EN_COURS else m["start_s"]


def _clair(couleur: str) -> str:
    """Un nom écrit dans la couleur sombre de sa barre serait illisible sur le bandeau."""
    return {SOMBRE[AMBRE]: AMBRE, SOMBRE[BLEU]: BLEU, RAIL: DISCRET}.get(couleur, couleur)


def _sur(couleur: str) -> str:
    """Couleur du nom écrit dans une barre."""
    return TEXTE if couleur in (*SOMBRE.values(), RAIL) else FOND


def _tourner(trace: str, degres: float) -> str:
    """Un tracé centré sur l'origine, tourné vers la gauche."""
    c, s = math.cos(math.radians(degres)), math.sin(math.radians(degres))
    mots, out, x = trace.split(), [], None
    for m in mots:
        if m in "mlb":
            out.append(m)
        elif x is None:
            x = float(m)
        else:
            y = float(m)
            out.append(f"{x * c + y * s:.1f} {y * c - x * s:.1f}")
            x = None
    return " ".join(out)


def produire(dossier: Path, extraits: list[tuple[float, float]], sortie: Path, ffmpeg: str | None = None,
             encodeur: str = "auto", police: str = "Arial", videos: list[tuple[Path, float]] | None = None) -> Path:
    """La vidéo de contrôle : les extraits bout à bout. `videos` : (fichier, seconde de session à son
    instant 0) de chaque extrait, à la place de la vidéo de la course entière."""
    doc, telem = DRIVING.load(dossier), TELEMETRY.load(dossier)
    if videos is None:
        m = FULL_RACE.load(dossier)
        videos = [(Path(DATA_DIR) / m["fichier"], a - video_time(a, m["debut_s"], m["time_jumps"])) for a, _ in extraits]
    o = trouver_outils(ffmpeg, encodeur, False)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    entrees, filtres = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for i, ((a, b), (video, zero)) in enumerate(zip(extraits, videos)):
            (Path(tmp) / f"{i}.ass").write_text(Dessin(telem, doc, a, b).ass(police), encoding="utf-8")
            entrees += ["-ss", f"{a - zero:.3f}", "-t", f"{b - a:.3f}", "-i", str(video.resolve())]
            filtres.append(f"[{i}:v]scale={L}:{H},setsar=1,setpts=PTS-STARTPTS,ass={i}.ass,format=yuv420p[v{i}];"
                           f"[{i}:a]aresample=48000,asetpts=PTS-STARTPTS[a{i}]")
        n = len(extraits)
        g = ";".join(filtres) + ";" + "".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][a]"
        o.lancer([*entrees, "-filter_complex", g, "-map", "[v]", "-map", "[a]", *o.options_video("final"),
                  "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(sortie.resolve())], cwd=Path(tmp))
    return sortie


def _extrait(texte: str) -> tuple[float, float]:
    a, _, b = texte.partition("-")
    if not b or float(b) <= float(a):
        raise argparse.ArgumentTypeError(f"extrait attendu sous la forme 347.5-399, reçu {texte!r}")
    return float(a), float(b)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier", type=Path, help="iRacingRetro/courses/<course>/")
    p.add_argument("--extraits", nargs="+", type=_extrait, required=True, metavar="DEBUT-FIN",
                   help="en secondes de session")
    p.add_argument("--sortie", type=Path, help="défaut : iRacingRetro/essais/controle-pilotage/<course>.mp4")
    p.add_argument("--ffmpeg")
    a = p.parse_args(argv)
    sortie = a.sortie or Path(DATA_DIR) / "essais" / "controle-pilotage" / f"{a.dossier.resolve().name}.mp4"
    print(f"Vidéo de contrôle : {produire(a.dossier, a.extraits, sortie, a.ffmpeg)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
