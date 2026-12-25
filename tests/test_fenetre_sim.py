"""Fenêtre du simulateur remise à la taille de l'écran où l'on filme."""
import pytest

from iretro import fenetre_sim
from iretro.ecran_capture import Ecran


def test_sans_ecran_virtuel_rien():
    assert not fenetre_sim.remplir(None, say=pytest.fail)


def test_fenetre_impossible_a_placer_n_empeche_pas_de_filmer(monkeypatch):
    def refus(h, zone):
        raise OSError("refusé")

    dits = []
    monkeypatch.setattr(fenetre_sim.sys, "platform", "win32")
    monkeypatch.setattr(fenetre_sim, "trouver", lambda classe: None)
    assert not fenetre_sim.remplir(Ecran(1280, 0, 1920, 1080, False), say=dits.append)
    monkeypatch.setattr(fenetre_sim, "trouver", lambda classe: 1)
    monkeypatch.setattr(fenetre_sim, "image", lambda h: (1280, 23, 1920, 1009))
    monkeypatch.setattr(fenetre_sim, "placer", refus)
    assert not fenetre_sim.remplir(Ecran(1280, 0, 1920, 1080, False), say=dits.append)
    assert "introuvable" in dits[0] and "refusé" in dits[1]
    monkeypatch.setattr(fenetre_sim, "image", lambda h: (1280, 0, 1920, 1080))
    assert fenetre_sim.remplir(Ecran(1280, 0, 1920, 1080, False), say=pytest.fail)      # déjà bonne : rien à dire


@pytest.mark.windows
def test_vraie_fenetre_agrandie():
    """Une fenêtre agrandie avec sa barre de titre, comme le simulateur du 24/12 : son image couvre ensuite la zone."""
    import tkinter
    try:
        racine = tkinter.Tk(className="IretroEssai")
    except tkinter.TclError:
        pytest.skip("pas de bureau interactif")
    try:
        racine.maxsize(10000, 10000)        # Tk borne de lui-même ses fenêtres à la zone de travail, pas le simulateur
        racine.state("zoomed")
        racine.update()
        h = int(racine.wm_frame(), 16)
        largeur, hauteur = racine.winfo_screenwidth(), racine.winfo_screenheight()
        zone = (0, 0, largeur, hauteur)
        assert fenetre_sim.image(h)[3] < hauteur                    # barre de titre : trop courte
        fenetre_sim.placer(h, zone)
        racine.update()
        assert fenetre_sim.image(h) == zone
        assert racine.state() == "normal"
    finally:
        racine.destroy()
