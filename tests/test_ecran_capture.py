import ctypes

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


# ---------------------------------------------------------------- écran virtuel présent seulement pendant le filmage
NOM = VIRTUEL.nom
MODES = [(1920, 1080, 60)]


class Windows:
    """Un faux Windows : un écran principal, et un écran virtuel rattaché ou non."""

    def __init__(self):
        self.modes, self.ecran, self.refus, self.filets, self.gardiens = MODES, None, False, set(), []
        self.pilote, self.simulateur, self.lent = True, False, None

    def ecrans(self):
        return [PRINCIPAL] + ([self.ecran] if self.ecran and self.ecran is not self.lent else [])

    def changer(self, nom, mode, x=0, y=0):
        assert nom == NOM                       # jamais un vrai écran
        if self.refus or (mode[0] and mode not in self.modes):
            return False
        self.ecran = Ecran(x, y, mode[0], mode[1], False, nom, True) if mode[0] else None
        return True

    def runonce(self, nom, module, args, actif):
        (self.filets.add if actif else self.filets.discard)(nom)


@pytest.fixture(autouse=True)
def rien_de_vrai(tmp_path, monkeypatch):
    """Aucun test ne touche aux écrans, au registre ni aux processus du PC."""
    w = Windows()
    w.pilote = False
    monkeypatch.setattr(ec, "DATA_DIR", tmp_path / "retro")
    monkeypatch.setattr(ec, "_attendre", lambda condition: condition())
    monkeypatch.setattr(ec, "lister_virtuels", lambda: [NOM] if w.pilote else [])
    monkeypatch.setattr(ec, "lister_modes", lambda nom: w.modes)
    monkeypatch.setattr(ec, "lister_ecrans", w.ecrans)
    monkeypatch.setattr(ec, "changer_mode", w.changer)
    monkeypatch.setattr(ec, "runonce", w.runonce)
    monkeypatch.setattr(ec, "simulateur_ouvert", lambda: w.simulateur)
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    monkeypatch.setattr(ec, "lancer_gardien", lambda module, args, say: w.gardiens.append((module, args)))
    return w


@pytest.fixture()
def windows(rien_de_vrai):
    rien_de_vrai.pilote = True
    return rien_de_vrai


def preparer(tmp_path, monkeypatch, windows):
    ir = tmp_path / "iRacing"
    if not ir.exists():
        iracing(tmp_path, monkeypatch, COUPEE, [])
        monkeypatch.setattr(ec, "lister_ecrans", windows.ecrans)
        origine = ec._remettre_ini
        monkeypatch.setattr(ec, "_remettre_ini", lambda _dossier, say=print: origine(ir, say))
    messages = []
    return ir, ec.preparer("auto", say=messages.append), " ".join(messages)


def test_structure_de_windows():
    assert ctypes.sizeof(ec.DEVMODEW) == 220 and ec.DEVMODEW.dmPelsWidth.offset == 172


def test_choix_du_mode():
    assert ec.choisir_mode([(1280, 720, 60), (1920, 1080, 144), (1920, 1080, 60), (2560, 1440, 60)]) == (1920, 1080, 60)
    assert ec.choisir_mode([(1920, 1080, 30), (3840, 2160, 60)]) == (1920, 1080, 30)
    assert ec.choisir_mode([(2560, 1440, 60)]) == (2560, 1440, 60)  # faute de 1080p
    assert ec.choisir_mode([(1440, 1080, 60)]) is None              # pas du 16/9


def test_l_ecran_apparait_pour_filmer_puis_disparait(tmp_path, monkeypatch, windows):
    ir, change, _ = preparer(tmp_path, monkeypatch, windows)
    assert change and (windows.ecran.largeur, windows.ecran.hauteur) == (1920, 1080) and windows.ecran.x == PRINCIPAL.largeur
    rendu, app = (ir / ec.RENDERER_INI).read_text(), (ir / ec.APP_INI).read_text()
    assert "windowedWidth=1920" in rendu and "windowedXPos=1280" in rendu and "videoImgSize=1" in app
    assert windows.filets == {ec.RUNONCE_ECRAN} and windows.gardiens == [("ecran_capture", ["--gardien"])]
    assert ec.restaurer(say=lambda m: None)
    assert windows.ecran is None and windows.filets == set() and (ir / ec.APP_INI).read_bytes() == COUPEE
    assert not ec.restaurer(say=lambda m: None)


