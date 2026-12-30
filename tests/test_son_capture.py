"""Son d'iRacing envoyé sur une sortie virtuelle : logique testée sans Windows."""
import pytest

from iretro import son_capture as sc

DEFAUT = sc.Sortie("{0.0.0.00000000}.{9ed78aa9-c4a6-4960-9554-0654243bf71b}", "Casque (Oculus Virtual Audio Device)")
CABLE = sc.Sortie("{0.0.0.00000000}.{11111111-2222-3333-4444-555555555555}", "CABLE Input (VB-Audio Virtual Cable)")
ECRAN = sc.Sortie("{0.0.0.00000000}.{55ef3608-2aea-4823-b46e-3fd22a109ac0}", "DELL E178FP (NVIDIA High Definition Audio)")
BIGSCREEN = sc.Sortie("{0.0.0.00000000}.{fd8e08f7-9961-459d-8968-9c90254fe772}", "Haut-parleurs (Bigscreen Audio Stream 1.2)")


@pytest.fixture(autouse=True)
def dossier(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "DATA_DIR", tmp_path / "retro")
    return tmp_path


def test_choisit_le_cable_jamais_la_sortie_par_defaut():
    assert sc.choisir_sortie([DEFAUT, ECRAN, BIGSCREEN, CABLE], DEFAUT.id) == CABLE
    assert sc.choisir_sortie([DEFAUT, ECRAN, BIGSCREEN], DEFAUT.id) is None   # rien de connu : on ne touche à rien
    assert sc.choisir_sortie([CABLE], CABLE.id) is None                       # écoutée : inutile


def test_sortie_imposee():
    assert sc.choisir_sortie([DEFAUT, BIGSCREEN, CABLE], DEFAUT.id, "bigscreen") == BIGSCREEN
    assert sc.choisir_sortie([DEFAUT, CABLE], DEFAUT.id, "absente") is None


def test_doit_rendre():
    assert not sc.doit_rendre(None)
    assert not sc.doit_rendre({"sortie_id": CABLE.id, "impose": False})
    assert sc.doit_rendre({"sortie_id": CABLE.id, "impose": True})
    assert sc.doit_rendre({})          # note illisible : prudence


def test_etat_ecrit_relu_efface():
    assert sc.lire_etat() is None
    sc._ecrire_etat({"sortie_id": CABLE.id, "sortie": CABLE.nom, "impose": True})
    assert sc.lire_etat()["impose"] is True
    sc._effacer_etat()
    assert sc.lire_etat() is None


def test_note_illisible(dossier):
    p = dossier / "retro" / "etat" / "son.json"
    p.parent.mkdir(parents=True)
    p.write_text("{pas du json")
    assert sc.lire_etat() == {}


@pytest.mark.skipif(__import__("sys").platform == "win32", reason="comportement hors Windows")
def test_hors_windows_rien_ne_change():
    assert sc.preparer(say=lambda _m: None) is None
    assert sc.lacher(say=lambda _m: None)
    assert sc.restaurer(say=lambda _m: None)
    assert sc.lire_etat() is None


@pytest.mark.windows
def test_routage_puis_comtypes_dans_le_meme_fil():
    """Lot du 20/12 : routage_audio initialisait COM en multithread avant comtypes, et tout
    `import comtypes` suivant échouait (ouverture du replay, sorties audio). Interpréteur neuf :
    l'état de COM est propre à chaque fil."""
    import subprocess
    import sys
    code = ("from iretro import routage_audio as r; r.disponible(); "
            "import comtypes.client; from iretro import son_capture as s; s.lister_sorties()")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


class Audio:
    """Un faux Windows : il refuse le réglage tant que le simulateur n'a pas ouvert sa session audio."""

    def __init__(self, monkeypatch, refus=3):
        from iretro import routage_audio as r
        self.pid, self.refus, self.sortie, self.ailleurs, self.appels = None, refus, "", None, []
        monkeypatch.setattr(sc, "sim_pid", lambda: self.pid)
        monkeypatch.setattr(sc, "pid_vivant", lambda pid: pid == self.pid)
        monkeypatch.setattr(r, "imposer", self.imposer)
        monkeypatch.setattr(r, "lire", lambda pid: self.sortie)
        monkeypatch.setattr(r, "entendu_ailleurs", lambda pid, sortie: self.ailleurs)

    def imposer(self, pid, sortie):
        if self.refus:
            self.refus -= 1
            raise OSError("réglage refusé (0x80070057)")
        self.sortie = sortie
        self.appels.append(sortie)


def _routeur():
    messages = []
    return sc._Routeur(CABLE, messages.append), messages


