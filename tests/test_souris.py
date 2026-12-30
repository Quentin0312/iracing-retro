"""Souris tenue sur les vrais écrans pendant le filmage : rectangles testés sans Windows."""
import pytest

from iretro import souris
from iretro.ecran_capture import Ecran
from iretro.iracing.mode_selector import wait

PRINCIPAL = Ecran(0, 0, 1280, 1024, True)
GAUCHE = Ecran(-1920, -56, 1920, 1080, False)
VIRTUEL = Ecran(1280, 0, 1920, 1080, False, virtuel=True)
ZONE = (0, 0, 1280, 1024)


def test_zone_des_vrais_ecrans():
    assert souris.zone_des_vrais_ecrans([PRINCIPAL, VIRTUEL]) == ZONE
    assert souris.zone_des_vrais_ecrans([GAUCHE, PRINCIPAL, VIRTUEL]) == (-1920, -56, 1280, 1024)
    assert souris.zone_des_vrais_ecrans([PRINCIPAL, GAUCHE]) is None            # rien à éviter
    droite = Ecran(3200, 0, 1920, 1080, False)
    assert souris.zone_des_vrais_ecrans([PRINCIPAL, VIRTUEL, droite]) is None   # virtuel entre deux vrais


def test_rectangle_repose_seulement_s_il_deborde():
    assert souris.a_poser((0, 0, 3200, 1080), ZONE) == ZONE                     # Windows l'a oublié
    assert souris.a_poser(ZONE, ZONE) is None
    assert souris.a_poser((100, 100, 900, 700), ZONE) is None                   # un jeu tient la souris chez lui
    assert souris.a_poser((1000, 0, 2000, 500), ZONE) == (1000, 0, 1280, 500)
    assert souris.a_poser((1280, 0, 3200, 1080), ZONE) == ZONE                  # tenue sur l'écran virtuel


def test_ecran_branche_pendant_le_filmage(monkeypatch):
    """Le rectangle suit les écrans : jamais un vrai écran interdit à la souris."""
    bureau = (-1920, -56, 3200, 1080)
    w = {"zone": bureau}
    monkeypatch.setattr(souris, "lire_zone", lambda: w["zone"])
    monkeypatch.setattr(souris, "poser_zone", lambda z: w.update(zone=z or bureau))
    monkeypatch.setattr(souris, "RELIRE_S", 0.0)
    ecrans = [PRINCIPAL, VIRTUEL]
    garde = souris._Garde(ZONE, lambda: ecrans)
    garde.tour()
    assert w["zone"] == ZONE
    ecrans = [GAUCHE, PRINCIPAL, VIRTUEL]
    garde.tour()
    assert w["zone"] == (-1920, -56, 1280, 1024)
    ecrans = [PRINCIPAL, VIRTUEL, Ecran(3200, 0, 1920, 1080, False)]            # plus de rectangle possible : libre
    garde.tour()
    assert w["zone"] == bureau and garde.posee is None


@pytest.mark.windows
def test_vraie_souris():
    """La moitié droite du vrai écran joue l'écran virtuel : la souris n'y va plus, puis y retourne. Une autre fenêtre qui
    passe devant fait oublier le rectangle à Windows, le temps que la garde le repose : chaque état est attendu."""
    _, wintypes, user32 = souris._api()
    g, h, d, b = souris.lire_zone()
    if user32.GetCursorPos(souris._api()[0].byref(wintypes.POINT())) == 0:
        pytest.skip("pas de bureau interactif")
    m = (g + d) // 2
    vrai, faux = Ecran(g, h, m - g, b - h, True), Ecran(m, h, d - m, b - h, False, virtuel=True)
    if souris.essai(faux):
        pytest.skip("la souris ne bouge pas sur cette machine")
    assert souris.garder([vrai, faux])
    try:
        assert wait(lambda: souris.essai(faux), 10)
        souris.poser_zone(None)                    # Windows l'oublie : reposé
        assert wait(lambda: souris.lire_zone() == (g, h, m, b), 10)
    finally:
        souris.liberer()
    assert wait(lambda: souris.lire_zone() == (g, h, d, b), 10)
