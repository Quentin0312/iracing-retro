"""État de départ du simulateur pour le filmage, quoi que Quentin ait choisi pour jouer.

Le filmage ouvre le même iRacing que celui des courses : il hérite de tous les réglages du jeu. Ceux qui
l'empêcheraient de filmer sont listés ici, un par fonction, et ramenés à une valeur connue le temps du traitement.
`ecran_capture` les écrit avec les siens, après une copie des ini, et remet la copie une fois iRacing fermé, même
après un arrêt brutal.

Une clé n'est changée que si elle existe et gêne : un réglage déjà bon n'est pas touché, une clé qu'iRacing ne
connaît pas (ou plus) n'est jamais ajoutée.

- Sortie audio choisie dans le jeu (app.ini, [Audio]) : Windows ne déplace vers la sortie virtuelle
  (`routage_audio`) que le son joué sur « la sortie par défaut ». Un appareil choisi par son nom l'ignorerait.
- Lecture des données du jeu (app.ini, irsdkEnableMem) : coupée, le replay ne se pilote pas.
- Capture vidéo d'iRacing (app.ini, [Video]) : autre format que le mp4, micro mêlé au son.
- Triple écran (ini d'affichage, NumMonitors) : l'image de l'écran virtuel serait coupée en trois vues.
"""
from __future__ import annotations

from collections.abc import Callable

from .ini_iracing import lire_section

SORTIE_PAR_DEFAUT = "System Default"      # le nom qu'iRacing écrit lui-même pour la sortie par défaut de Windows
Reglages = list[tuple[str, dict[str, str], str]]      # (section, {clé: valeur}, ce qui est mis de côté)


def guid(sortie_id: str | None) -> str | None:
    """{0.0.0.00000000}.{GUID} -> {GUID}, comme iRacing note une sortie audio."""
    return sortie_id.rsplit(".", 1)[-1].upper() if sortie_id else None


def app(texte: str, sortie_par_defaut: Callable[[], str | None]) -> Reglages:
    """Pour app.ini. sortie_par_defaut() : l'id Windows de cette sortie, demandé seulement s'il sert."""
    voulus: Reglages = []
    audio = lire_section(texte, "Audio")
    nom = audio.get("devSpeakerName", SORTIE_PAR_DEFAUT)
    if nom != SORTIE_PAR_DEFAUT or audio.get("devSpeakerDefault", "1") != "1":
        valeurs = {"devSpeakerName": SORTIE_PAR_DEFAUT, "devSpeakerDefault": "1"}
        if "devSpeakerId" in audio and (defaut := guid(sortie_par_defaut())):
            valeurs["devSpeakerId"] = defaut
        voulus.append(("Audio", {k: v for k, v in valeurs.items() if k in audio}, f"sortie audio « {nom} »"))
    if lire_section(texte, "Misc").get("irsdkEnableMem") == "0":
        voulus.append(("Misc", {"irsdkEnableMem": "1"}, "lecture des données du jeu coupée"))
    video = lire_section(texte, "Video")
    for cle, quoi in (("videoFileFrmt", "format de vidéo"), ("videoCaptureMic", "micro dans la vidéo")):
        if video.get(cle, "0") != "0":
            voulus.append(("Video", {cle: "0"}, quoi))
    return voulus


def affichage(texte: str) -> Reglages:
    """Pour un ini d'affichage, quand iRacing s'ouvre sur l'écran virtuel."""
    if lire_section(texte, "MonitorSetup").get("NumMonitors", "1") != "1":
        return [("MonitorSetup", {"NumMonitors": "1"}, "triple écran")]
    return []
