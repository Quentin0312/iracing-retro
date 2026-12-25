"""L'overlay incrusté dans la rétrospective, en sous-titres ASS : le même classement autour de moi que le
lecteur de l'appli (`RaceTower`), et le titre du moment."""
from __future__ import annotations

import re
from collections.abc import Callable

from .plan import Moment

# Coordonnées de l'overlay exprimées pour une hauteur de 1080 ; la largeur
# suit le ratio de la vidéo pour que libass ne déforme pas le texte.
ASS_H = 1080
DUREE_TITRE_S = 4.0
DUREE_FLASH_POSITION_S = 1.5
# Couleurs de l'appli (app/src/design/tokens.css), en ASS : bleu, vert, rouge.
FOND = r"\1c&H100C0A&\1a&H38&"     # --color-video-panel
TEXTE, TEXTE_DISCRET = "&HF1ECE8&", "&HC0B4AA&"
GAIN, PERTE = "&H8DD658&", "&H6B6BFF&"
# Le classement, en haut à gauche : colonnes de largeur fixe, le cadre ne bouge pas quand les pilotes changent.
MARGE, LARGEUR, LIGNE, TAILLE = 40, 480, 42, 27
X_PLACE, X_NOM, X_ECART = MARGE + 14, MARGE + 72, MARGE + LARGEUR - 14
NOM_MAX = 22


def _t_ass(s: float) -> str:
    s = max(0.0, s)
    cs = int(round(s * 100))
    h, cs = divmod(cs, 360000)
    mi, cs = divmod(cs, 6000)
    se, cs = divmod(cs, 100)
    return f"{h}:{mi:02d}:{se:02d}.{cs:02d}"


def _txt(s) -> str:
    return str(s).replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def _temps_colores(texte: str) -> str:
    """Un temps perdu s'écrit « +12,4 s » en rouge, un temps gagné « −0,5 s » en vert, sans mot."""
    return re.sub(r"([+−])\d+(,\d+)? s\b(/tour)?", lambda t: "{\\c" + (PERTE if t.group(1) == "+" else GAIN) + "}"
                  + t.group(0) + "{\\c" + TEXTE + "}", texte)


def _rythme(r: dict | None) -> str:
    """« +0,5 s/tour » : mon temps au tour face au sien (le nombre de tours reste dans le plan)."""
    if not r:
        return ""
    v = r["s_par_tour"]
    return f"{'+' if v > 0 else '−'}{abs(v):.1f} s/tour".replace(".", ",")


def _nom(nom) -> str:
    nom = _txt(nom or "")
    return nom if len(nom) <= NOM_MAX else nom[:NOM_MAX - 1].rstrip() + "…"


def _lignes(d: dict) -> list[tuple]:
    """Les lignes du classement : (place, nom, écart, moi), de la voiture devant à celle de derrière."""
    pos = d.get("position")
    if pos is None:
        return []
    ecart = lambda v: "" if v is None else f"{abs(v):.2f}".replace(".", ",")  # noqa: E731
    lignes = [(f"P{pos}", "Moi", "", True)]
    if d.get("devant") and pos > 1:
        lignes.insert(0, (f"P{d.get('place_devant') or pos - 1}", _nom(d["devant"]), ecart(d.get("ecart_devant_s")), False))
    if d.get("derriere"):
        lignes.append((f"P{d.get('place_derriere') or pos + 1}", _nom(d["derriere"]), ecart(d.get("ecart_derriere_s")), False))
    return lignes


def _tour(d: dict, tours_total) -> str | None:
    return None if d.get("tour") is None else f"Tour {d['tour']}" + (f" / {tours_total}" if tours_total else "")


def _rectangle(y: int, hauteur: int, style: str = FOND) -> str:
    return (rf"{{\an7\pos({MARGE},{y})\p1{style}}}m 0 0 l {LARGEUR} 0 {LARGEUR} {hauteur} 0 {hauteur}")


def _cellule(x: int, y: int, cote: int, texte: str, moi: bool) -> str:
    return rf"{{\an{cote}\pos({x},{y + LIGNE // 2})\c{TEXTE if moi else TEXTE_DISCRET}\b{int(moi)}}}{texte}"


