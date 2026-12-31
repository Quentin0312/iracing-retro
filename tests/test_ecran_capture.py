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
    seul = Ecran(0, 0, 1920, 1080, True, virtuel=True)                            # les vrais écrans sont débranchés
    assert ec.choisir_ecran([seul]) == seul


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
        self.souris_tenue = False

    def ecrans(self):
        return [PRINCIPAL] + ([self.ecran] if self.ecran and self.ecran is not self.lent else [])

    def changer(self, nom, mode, x=0, y=0):
        assert nom == NOM                       # jamais un vrai écran
        assert mode[0] or not self.souris_tenue  # libérée avant que l'écran parte
        if self.refus or (mode[0] and mode not in self.modes):
            return False
        self.ecran = Ecran(x, y, mode[0], mode[1], False, nom, True) if mode[0] else None
        return True

    def tenir_souris(self, ecrans, say, lister=None):
        self.souris_tenue = any(e.virtuel for e in ecrans)

    def liberer_souris(self):
        self.souris_tenue = False

    def reveiller(self):
        pass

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
    monkeypatch.setattr(ec.souris, "garder", w.tenir_souris)
    monkeypatch.setattr(ec.souris, "liberer", w.liberer_souris)
    monkeypatch.setattr(ec.souris, "essai", lambda ecran: w.souris_tenue)
    monkeypatch.setattr(ec, "simulateur_ouvert", lambda: w.simulateur)
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    monkeypatch.setattr(ec, "lancer_gardien", lambda module, args, say: w.gardiens.append((module, args)))
    monkeypatch.setattr(ec, "press_unassigned_key", lambda: w.reveiller())
    monkeypatch.setattr(ec, "someone_here", lambda: True)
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
        ramener = ec.ramener_fenetre
        monkeypatch.setattr(ec, "ramener_fenetre", lambda _dossier=None, say=print: ramener(ir, say))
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
    assert windows.souris_tenue
    assert change and (windows.ecran.largeur, windows.ecran.hauteur) == (1920, 1080) and windows.ecran.x == PRINCIPAL.largeur
    rendu, app = (ir / ec.RENDERER_INI).read_text(), (ir / ec.APP_INI).read_text()
    assert "windowedWidth=1920" in rendu and "windowedXPos=1280" in rendu and "videoImgSize=1" in app
    assert windows.filets == {ec.RUNONCE_ECRAN} and windows.gardiens == [("ecran_capture", ["--gardien"])]
    assert ec.restaurer(say=lambda m: None)
    assert windows.ecran is None and windows.filets == set() and (ir / ec.APP_INI).read_bytes() == COUPEE
    assert not ec.restaurer(say=lambda m: None)


def test_ecrans_endormis_rallumes_avant_de_poser_le_virtuel(tmp_path, monkeypatch, windows):
    """En s'éteignant, un écran peut quitter le bureau de Windows ; rallumé après coup, il déplacerait le virtuel."""
    horloge, vrai = [0.0], [PRINCIPAL]
    revient = []

    def ecrans():
        if revient and horloge[0] >= revient[0]:
            vrai[:] = [PRINCIPAL]
        return vrai + ([windows.ecran] if windows.ecran else [])
    monkeypatch.setattr(windows, "ecrans", ecrans)
    monkeypatch.setattr(ec, "time", type("Horloge", (), {"monotonic": lambda: horloge[0], "time": lambda: horloge[0],
                                                         "sleep": lambda s: horloge.__setitem__(0, horloge[0] + s)}))
    monkeypatch.setattr(ec, "someone_here", lambda: False)
    monkeypatch.setattr(windows, "reveiller", lambda: revient.append(4.0))    # l'écran met 4 s à revenir
    vrai.clear()
    preparer(tmp_path, monkeypatch, windows)
    assert vrai == [PRINCIPAL] and windows.ecran.x == PRINCIPAL.largeur and 10 <= horloge[0] < 12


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
    vraie, essais = ec.write_bytes_atomic, []

    def verrouille(dst, contenu):
        essais.append(dst)
        if len(essais) < 3:
            raise PermissionError("verrouillé")
        return vraie(dst, contenu)
    monkeypatch.setattr(ec, "write_bytes_atomic", verrouille)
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


# ---------------------------------------------------------------- iRacing sur moniteur ne s'ouvre jamais hors de vue
PERIMEE = ec.modifier_ini(RENDERER, *ec.reglages(VIRTUEL)[ec.RENDERER_INI]).encode()    # comme sur le PC le 22/12


