"""Lecture et modification ciblée des fichiers ini d'iRacing (app.ini…).

Seul module qui modifie les ini : iretro.ecran_capture (affichage) passe par lui.

On ne touche qu'aux clés demandées : ordre, commentaires et fins de ligne du
reste du fichier sont gardés à l'identique.
"""
from __future__ import annotations


def _est_section(brut: str) -> bool:
    return brut.startswith("[") and brut.endswith("]")


def _cle(brut: str) -> str | None:
    if "=" not in brut or brut.startswith(";"):
        return None
    return brut.split("=", 1)[0].strip()


def lire_section(texte: str, section: str) -> dict[str, str]:
    """Les valeurs de la section, sans leur commentaire ; {} si elle est absente."""
    valeurs, dans = {}, False
    for ligne in texte.splitlines():
        brut = ligne.strip()
        if _est_section(brut):
            if dans:
                break
            dans = brut[1:-1].strip().lower() == section.lower()
        elif dans and (k := _cle(brut)) is not None:
            valeurs[k] = brut.split("=", 1)[1].split(";", 1)[0].strip()
    return valeurs


def modifier_ini(texte: str, section: str, valeurs: dict[str, str | None]) -> str:
    """Remplace les valeurs `cle=...` de la section en gardant le commentaire de la
    ligne. Une valeur None retire la ligne. Les clés absentes sont ajoutées à la fin
    de la section ; la section est créée si besoin."""
    nl = "\r\n" if "\r\n" in texte else "\n"
    lignes = texte.splitlines()
    restantes = dict(valeurs)
    dans, fin_section, a_retirer = False, None, []
    for i, ligne in enumerate(lignes):
        brut = ligne.strip()
        if _est_section(brut):
            if dans:
                break
            dans = brut[1:-1].strip().lower() == section.lower()
            fin_section = i + 1 if dans else fin_section
            continue
        if not dans:
            continue
        if brut:
            fin_section = i + 1
        k = _cle(brut)
        if k is None or k not in restantes:
            continue
        v = restantes.pop(k)
        if v is None:
            a_retirer.append(i)
            continue
        debut, apres = ligne.split("=", 1)
        commentaire = ""
        if ";" in apres:
            # « valeur<espaces><tabulations>; commentaire » : on garde la largeur du champ
            # (même alignement, et fichier identique octet pour octet si on remet la valeur)
            champ, commentaire = apres[:apres.index(";")], apres[apres.index(";"):]
            sans_tab = champ.rstrip("\t")
            largeur = len(sans_tab)
            v = v.ljust(largeur) if len(v) < largeur else (v + " " if sans_tab != sans_tab.rstrip() else v)
            commentaire = champ[len(sans_tab):] + commentaire
        lignes[i] = f"{debut}={v}{commentaire}"
    for i in reversed(a_retirer):
        del lignes[i]
        if fin_section and i < fin_section:
            fin_section -= 1
    ajout = [f"{k}={v}" for k, v in restantes.items() if v is not None]
    if ajout:
        if fin_section is None:
            if lignes and lignes[-1].strip():
                lignes.append("")
            lignes += [f"[{section}]", *ajout]
        else:
            lignes[fin_section:fin_section] = ajout
    return nl.join(lignes) + (nl if texte.endswith(("\n", "\r")) or not texte else "")