def generer_ass(m: Moment, debut: float, fin: float, tours_total, police: str = "Arial",
                ratio: float = 16 / 9) -> str:
    """Construit les sous-titres ASS de l'overlay d'un moment.
    Les temps sont relatifs au début du moment, avant ralenti."""
    duree = fin - debut
    # BorderStyle 4 : un seul fond par encadré (BackColour), sans les recouvrements plus foncés
    # qu'un fond par morceau de texte laisse entre deux lignes.
    entete = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {round(ASS_H * ratio)}
PlayResY: {ASS_H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Classement,{police},{TAILLE},&H00F1ECE8,&H00F1ECE8,&HFF000000,&HFF000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: Titre,{police},46,&H00F1ECE8,&H00F1ECE8,&HFF000000,&H38100C0A,1,0,0,0,100,100,0,0,4,16,0,1,56,56,56,1
Style: Ralenti,{police},40,&H00F1ECE8,&H00F1ECE8,&HFF000000,&H38100C0A,1,0,0,0,100,100,0,0,4,12,0,9,52,52,52,1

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
        if not b["titre"].strip():
            continue
        note = "   ".join(x for x in (_txt(b.get("note") or ""), _rythme(b.get("rythme"))) if x)
        ajout("Titre", a, min(a + DUREE_TITRE_S, limite), r"{\fad(250,400)}" + _txt(b["titre"])
              + (r"\N{\b0\fs32}" + _temps_colores(note) if note else ""))

    for r in m.ralentis:
        a, b = max(r.debut_s, debut) - debut, min(r.fin_s, fin) - debut
        ajout("Ralenti", a, b, "×" + f"{r.facteur:g}".replace(".", ","))

    # Données : chaque échantillon vaut jusqu'au suivant. Un élément n'est redessiné que s'il change.
    def plages(valeur: Callable[[dict], object]):
        """(début, fin, valeur) : les plages où la valeur affichée reste la même."""
        courante, depuis = None, 0.0
        for d in m.donnees:
            t, v = d["t"] - debut, valeur(d)
            if t <= 0:
                courante = v
            elif v != courante:
                yield depuis, min(t, duree), courante
                courante, depuis = v, t
        yield depuis, duree, courante

    def haut(d):
        return MARGE + (LIGNE if _tour(d, tours_total) else 0)

    for a, b, tour in plages(lambda d: _tour(d, tours_total)):
        if tour:
            ajout("Classement", a, b, _rectangle(MARGE, LIGNE))
            ajout("Classement", a, b, _cellule(X_PLACE, MARGE, 4, tour, True), couche=2)
    for a, b, cadre in plages(lambda d: (haut(d), len(_lignes(d)))):
        if cadre and cadre[1]:
            ajout("Classement", a, b, _rectangle(cadre[0], cadre[1] * LIGNE))
    for i in range(3):
        for a, b, ligne in plages(lambda d, i=i: (haut(d), _lignes(d)[i]) if i < len(_lignes(d)) else None):
            if ligne:
                y, (place, nom, ecart, moi) = ligne[0] + i * LIGNE, ligne[1]
                for x, cote, texte in ((X_PLACE, 4, place), (X_NOM, 4, nom), (X_ECART, 6, ecart)):
                    ajout("Classement", a, b, texte and _cellule(x, y, cote, texte, moi), couche=2)

    # Ma ligne sur fond vert ou rouge quand ma place change, jusqu'au changement suivant au plus.
    places = [(a, b, p) for a, b, p in plages(lambda d: d.get("position")) if p is not None]
    for (_, _, avant), (a, b, apres) in zip(places, places[1:]):
        if apres == avant:   # place inconnue un instant, puis la même
            continue
        fin_flash = min(a + DUREE_FLASH_POSITION_S, b)
        for c, e, moi in plages(lambda d: next((haut(d) + i * LIGNE for i, x in enumerate(_lignes(d)) if x[3]), None)):
            if moi is not None and min(e, fin_flash) > max(c, a):
                ajout("Classement", max(c, a), min(e, fin_flash),
                      _rectangle(moi, LIGNE, rf"\1c{GAIN if apres < avant else PERTE}\1a&H60&"), couche=1)

    return entete + "\n".join(ev) + "\n"