def test_ecran_reste_en_permanence_d_avant_est_repris_puis_retire(tmp_path, monkeypatch, windows):
    windows.ecran = Ecran(1280, 0, 1920, 1080, False, NOM, True)
    assert preparer(tmp_path, monkeypatch, windows)[1]
    ec.restaurer(say=lambda m: None)
    assert windows.ecran is None


def test_ecran_qui_ne_vient_pas_rien_ne_s_ouvre_sur_l_ecran_principal(tmp_path, monkeypatch, windows):
    windows.refus = True
    with pytest.raises(ec.EcranVirtuelAbsent):
        preparer(tmp_path, monkeypatch, windows)
    assert (tmp_path / "iRacing" / ec.APP_INI).read_bytes() == COUPEE and windows.filets == set()


def test_ecran_impossible_a_retirer_le_filet_reste(tmp_path, monkeypatch, windows):
    preparer(tmp_path, monkeypatch, windows)
    windows.refus = True
    ec.restaurer(say=lambda m: None)
    assert windows.ecran and windows.filets == {ec.RUNONCE_ECRAN}
    windows.refus = False
    ec.restaurer(say=lambda m: None)
    assert windows.ecran is None and windows.filets == set()


def mort(monkeypatch):
    """La chaîne qui a pris l'écran est morte ; on est maintenant un autre processus."""
    monkeypatch.setattr(ec, "pid_vivant", lambda pid: False)
    monkeypatch.setattr(ec.os, "getpid", lambda: 1)


@pytest.mark.parametrize("pid", [None, 4321])
def test_chaine_tuee_le_filet_attend_le_simulateur_puis_remet_tout(tmp_path, monkeypatch, windows, pid):
    monkeypatch.setattr(ec.os, "getpid", lambda: 4321)
    ir, _, _ = preparer(tmp_path, monkeypatch, windows)
    mort(monkeypatch)
    vus = [True, True]

    def simulateur():
        assert windows.ecran                    # jamais retiré sous un simulateur ouvert
        return bool(vus) and vus.pop(0)
    monkeypatch.setattr(ec, "simulateur_ouvert", simulateur)
    ec._attendre_puis_remettre(pid)
    assert vus == [] and windows.ecran is None and (ir / ec.APP_INI).read_bytes() == COUPEE and windows.filets == set()


def test_simulateur_reste_ouvert_rien_ne_bouge_et_un_gardien_prend_la_suite(tmp_path, monkeypatch, windows):
    ir, _, _ = preparer(tmp_path, monkeypatch, windows)
    mort(monkeypatch)
    windows.simulateur = True
    assert not ec.restaurer(say=lambda m: None)
    assert windows.ecran and (ir / ec.APP_INI).read_bytes() != COUPEE and windows.filets and len(windows.gardiens) == 2
    windows.simulateur = False
    ec._attendre_puis_remettre(pid=1)
    assert windows.ecran is None and (ir / ec.APP_INI).read_bytes() == COUPEE


def test_ini_verrouille_l_ecran_part_quand_meme_et_le_gardien_reessaie(tmp_path, monkeypatch, windows):
    ir, _, _ = preparer(tmp_path, monkeypatch, windows)
    vraie, essais = ec.shutil.copy2, []

    def verrouille(src, dst):
        essais.append(dst)
        if len(essais) < 3:
            raise PermissionError("verrouillé")
        return vraie(src, dst)
    monkeypatch.setattr(ec.shutil, "copy2", verrouille)
    ec.restaurer(say=lambda m: None)
    assert windows.ecran is None and windows.filets == {ec.RUNONCE_ECRAN}
    mort(monkeypatch)
    ec._attendre_puis_remettre()
    assert (ir / ec.APP_INI).read_bytes() == COUPEE and windows.filets == set()