def test_position_perimee_reparee_une_fois_avec_une_copie(tmp_path, monkeypatch, windows):
    ir, _, _ = preparer(tmp_path, monkeypatch, windows)
    ec.restaurer(say=lambda m: None)
    (ir / ec.RENDERER_INI).write_bytes(PERIMEE)
    ec.preparer(say=lambda m: None)
    assert ec.lire_section((ir / ec.RENDERER_INI).read_text(), "Display")["windowedXPos"] == "1280"  # pendant : dessus
    ec.restaurer(say=lambda m: None)
    repare = (ir / ec.RENDERER_INI).read_bytes()
    lu = ec.lire_section(repare.decode(), "Display")
    assert [lu[k] for k in ("windowedXPos", "windowedYPos", "windowedWidth", "windowedHeight", "border")] == \
        ["0", "0", "1264", "985", "1"]
    assert lu["fullScreen"] == "0" and b"; 1=fullscreen\r\n" in repare and b"NumMonitors=1\r\n" in repare
    copie = tmp_path / "retro" / "etat" / "ini-avant-reparation" / ec.RENDERER_INI
    assert copie.read_bytes() == PERIMEE
    copie.unlink()
    ec.preparer(say=lambda m: None)
    ec.restaurer(say=lambda m: None)
    assert (ir / ec.RENDERER_INI).read_bytes() == repare and not copie.exists()


def test_position_visible_ou_illisible_inchangee():
    second = Ecran(-1920, 0, 1920, 1080, False)
    for texte, ecrans in [(RENDERER, [PRINCIPAL]),
                          (RENDERER.replace("XPos=0", "XPos=-8"), [PRINCIPAL]),          # fenêtre agrandie
                          (RENDERER.replace("XPos=0", "XPos=-1900"), [PRINCIPAL, second]),
                          (RENDERER.replace("XPos=0", "XPos="), [PRINCIPAL]),
                          (PERIMEE.decode(), []), ("[Other]\nx=1\n", [PRINCIPAL])]:
        assert ec.fenetre_ramenee(texte, ecrans) == texte
    assert ec.fenetre_ramenee(RENDERER.replace("XPos=0", "XPos=-1900"), [PRINCIPAL]) == RENDERER


@pytest.mark.parametrize("ecran_encore_la", [True, False])
@pytest.mark.parametrize("origine", [RENDERER.encode(), PERIMEE])
def test_pc_coupe_en_plein_filmage_tout_est_remis_a_l_ouverture_de_session(
        tmp_path, monkeypatch, windows, origine, ecran_encore_la):
    ir, _, _ = preparer(tmp_path, monkeypatch, windows)
    ec.restaurer(say=lambda m: None)
    (ir / ec.RENDERER_INI).write_bytes(origine)
    ec.preparer(say=lambda m: None)
    mort(monkeypatch)                           # ni chaîne, ni gardien, ni simulateur
    if not ecran_encore_la:
        windows.ecran = None
    windows.filets.clear()                      # Windows oublie l'entrée en la lançant
    assert ec.main(["--remettre"]) == 0
    rendu = (ir / ec.RENDERER_INI).read_bytes()
    assert windows.ecran is None and windows.filets == set() and (ir / ec.APP_INI).read_bytes() == COUPEE
    assert rendu == RENDERER.encode() if origine == RENDERER.encode() else b"windowedXPos=0\r\n" in rendu


def test_pc_coupe_pendant_la_copie_d_origine_rien_n_est_abime(tmp_path, monkeypatch, windows):
    ir, _, _ = preparer(tmp_path, monkeypatch, windows)
    ec.restaurer(say=lambda m: None)

    class Coupure(BaseException):
        pass

    vraie = ec.write_bytes_atomic

    def coupe(dst, contenu):
        if dst.name == ec.APP_INI:              # la première copie est faite, pas la deuxième
            raise Coupure
        return vraie(dst, contenu)
    with monkeypatch.context() as m:
        m.setattr(ec, "write_bytes_atomic", coupe)
        m.setattr(ec, "restaurer", lambda **k: None)          # PC éteint : aucun « finally » n'agit
        with pytest.raises(Coupure):
            ec.preparer(say=lambda m: None)
    assert windows.ecran and windows.filets
    mort(monkeypatch)
    ec.main(["--remettre"])
    assert windows.ecran is None and windows.filets == set()
    assert (ir / ec.APP_INI).read_bytes() == COUPEE and (ir / ec.RENDERER_INI).read_bytes() == RENDERER.encode()