def test_simulateur_envoye_des_que_windows_l_accepte(monkeypatch):
    w, (r, messages) = Audio(monkeypatch), _routeur()
    assert r.tour() == sc.ATTENTE_SIM_S and sc.lire_etat() is None        # pas encore lancé : rien de noté
    w.pid = 7
    assert [r.tour() for _ in range(3)] == [sc.ESSAI_S] * 3
    assert sc.lire_etat()["impose"]                                       # noté avant de réussir : chaîne tuée ici
    assert r.tour() == sc.CONTROLE_S and w.sortie == CABLE.id and len(messages) == 1
    w.sortie = ""                                                         # réglage perdu en route
    r.tour(), r.tour()
    assert w.sortie == CABLE.id


def test_la_sortie_choisie_dans_windows_est_rendue(monkeypatch):
    """Quentin a réglé iRacing sur son écran dans le mélangeur de Windows : il la retrouve, pas « par défaut »."""
    w, (r, _) = Audio(monkeypatch), _routeur()
    w.pid, w.sortie = 7, ECRAN.id
    while r.tour() != sc.CONTROLE_S:
        pass
    assert w.sortie == CABLE.id and sc.lire_etat()["origine"] == ECRAN.id
    w.sortie = ""                                                         # perdu en route : ce n'est pas son choix
    r.tour(), r.tour()
    assert w.sortie == CABLE.id and sc.rendre(7)
    assert w.sortie == ECRAN.id and sc.lire_etat() is None


def test_chaine_tuee_la_suivante_garde_la_sortie_d_origine(monkeypatch):
    w = Audio(monkeypatch, refus=0)
    w.pid, w.sortie = 7, ECRAN.id
    _routeur()[0].tour()
    _routeur()[0].tour()                                                  # nouvelle chaîne, rien n'a été rendu
    assert sc.lire_etat()["origine"] == ECRAN.id and w.sortie == CABLE.id


def test_reste_sans_note_jamais_pris_pour_un_choix(monkeypatch):
    w = Audio(monkeypatch, refus=0)
    w.pid, w.sortie = 7, CABLE.id
    _routeur()[0].tour()
    assert sc.rendre(7) and w.sortie == ""


def test_sortie_d_origine_debranchee_rendu_par_defaut(monkeypatch):
    from iretro import routage_audio
    w = Audio(monkeypatch, refus=0)
    w.pid, w.sortie = 7, ECRAN.id
    _routeur()[0].tour()

    def sans_ecran(pid, sortie):
        if sortie == ECRAN.id:
            raise OSError("réglage refusé")
        w.sortie = sortie
    monkeypatch.setattr(routage_audio, "imposer", sans_ecran)
    assert sc.rendre(7) and w.sortie == ""


def test_reglage_d_avant_illisible_le_filmage_ne_s_entend_pas_pour_autant(monkeypatch):
    from iretro import routage_audio
    w, (r, _) = Audio(monkeypatch, refus=0), _routeur()
    monkeypatch.setattr(routage_audio, "lire", lambda pid: (_ for _ in ()).throw(OSError("lecture refusée")))
    w.pid = 7
    assert r.tour() == sc.ESSAI_S and w.appels == []
    r.vu_a -= sc.LECTURE_S
    ouverte = []
    monkeypatch.setattr(routage_audio, "a_une_session", lambda pid: bool(ouverte))
    assert r.tour() == sc.ESSAI_S and w.appels == []        # simulateur lent à ouvrir son son : sa sortie sera lisible
    ouverte.append(1)
    assert r.tour() == sc.CONTROLE_S and w.sortie == CABLE.id


def test_simulateur_ferme_avant_tout_son_rien_a_rendre(monkeypatch):
    w, (r, _) = Audio(monkeypatch, refus=99), _routeur()
    w.pid = 7
    r.tour()
    w.pid = None
    r.tour()
    assert not sc.doit_rendre(sc.lire_etat())


def test_simulateur_entendu_dans_les_enceintes_dit_et_repose_une_fois(monkeypatch):
    w, (r, messages) = Audio(monkeypatch, refus=0), _routeur()
    w.pid = 7
    r.tour()
    w.ailleurs = "Haut-parleurs"
    r.tour(), r.tour()
    assert w.appels == [CABLE.id, "", CABLE.id] and sum("Haut-parleurs" in m for m in messages) == 1


def test_routeur_en_retard_ne_repose_rien_apres_la_fin(monkeypatch):
    """Sorties audio lentes à lister : le fil finit après la remise. Il renverrait sinon le simulateur sur le
    câble, sans note pour le réparer : plus de son à la prochaine course."""
    w, (r, _) = Audio(monkeypatch, refus=0), _routeur()
    w.pid = 7
    r.tour()
    w.ailleurs = "Haut-parleurs"
    r.arret.set()
    w.sortie, avant = "", len(w.appels)                                   # `lacher` l'a rendu entre-temps
    sc._effacer_etat()
    r.tour(), r.tour()
    assert w.sortie == "" and len(w.appels) == avant and sc.lire_etat() is None
