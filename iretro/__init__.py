"""Outil de rétrospectives de course iRacing."""
import sys


def _console_tolerante() -> None:
    """Sorties texte qui ne plantent jamais sur un caractère.

    Sous Windows, quand la sortie d'un module (python -m iretro.xxx) est
    redirigée vers un fichier ou un tube, Python écrit dans l'encodage de la
    console (cp1252) : « → », « ≤ » ou le nom d'un pilote en alphabet non
    latin y lèvent UnicodeEncodeError et arrêtent le programme. Dans ce cas,
    on passe la sortie en UTF-8 (ce qu'attend déjà le lot du soir) et on
    remplace ce qui resterait impossible à écrire. Une vraie console n'est pas
    touchée : Python y écrit déjà en UTF-8. Ne pas se fier à isatty() : NUL, la
    sortie du lot lancé par l'appli, répond oui sous Windows et reste en cp1252.
    Fait ici, une fois, pour couvrir tous les points d'entrée, présents et futurs."""
    for nom in ("stdout", "stderr"):
        flux = getattr(sys, nom, None)
        reconfigure = getattr(flux, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            if (flux.encoding or "").lower().replace("-", "") == "utf8":
                continue
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):  # flux fermé ou déjà utilisé de façon incompatible : on laisse tel quel
            pass


_console_tolerante()