# ---------------------------------------------------------------- lancement de l'appli : ce qu'une ancienne version a laissé
@pytest.fixture()
def reste(tmp_path, monkeypatch, windows):
    """L'écran d'une ancienne version : présent en permanence, sans note, l'ini d'origine posé dessus."""
    ir, _, _ = preparer(tmp_path, monkeypatch, windows)
    ec.restaurer(say=lambda m: None)
    (ir / ec.RENDERER_INI).write_bytes(PERIMEE)
    windows.ecran = Ecran(1280, 0, 1920, 1080, False, NOM, True)
    windows.gardiens.clear()
    return ir


def test_au_lancement_l_ecran_d_une_ancienne_version_est_retire(reste, windows):
    assert ec.retirer_reste(say=lambda m: None)
    assert windows.ecran is None and windows.filets == set() and (reste / ec.APP_INI).read_bytes() == COUPEE
    repare = (reste / ec.RENDERER_INI).read_bytes()
    assert b"windowedXPos=0\r\n" in repare
    (reste / ec.RENDERER_INI).write_bytes(PERIMEE)
    assert not ec.retirer_reste(say=lambda m: None)         # lancements suivants : ni ini touché, ni gardien
    assert (reste / ec.RENDERER_INI).read_bytes() == PERIMEE and windows.gardiens == []


def test_au_lancement_rien_ne_bouge_si_le_simulateur_est_ouvert(reste, windows):
    windows.simulateur = True
    assert not ec.retirer_reste(say=lambda m: None)
    assert windows.ecran and windows.gardiens == [] and (reste / ec.RENDERER_INI).read_bytes() == PERIMEE


def test_au_lancement_rien_ne_bouge_pendant_un_filmage(tmp_path, monkeypatch, windows):
    ir, _, _ = preparer(tmp_path, monkeypatch, windows)
    avant = (ir / ec.APP_INI).read_bytes()
    monkeypatch.setattr(ec.os, "getpid", lambda: 1)
    monkeypatch.setattr(ec, "pid_vivant", lambda pid: True)
    assert not ec.retirer_reste(say=lambda m: None)
    assert windows.ecran and (ir / ec.APP_INI).read_bytes() == avant


def test_au_lancement_un_filmage_mort_est_remis(tmp_path, monkeypatch, windows):
    ir, _, _ = preparer(tmp_path, monkeypatch, windows)
    mort(monkeypatch)
    assert ec.retirer_reste(say=lambda m: None)
    assert windows.ecran is None and windows.filets == set() and (ir / ec.APP_INI).read_bytes() == COUPEE


@pytest.mark.parametrize("suite", [ec.retirer_reste, ec._attendre_puis_remettre])
def test_au_lancement_un_echec_est_repris_au_lancement_ou_a_la_session_suivante(reste, windows, suite):
    windows.refus = True
    ec.retirer_reste(say=lambda m: None)
    assert windows.ecran and windows.filets == {ec.RUNONCE_ECRAN}
    assert windows.gardiens == [] and not ec.filmage_en_cours()       # l'appli ouverte n'est pas un filmage
    windows.refus = False
    suite()
    assert windows.ecran is None and windows.filets == set()
    assert b"windowedXPos=0\r\n" in (reste / ec.RENDERER_INI).read_bytes()


def test_un_filmage_qui_commence_pendant_le_retrait_garde_son_filet_et_ses_ini(reste, monkeypatch, windows):
    retirer = ec.retirer_ecran

    def retirer_puis_filmage(say):
        parti = retirer(say)
        ec.preparer(say=lambda m: None)         # la chaîne arrive avant la fin du retrait
        return parti
    monkeypatch.setattr(ec, "retirer_ecran", retirer_puis_filmage)
    ec.retirer_reste(say=lambda m: None)
    assert windows.ecran and windows.filets == {ec.RUNONCE_ECRAN} and ec._lire_note()["pid"] == ec.os.getpid()
    assert b"windowedXPos=1280\r\n" in (reste / ec.RENDERER_INI).read_bytes()


@pytest.mark.windows
def test_ecrans_lus_sous_windows(monkeypatch):
    monkeypatch.undo()
    for e in ec.lister_ecrans():
        assert e.largeur > 0 and all(w > 0 and h > 0 for w, h, _ in ec.lister_modes(e.nom))
    assert all(nom.startswith("\\\\.\\") for nom in ec.lister_virtuels())
    assert not ec.changer_mode("\\\\.\\DISPLAY_ABSENT", (1920, 1080, 60))


VR = ("[Display]\r\nwindowedXPos=-12\r\nwindowedYPos=10\r\nwindowedWidth=1024\r\nwindowedHeight=674\r\n"
      "border=1\r\nwindowedMaximized=1\r\n")


