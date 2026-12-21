from iretro.ecran_capture import Ecran
from iretro.fenetres_ui import Rect, decaler, rect_sur_ecran, ranger, remettre, sur_ecran

VIRTUEL = Ecran(2560, 0, 1920, 1080, False)


def test_fenetre_posee_sur_l_ecran_a_sa_taille():
    r = rect_sur_ecran(Rect(100, 100, 1300, 900), VIRTUEL)
    assert r == Rect(2560, 0, 2560 + 1200, 800)
    assert sur_ecran(r, VIRTUEL)


def test_fenetre_trop_grande_ramenee_a_l_ecran():
    r = rect_sur_ecran(Rect(0, 0, 2560, 1440), VIRTUEL)
    assert (r.largeur, r.hauteur) == (1920, 1080)


def test_sur_ecran_par_le_centre():
    assert not sur_ecran(Rect(0, 0, 2560, 1440), VIRTUEL)
    assert sur_ecran(Rect(2600, 10, 3000, 400), VIRTUEL)


def test_decalage_espace_de_travail():
    assert decaler(Rect(0, 0, 10, 10), 5, -3) == Rect(5, -3, 15, 7)


def test_sans_windows_ne_fait_rien():
    ranger(VIRTUEL)
    remettre()


def test_chemin_peripherique_aller_retour():
    from iretro.routage_audio import chemin_peripherique, id_sortie
    i = "{0.0.0.00000000}.{9ed78aa9-c4a6-4960-9554-0654243bf71b}"
    c = chemin_peripherique(i)
    assert c.startswith("\\\\?\\SWD#MMDEVAPI#{0.0.0") and c.endswith("#{e6327cad-dcec-4949-ae8a-991e976a79d2}")
    assert id_sortie(c) == i
    assert chemin_peripherique("") == "" and id_sortie("") == ""


def test_config_appli_posee_sur_l_ecran_virtuel():
    import json
    from iretro.fenetres_ui import etat_fenetre_sur_ecran
    texte = '{\n\t"zoom": 100,\n\t"windowState": {"x": 0, "y": 152, "width": 1280, "height": 720, "isMaximized": true}\n}'
    d = json.loads(etat_fenetre_sur_ecran(texte, VIRTUEL))
    assert d["zoom"] == 100
    assert d["windowState"] == {"x": 2560, "y": 0, "width": 1280, "height": 720, "isMaximized": False}


def test_placer_puis_remettre_appli_octet_pour_octet(tmp_path, monkeypatch):
    from iretro import fenetres_ui
    cfg = tmp_path / "config.json"
    origine = b'{\r\n\t"windowState": {"x": 0, "y": 152, "width": 1280, "height": 720, "isMaximized": false}\r\n}'
    cfg.write_bytes(origine)
    monkeypatch.setattr(fenetres_ui, "_config_appli", lambda: cfg)
    monkeypatch.setattr(fenetres_ui, "_note_appli", lambda: tmp_path / "etat" / "note.json")
    monkeypatch.setattr(fenetres_ui, "_appli_ouverte", lambda: False)
    assert fenetres_ui.placer_appli(VIRTUEL, say=lambda _m: None)
    assert b'"x": 2560' in cfg.read_bytes()
    cfg.write_bytes(b'{"windowState": {"x": -32000}}')      # l'appli la réécrit en se fermant
    assert fenetres_ui.remettre_appli(say=lambda _m: None)
    assert cfg.read_bytes() == origine
    assert not (tmp_path / "etat" / "note.json").exists()


def test_origine_depuis_la_copie_de_config():
    from iretro.fenetres_ui import origine_depuis_note
    r, agrandie = origine_depuis_note('{"windowState": {"x": 0, "y": 152, "width": 1280, "height": 720, "isMaximized": false}}')
    assert r == Rect(0, 152, 1280, 872) and agrandie is False
    assert origine_depuis_note("{pas du json") is None
    assert origine_depuis_note('{"zoom": 100}') is None
