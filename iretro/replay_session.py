"""Un replay ouvert dans iRacing le temps d'un travail, sans rien prendre à Quentin.

Le jeu s'ouvre sur l'écran virtuel et joue sur la sortie audio virtuelle. À la fin, même après une erreur, il est refermé et tout est
remis comme avant ; ce qui était déjà ouvert le reste. Commun au filmage d'une course (retro.py) et à la lecture d'un autre pilote
(seen_laps).
"""
from __future__ import annotations

from .fermeture import SIM_EXE
from .iracing import display_mode


class ReplaySession:
    """`open`, puis `close` quoi qu'il arrive."""

    def __init__(self, say=print):
        from .fermeture import instantane
        self._say = say
        self._before = instantane()         # ce qui était déjà ouvert ne sera jamais fermé
        self._changed = False               # des réglages d'iRacing sont à remettre
        self.ir = None                      # connexion au simulateur
        self.sound = None                   # sortie audio virtuelle où il joue
        self.screen = None                  # écran virtuel où il s'est ouvert

    def open(self, replay, screen: str = "auto", prepare=None):
        """La connexion au simulateur, replay chargé ; None s'il ne s'ouvre pas. SystemExit, avec son code, s'il manque l'écran virtuel ou
        si rien ne prouve que le jeu s'ouvre à l'écran. `screen` : voir `ecran_capture.preparer`. `prepare` : appelé juste avant de
        lancer iRacing, jamais s'il est déjà ouvert ; un réglage mis de côté là (`ecran_capture.mettre_de_cote`) est remis avec
        les autres."""
        from .ecran_capture import CODE_SANS_ECRAN, EcranVirtuelAbsent, choisir_ecran, lister_ecrans, preparer
        from .launch_replay import open_replay, process_running
        try:
            self._changed = preparer(screen, sim_deja_ouvert=process_running(SIM_EXE), say=self._say)
        except EcranVirtuelAbsent as e:
            self._say(str(e))
            raise SystemExit(CODE_SANS_ECRAN) from e
        from .son_capture import preparer as preparer_son
        self.sound = preparer_son(process_running(SIM_EXE), say=self._say)
        # Écran virtuel en service : l'application iRacing y est tenue aussi.
        self.screen = choisir_ecran(lister_ecrans()) if self._changed and screen != "principal" else None
        if prepare is not None and not process_running(SIM_EXE):      # ouvert, Quentin est peut-être en course
            self._changed = True
            prepare()
        try:
            self.ir = open_replay(replay, say=self._say, ecran=self.screen)
        except display_mode.NotOnMonitor as e:
            self._say(str(e))
            raise SystemExit(display_mode.CODE_NOT_ON_MONITOR) from e
        return self.ir

    def fill_screen(self) -> None:
        """Avant de filmer : l'image du jeu à la taille de l'écran virtuel."""
        if self.screen is not None:
            from .fenetre_sim import remplir
            remplir(self.screen, say=self._say)

    def close(self, keep_open: bool = False) -> None:
        """Referme iRacing et remet tout. `keep_open` : le jeu reste ouvert ; la copie de ses réglages est gardée, et remise au
        prochain lancement de la chaîne."""
        # Application iRacing remise à sa place d'origine (réduite) une fois le simulateur
        # fermé et juste avant de la fermer : elle enregistre la position que Quentin lui connaît.
        from .fenetres_ui import liberer, remettre_appli, rouvrir

        def before_app(**k):
            if display_mode.pending():         # choix écran ou casque VR pas encore rendu : il se règle dans l'appli
                rouvrir()
                display_mode.try_restore(say=self._say)
            liberer(**k)
        if self.sound and not keep_open:
            from .fermeture import mettre_en_pause
            from .son_capture import lacher
            mettre_en_pause(self.ir)     # rendu aux enceintes, il ne doit plus rien jouer
            lacher(say=self._say)        # simulateur rendu à la sortie par défaut avant sa fermeture
        if not keep_open:
            from .fermeture import fermer_iracing
            fermer_iracing(self._before, self.ir, say=self._say, avant_appli=before_app)
        else:
            before_app(attente_s=0)
        remettre_appli(say=self._say)    # appli fermée : sa position d'origine dans config.json
        # iRacing réécrit ses ini en se fermant : on remet ceux de Quentin après.
        if self._changed and not keep_open:
            from .ecran_capture import restaurer
            restaurer(say=self._say)
        # Note du réglage audio effacée ; simulateur laissé ouvert : il est rendu à la sortie
        # par défaut tout de suite, le son de la suite irait aux enceintes.
        if self.sound:
            from .son_capture import restaurer as restaurer_son
            restaurer_son(say=self._say)