def test_ini_de_la_vr_regle_puis_remis(tmp_path, monkeypatch, windows):
    """Après une course en VR, le simulateur lit l'ini de la VR : fenêtre agrandie, vidéo en 1920x1008 (24/12)."""
    ir = iracing(tmp_path, monkeypatch, COUPEE, [])
    (ir / "rendererDX11OpenXR.ini").write_bytes(VR.encode())
    (ir / "rendererDX11Autre.ini").write_bytes(b"[Graphics]\r\nx=1\r\n")          # ne place aucune fenêtre
    assert ec.appliquer(VIRTUEL, say=lambda m: None)
    regle = ec.lire_section((ir / "rendererDX11OpenXR.ini").read_text(), "Display")
    assert (regle["windowedXPos"], regle["windowedHeight"], regle["border"], regle["windowedMaximized"]) == ("1280", "1080", "0", "0")
    assert (ir / "rendererDX11Autre.ini").read_bytes() == b"[Graphics]\r\nx=1\r\n"
    assert ec.restaurer(ir, say=lambda m: None)
    assert (ir / "rendererDX11OpenXR.ini").read_bytes() == VR.encode()
    assert (ir / ec.RENDERER_INI).read_bytes() == RENDERER.encode() and (ir / ec.APP_INI).read_bytes() == COUPEE


def test_position_perimee_reparee_aussi_dans_l_ini_de_la_vr(tmp_path, monkeypatch, windows):
    ir = iracing(tmp_path, monkeypatch, COUPEE, [])
    monkeypatch.setattr(ec, "lister_ecrans", windows.ecrans)
    (ir / "rendererDX11OpenXR.ini").write_bytes(PERIMEE)
    assert ec.ramener_fenetre(ir, say=lambda m: None)
    assert ec.lire_section((ir / "rendererDX11OpenXR.ini").read_text(), "Display")["windowedXPos"] == "0"
    assert (tmp_path / "retro" / "etat" / "ini-avant-reparation" / "rendererDX11OpenXR.ini").read_bytes() == PERIMEE


# ---------------------------------------------------------------- un autre réglage, changé le temps d'un traitement
MIENNE = b"[Camera]\r\nLastTrackSet=la mienne\r\n"


def changer_la_camera(ir):
    ec.mettre_de_cote("camera.ini", ir, say=lambda m: None).write_bytes(b"celle du filmage")


def test_reglage_mis_de_cote_puis_chaine_tuee_et_relancee(tmp_path, monkeypatch, windows):
    """Relancée alors que le simulateur de la première est encore ouvert : la copie qui reste est l'original."""
    ir, _, _ = preparer(tmp_path, monkeypatch, windows)
    (ir / "camera.ini").write_bytes(MIENNE)
    changer_la_camera(ir)
    mort(monkeypatch)
    windows.simulateur = True
    assert not ec.preparer(sim_deja_ouvert=True, say=lambda m: None)
    changer_la_camera(ir)
    assert ec.reglages_a_remettre()             # encore ouvert : c'est celui de la chaîne morte
    windows.simulateur = False
    ec._attendre_puis_remettre()
    assert (ir / "camera.ini").read_bytes() == MIENNE and windows.filets == set() and not ec.reglages_a_remettre()


def test_reglage_mis_de_cote_a_son_filet_meme_si_rien_d_autre_ne_change(tmp_path, monkeypatch, rien_de_vrai):
    """Pas d'écran virtuel, capture déjà activée : `preparer` a retiré le sien."""
    ir, _, _ = preparer(tmp_path, monkeypatch, rien_de_vrai)
    ec.restaurer(say=lambda m: None)
    (ir / ec.APP_INI).write_bytes(COUPEE.replace(b"Enable=0", b"Enable=1"))
    (ir / "camera.ini").write_bytes(MIENNE)
    assert not preparer(tmp_path, monkeypatch, rien_de_vrai)[1] and rien_de_vrai.filets == set()
    changer_la_camera(ir)
    assert rien_de_vrai.filets == {ec.RUNONCE_ECRAN}
    mort(monkeypatch)
    ec._attendre_puis_remettre()
    assert (ir / "camera.ini").read_bytes() == MIENNE and rien_de_vrai.filets == set()


def test_ini_deja_garde_par_preparer_l_original_reste(tmp_path, monkeypatch, windows):
    ir, _, _ = preparer(tmp_path, monkeypatch, windows)
    ec.mettre_de_cote(ec.APP_INI, ir).write_bytes(b"autre chose")
    ec.restaurer(say=lambda m: None)
    assert (ir / ec.APP_INI).read_bytes() == COUPEE