def test_ecran_lent_a_venir_est_retire_quand_meme(tmp_path, monkeypatch, windows):
    changer = windows.changer

    def lent(nom, mode, x=0, y=0):
        changer(nom, mode, x, y)
        windows.lent = windows.ecran            # accepté, mais pas encore visible
        return True
    monkeypatch.setattr(ec, "changer_mode", lent)
    with pytest.raises(ec.EcranVirtuelAbsent):
        preparer(tmp_path, monkeypatch, windows)
    assert windows.ecran is None and windows.filets == set()


def test_ouverture_de_session_ne_defait_pas_un_filmage_qui_commence(tmp_path, monkeypatch, windows):
    preparer(tmp_path, monkeypatch, windows)
    ec._attendre_puis_remettre()                # la chaîne (ce processus) est vivante
    assert windows.ecran and windows.filets


def test_numero_de_processus_reutilise_par_windows(tmp_path, monkeypatch, windows):
    monkeypatch.setattr(ec, "_debut_processus", lambda pid: 100.0)
    preparer(tmp_path, monkeypatch, windows)
    monkeypatch.setattr(ec.os, "getpid", lambda: 1)
    monkeypatch.setattr(ec, "pid_vivant", lambda pid: True)
    assert ec.filmage_en_cours()
    monkeypatch.setattr(ec, "_debut_processus", lambda pid: 200.0)
    assert not ec.filmage_en_cours()


def test_gardien_d_une_chaine_morte_ne_touche_pas_a_la_suivante(tmp_path, monkeypatch, windows):
    preparer(tmp_path, monkeypatch, windows)
    ec._attendre_puis_remettre(pid=1)           # la note est à la chaîne d'après
    assert windows.ecran and windows.filets


def test_sans_fichiers_d_iracing_l_ecran_est_retire_tout_de_suite(tmp_path, monkeypatch, windows):
    ir, _, _ = preparer(tmp_path, monkeypatch, windows)
    ec.restaurer(say=lambda m: None)
    (ir / ec.APP_INI).unlink()
    assert not preparer(tmp_path, monkeypatch, windows)[1] and windows.ecran is None and windows.filets == set()


def test_essai_sans_iracing(windows):
    assert ec.essai(say=lambda m: None) and windows.ecran is None and windows.filets == set()
    windows.refus = True
    assert not ec.essai(say=lambda m: None) and windows.ecran is None


def test_ini_a_moitie_ecrits_tout_est_remis(tmp_path, monkeypatch, windows):
    def coupe(ecran, say=print):
        ec._sauvegarde_dir().mkdir(parents=True)
        (ec._sauvegarde_dir() / ec.APP_INI).write_bytes(COUPEE)
        raise OSError("disque plein")
    ir, _, _ = preparer(tmp_path, monkeypatch, windows)
    ec.restaurer(say=lambda m: None)
    (ir / ec.APP_INI).write_bytes(b"abime")
    monkeypatch.setattr(ec, "appliquer", coupe)
    ec._sauvegarde_dir().rmdir()
    with pytest.raises(OSError, match="disque plein"):
        ec.preparer(say=lambda m: None)
    assert (ir / ec.APP_INI).read_bytes() == COUPEE and windows.ecran is None and windows.filets == set()


@pytest.mark.parametrize("option", ["--essai", "--retirer"])
def test_a_la_main_jamais_pendant_un_filmage(tmp_path, monkeypatch, windows, option):
    preparer(tmp_path, monkeypatch, windows)
    monkeypatch.setattr(ec.os, "getpid", lambda: 1)
    monkeypatch.setattr(ec, "pid_vivant", lambda pid: True)
    assert ec.main([option]) == 1 and windows.ecran
    monkeypatch.setattr(ec, "pid_vivant", lambda pid: False)
    windows.simulateur = True                   # chaîne finie, iRacing gardé ouvert
    assert ec.main([option]) == 1 and windows.ecran


@pytest.mark.windows
def test_ecrans_lus_sous_windows(monkeypatch):
    monkeypatch.undo()
    for e in ec.lister_ecrans():
        assert e.largeur > 0 and all(w > 0 and h > 0 for w, h, _ in ec.lister_modes(e.nom))
    assert all(nom.startswith("\\\\.\\") for nom in ec.lister_virtuels())
    assert not ec.changer_mode("\\\\.\\DISPLAY_ABSENT", (1920, 1080, 60))
