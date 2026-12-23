"""L'overlay incrusté dans la rétrospective, en sous-titres ASS."""
from __future__ import annotations

import re

from .plan import Moment

# Coordonnées de l'overlay exprimées pour une hauteur de 1080 ; la largeur
# suit le ratio de la vidéo pour que libass ne déforme pas le texte.
ASS_H = 1080
DUREE_TITRE_S = 4.0
DUREE_FLASH_POSITION_S = 1.5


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
    # BorderStyle 4 : un seul fond par encadré (BackColour), sans les recouvrements plus foncés
    # qu'un fond par morceau de texte laisse entre « P4 » et « Tour 5/7 » ou entre deux lignes.
    entete = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {round(ASS_H * ratio)}
PlayResY: {ASS_H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Position,{police},40,&H00FFFFFF,&H00FFFFFF,&HFF000000,&H64000000,0,0,0,0,100,100,0,0,4,14,0,1,60,60,60,1
Style: Ecarts,{police},32,&H00FFFFFF,&H00FFFFFF,&HFF000000,&H64000000,0,0,0,0,100,100,0,0,4,10,0,1,60,60,165,1
Style: Titre,{police},54,&H00FFFFFF,&H00FFFFFF,&HFF000000,&H50101010,1,0,0,0,100,100,0,0,4,16,0,7,60,60,50,1
Style: Note,{police},34,&H00FFFFFF,&H00FFFFFF,&HFF000000,&H64000000,0,1,0,0,100,100,0,0,4,10,0,7,60,500,140,1
Style: Ralenti,{police},40,&H0000D7FF,&H0000D7FF,&HFF000000,&H64000000,1,0,0,0,100,100,0,0,4,12,0,9,60,60,50,1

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
            ajout("Note", a + 0.3, min(a + DUREE_TITRE_S, limite),   # s'efface avec son titre
                  r"{\fad(250,400)}" + _temps_perdu_en_rouge(_txt(b["note"])))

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
        couleur = r"\4c&H0000B050&" if gain else r"\4c&H003030D0&"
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
