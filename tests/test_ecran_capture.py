import pytest

from iretro import ecran_capture as ec
from iretro.ecran_capture import Ecran

PRINCIPAL = Ecran(0, 0, 1280, 1024, True, r"\\.\DISPLAY1")
VIRTUEL = Ecran(1280, 0, 1920, 1080, False, r"\\.\DISPLAY17")

RENDERER = (
    "[Display]\r\n"
    "fullScreen=1                 ; 1=fullscreen\r\n"
    "fullScreenWidth=1280\r\n"
    "windowedXPos=0\r\n"
    "windowedYPos=0\r\n"
    "windowedWidth=1264\r\n"
    "windowedHeight=985\r\n"
    "border=1\r\n"
    "\r\n"
    "[MonitorSetup]\r\n"
    "NumMonitors=1\r\n"
)


def test_choix_de_l_ecran_virtuel():
    assert ec.choisir_ecran([PRINCIPAL, VIRTUEL]) == VIRTUEL
    assert ec.choisir_ecran([PRINCIPAL]) is None                                  # rien à changer
    assert ec.choisir_ecran([Ecran(0, 0, 1920, 1080, True)]) is None              # le principal ne compte pas
    assert ec.choisir_ecran([PRINCIPAL, Ecran(1280, 0, 1280, 1024, False)]) is None  # pas 16/9
    grand = Ecran(3200, 0, 2560, 1440, False)
    assert ec.choisir_ecran([PRINCIPAL, VIRTUEL, grand]) == grand


def test_modification_ini_garde_le_reste():
    section, valeurs = ec.reglages(VIRTUEL)[ec.RENDERER_INI]
    out = ec.modifier_ini(RENDERER, section, valeurs)
    assert "fullScreen=0                 ; 1=fullscreen\r\n" in out
    assert "windowedXPos=1280\r\n" in out and "windowedWidth=1920\r\n" in out
    assert "border=0\r\n" in out
    assert "fullScreenWidth=1280\r\n" in out                      # non concerné : inchangé
    assert "windowedMaximized=0\r\nwindowedXPos" not in out
    # clé absente ajoutée dans la bonne section, avant [MonitorSetup]
    assert out.index("windowedMaximized=0") < out.index("[MonitorSetup]")
    assert out.endswith("NumMonitors=1\r\n")
    assert "\n" not in out.replace("\r\n", "")


def test_section_absente_creee():
    out = ec.modifier_ini("[Other]\nx=1\n", "Video", {"videoFramerate": "0"})
    assert out == "[Other]\nx=1\n\n[Video]\nvideoFramerate=0\n"


def test_reglages_capture():
    _, video = ec.reglages(VIRTUEL)[ec.APP_INI]
    assert video == {"vidCaptureEnable": "1", "videoFramerate": "0", "videoImgSize": "1"}           # 60 i/s par défaut
    _, video = ec.reglages(VIRTUEL, images_par_s=30)[ec.APP_INI]
    assert video["videoFramerate"] == "1"
    _, video = ec.reglages(Ecran(1280, 0, 2560, 1440, False))[ec.APP_INI]
    assert "videoImgSize" not in video                             # taille inconnue : on n'y touche pas


def test_appliquer_puis_restaurer(tmp_path, monkeypatch):
    monkeypatch.setattr(ec, "DATA_DIR", tmp_path / "retro")
    ir = tmp_path / "iRacing"
    ir.mkdir()
    (ir / ec.RENDERER_INI).write_bytes(RENDERER.encode())
    app = "[Video]\r\nvidCaptureEnable=1\r\nvideoFramerate=1\r\nvideoImgSize=2\r\n"
    (ir / ec.APP_INI).write_bytes(app.encode())
    assert ec.appliquer(VIRTUEL, ir, say=lambda m: None)
    assert b"windowedXPos=1280" in (ir / ec.RENDERER_INI).read_bytes()
    assert b"videoImgSize=1" in (ir / ec.APP_INI).read_bytes()
    # iRacing réécrit ses ini en se fermant
    (ir / ec.RENDERER_INI).write_bytes(b"[Display]\r\nfullScreen=0\r\n")
    assert ec.restaurer(ir, say=lambda m: None)
    assert (ir / ec.RENDERER_INI).read_bytes() == RENDERER.encode()
    assert (ir / ec.APP_INI).read_bytes() == app.encode()
    assert not ec.restaurer(ir, say=lambda m: None)                # plus de copie : rien à faire


def test_traitement_interrompu_repart_de_l_origine(tmp_path, monkeypatch):
    monkeypatch.setattr(ec, "DATA_DIR", tmp_path / "retro")
    ir = tmp_path / "iRacing"
    ir.mkdir()
    (ir / ec.RENDERER_INI).write_bytes(RENDERER.encode())
    (ir / ec.APP_INI).write_bytes(b"[Video]\r\nvideoFramerate=1\r\n")
    ec.appliquer(VIRTUEL, ir, say=lambda m: None)
    ec.appliquer(VIRTUEL, ir, say=lambda m: None)                   # sans restaurer entre les deux
    ec.restaurer(ir, say=lambda m: None)
    assert (ir / ec.RENDERER_INI).read_bytes() == RENDERER.encode()  # la copie n'est pas écrasée


def iracing(tmp_path, monkeypatch, app, ecrans):
    monkeypatch.setattr(ec, "DATA_DIR", tmp_path / "retro")
    monkeypatch.setattr(ec, "lister_ecrans", lambda: ecrans)
    ir = tmp_path / "iRacing"
    ir.mkdir()
    (ir / ec.RENDERER_INI).write_bytes(RENDERER.encode())
    (ir / ec.APP_INI).write_bytes(app)
    origine = ec.appliquer
    monkeypatch.setattr(ec, "appliquer", lambda ecran, say=print: origine(ecran, ir, say))
    return ir


COUPEE = b"[Video]\r\nvidCaptureEnable=0   \t; Set to 0 to disable\r\nvideoFramerate=1\r\n"


@pytest.mark.parametrize("mode, ecrans", [("auto", [PRINCIPAL, VIRTUEL]), ("auto", [PRINCIPAL]), ("principal", [PRINCIPAL, VIRTUEL])])
def test_capture_video_activee_puis_remise(tmp_path, monkeypatch, mode, ecrans):
    ir = iracing(tmp_path, monkeypatch, COUPEE, ecrans)
    assert ec.preparer(mode, say=lambda m: None)
    assert b"vidCaptureEnable=1   \t; Set to 0 to disable\r\n" in (ir / ec.APP_INI).read_bytes()
    virtuel = mode == "auto" and VIRTUEL in ecrans
    assert ((ir / ec.RENDERER_INI).read_bytes() != RENDERER.encode()) == virtuel     # affichage : seulement en écran virtuel
    assert ec.restaurer(ir, say=lambda m: None)
    assert (ir / ec.APP_INI).read_bytes() == COUPEE and (ir / ec.RENDERER_INI).read_bytes() == RENDERER.encode()


def test_rien_a_changer_sans_ecran_virtuel_si_la_capture_est_deja_active(tmp_path, monkeypatch):
    active = COUPEE.replace(b"Enable=0", b"Enable=1")
    ir = iracing(tmp_path, monkeypatch, active, [PRINCIPAL])
    assert not ec.preparer("auto", say=lambda m: None)
    assert (ir / ec.APP_INI).read_bytes() == active and not ec.restaurer(ir, say=lambda m: None)


def test_simulateur_deja_ouvert_rien_ne_change(monkeypatch):
    monkeypatch.setattr(ec, "appliquer", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    assert not ec.preparer("auto", sim_deja_ouvert=True, say=lambda m: None)
