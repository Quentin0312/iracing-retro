"""Les réglages de jeu qui gêneraient le filmage : mis de côté, puis rendus tels quels."""
import pytest

from iretro import depart_sim
from iretro import ecran_capture as ec
from iretro.ini_iracing import lire_section

DEFAUT = "{0.0.0.00000000}.{9ed78aa9-c4a6-4960-9554-0654243bf71b}"
CASQUE = ("[Audio]\r\ndevSpeakerAPISelect=2\t; 2 = XAudio2\r\n"
          "devSpeakerId={15FAEBF8-8377-4875-8DB8-7FE8574087DA}\t; Identifier\r\n"
          "devSpeakerName=Casque (Realtek USB2.0 Audio)\t; Name of the sound device\r\nvolume=5\r\n"
          "\r\n[Misc]\r\nirsdkEnableMem=0\r\n\r\n[Video]\r\nvidCaptureEnable=1\r\n")


def test_casque_choisi_dans_le_jeu():
    audio, donnees = depart_sim.app(CASQUE, lambda: DEFAUT)
    assert audio[:2] == ("Audio", {"devSpeakerName": "System Default",
                                   "devSpeakerId": "{9ED78AA9-C4A6-4960-9554-0654243BF71B}"})
    assert "Casque (Realtek" in audio[2] and donnees[:2] == ("Misc", {"irsdkEnableMem": "1"})


@pytest.mark.parametrize("nom, defaut, change", [
    ("System Default", None, False), ("System Default", "1", False), ("System Default Comms", None, True),
    ("Casque", "0", True), ("System Default", "2", True)])
def test_sortie_deja_par_defaut_pas_touchee(nom, defaut, change):
    texte = f"[Audio]\ndevSpeakerName={nom}\n" + (f"devSpeakerDefault={defaut}\n" if defaut else "")
    voulus = depart_sim.app(texte, lambda: None)
    assert bool(voulus) == change
    assert all(k in texte for _, valeurs, _ in voulus for k in valeurs)            # jamais une clé inconnue ajoutée


def test_capture_en_mp4_sans_micro():
    voulus = depart_sim.app("[Video]\nvideoFileFrmt=1 ; 1 = wmv\nvideoCaptureMic=1\n", lambda: None)
    assert [v for _, v, _ in voulus] == [{"videoFileFrmt": "0"}, {"videoCaptureMic": "0"}]


@pytest.mark.parametrize("texte", ["", "[Audio]\nvolume=5\n[Misc]\nirsdkEnableMem=1\n"])
def test_rien_ne_gene_rien_ne_change(texte):
    assert depart_sim.app(texte, lambda: pytest.fail("inutile")) == [] == depart_sim.affichage(texte)


@pytest.mark.parametrize("virtuel", [True, False])
def test_regles_pour_filmer_puis_rendus_octet_pour_octet(tmp_path, monkeypatch, virtuel):
    monkeypatch.setattr(ec, "DATA_DIR", tmp_path / "retro")
    monkeypatch.setattr(ec, "_sortie_par_defaut", lambda: DEFAUT)
    affichage = b"[Display]\r\nwindowedXPos=0\r\n\r\n[MonitorSetup]\r\nNumMonitors=3 ; 1 or 3\r\n"
    (tmp_path / ec.RENDERER_INI).write_bytes(affichage)
    (tmp_path / ec.APP_INI).write_bytes(CASQUE.encode())
    messages = []
    assert ec.appliquer(ec.Ecran(1280, 0, 1920, 1080, False) if virtuel else None, tmp_path, messages.append)
    app = (tmp_path / ec.APP_INI).read_bytes().decode()
    assert lire_section(app, "Audio")["devSpeakerName"] == "System Default" and "volume=5\r\n" in app
    ecrans = lire_section((tmp_path / ec.RENDERER_INI).read_text(), "MonitorSetup")["NumMonitors"]
    assert ecrans == ("1" if virtuel else "3") and ("triple écran" in " ".join(messages)) == virtuel
    assert ec.restaurer(tmp_path, lambda m: None)
    assert (tmp_path / ec.APP_INI).read_bytes() == CASQUE.encode()
    assert (tmp_path / ec.RENDERER_INI).read_bytes() == affichage
