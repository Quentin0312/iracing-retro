"""Un replay ouvert dans iRacing le temps d'un travail (iretro/replay_session.py) : l'ordre des gestes, et tout ce qui est remis à la fin."""
from types import SimpleNamespace

import pytest

from iretro import ecran_capture, fenetre_sim, fenetres_ui, fermeture, launch_replay, son_capture
from iretro.iracing import display_mode
from iretro.replay_session import ReplaySession

SCREEN = SimpleNamespace(largeur=1920, hauteur=1080)


@pytest.fixture
def pc(monkeypatch):
    """Le PC, en journal : chaque geste y laisse son nom, dans l'ordre."""
    did = []

    def note(name, result=None):
        def gesture(*_, **__):
            did.append(name)
            return result
        return gesture

    monkeypatch.setattr(fermeture, "instantane", lambda: {"déjà ouvert"})
    monkeypatch.setattr(fermeture, "mettre_en_pause", note("pause"))
    monkeypatch.setattr(fermeture, "fermer_iracing", lambda before, ir, say, avant_appli: (did.append(("ferme", before, ir)), avant_appli()))
    monkeypatch.setattr(launch_replay, "process_running", lambda name: False)
    monkeypatch.setattr(launch_replay, "open_replay", note("ouvre", "ir"))
    monkeypatch.setattr(ecran_capture, "preparer", note("écran", True))
    monkeypatch.setattr(ecran_capture, "lister_ecrans", lambda: [SCREEN])
    monkeypatch.setattr(ecran_capture, "choisir_ecran", lambda screens: screens[0])
    monkeypatch.setattr(ecran_capture, "restaurer", note("réglages remis"))
    monkeypatch.setattr(son_capture, "preparer", note("son", SimpleNamespace(id="cable")))
    monkeypatch.setattr(son_capture, "lacher", note("son rendu"))
    monkeypatch.setattr(son_capture, "restaurer", note("son remis"))
    monkeypatch.setattr(fenetre_sim, "remplir", note("plein écran"))
    for name in ("liberer", "remettre_appli", "rouvrir"):
        monkeypatch.setattr(fenetres_ui, name, note(name))
    monkeypatch.setattr(display_mode, "pending", lambda: False)
    monkeypatch.setattr(display_mode, "try_restore", note("choix de l'écran rendu"))
    return did


def quiet(*_):
    pass


def test_ouvrir_filmer_refermer(pc):
    session = ReplaySession(quiet)
    assert session.open("une.rpy", prepare=lambda: pc.append("mes réglages")) == "ir" == session.ir
    session.fill_screen()
    session.close()
    assert pc == ["écran", "son", "mes réglages", "ouvre", "plein écran", "pause", "son rendu", ("ferme", {"déjà ouvert"}, "ir"), "liberer",
                  "remettre_appli", "réglages remis", "son remis"]


def test_laisse_ouvert_les_reglages_attendent(pc):
    session = ReplaySession(quiet)
    session.open("une.rpy")
    pc.clear()
    session.close(keep_open=True)
    assert pc == ["liberer", "remettre_appli", "son remis"]


def test_rien_n_etait_change(pc, monkeypatch):
    """Ni écran virtuel ni sortie audio : rien à remettre. Un réglage mis de côté juste avant l'ouverture, si."""
    monkeypatch.setattr(ecran_capture, "preparer", lambda *a, **k: False)
    monkeypatch.setattr(son_capture, "preparer", lambda *a, **k: None)
    for prepare, last in ((None, "remettre_appli"), (quiet, "réglages remis")):
        pc.clear()
        session = ReplaySession(quiet)
        session.open("une.rpy", prepare=prepare)
        session.fill_screen()
        session.close()
        assert session.screen is None and "plein écran" not in pc and pc[-1] == last


def test_simulateur_deja_ouvert_rien_n_est_change(pc, monkeypatch):
    """C'est peut-être une course de Quentin. `open_replay` refuse : ses fichiers n'ont pas à bouger entre-temps."""
    monkeypatch.setattr(launch_replay, "process_running", lambda name: True)
    monkeypatch.setattr(launch_replay, "open_replay", lambda *a, **k: None)
    monkeypatch.setattr(ecran_capture, "preparer", lambda *a, **k: False)
    monkeypatch.setattr(son_capture, "preparer", lambda *a, **k: None)
    session = ReplaySession(quiet)
    assert session.open("une.rpy", prepare=lambda: pc.append("mes réglages")) is None
    session.close()
    assert "mes réglages" not in pc and "réglages remis" not in pc


@pytest.mark.parametrize("where, name, error, code", [
    (ecran_capture, "preparer", ecran_capture.EcranVirtuelAbsent("pas d'écran virtuel"), ecran_capture.CODE_SANS_ECRAN),
    (launch_replay, "open_replay", display_mode.NotOnMonitor("rien ne le prouve"), display_mode.CODE_NOT_ON_MONITOR)])
def test_ne_s_ouvre_pas_a_l_ecran(pc, monkeypatch, where, name, error, code):
    def fails(*_, **__):
        raise error
    monkeypatch.setattr(where, name, fails)
    said = []
    session = ReplaySession(said.append)
    with pytest.raises(SystemExit) as stopped:
        session.open("une.rpy")
    assert stopped.value.code == code and said == [str(error)]
    session.close()
    assert ("réglages remis" in pc) == (name == "open_replay"), "ce qui avait été changé est remis"


def test_le_choix_de_l_ecran_est_rendu_avant_de_fermer_l_appli(pc, monkeypatch):
    monkeypatch.setattr(display_mode, "pending", lambda: True)
    session = ReplaySession(quiet)
    session.open("une.rpy")
    session.close()
    assert pc[-6:-1] == ["rouvrir", "choix de l'écran rendu", "liberer", "remettre_appli", "réglages remis"]


@pytest.mark.parametrize("mine", [b"LastCameraGroup=9\r\n", None])
def test_un_reglage_mis_de_cote_est_remis(tmp_path, monkeypatch, mine):
    """Même si la chaîne est coupée net : la suivante le retrouve dans ses copies. Un fichier qui n'existait pas reste, vide."""
    monkeypatch.setattr(ecran_capture, "DATA_DIR", tmp_path / "retro")
    monkeypatch.setattr(ecran_capture, "_poser_filet", quiet)
    iracing = tmp_path / "iRacing"
    iracing.mkdir()
    if mine is not None:
        (iracing / "camera.ini").write_bytes(mine)
    ecran_capture.mettre_de_cote("camera.ini", iracing).write_bytes(b"autre chose")
    assert ecran_capture._remettre_ini(iracing, quiet)
    assert (iracing / "camera.ini").read_bytes() == (mine or b"")
    assert not ecran_capture._remettre_ini(iracing, quiet), "une seule fois"
