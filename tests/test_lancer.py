"""Lanceur de l'appli : démarrage détaché, état, arrêt, refus si un port est pris."""
import json
import socket
import sys
import time

import pytest

from iretro import lancer


@pytest.fixture
def sorties(tmp_path, monkeypatch):
    monkeypatch.setattr(lancer, "fichier_etat", lambda: tmp_path / "etat" / "lanceur.json")
    monkeypatch.setattr(lancer, "dossier_logs", lambda: tmp_path / "logs")
    return tmp_path


def dormir(sorties, nom):
    return lancer.lancer_cache([sys.executable, "-c", "import time; time.sleep(60)"], sorties, sorties / "logs" / nom)


def test_port_pris():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        assert lancer.port_pris(port)
    assert not lancer.port_pris(port)


def test_etat_perime_est_ignore(sorties):
    f = lancer.fichier_etat()
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"serveur": {"pid": 2**22 + 123}, "appli": {"pid": 2**22 + 124}}))
    assert lancer.lire_etat() is None
    assert not f.exists()


def test_etat_illisible_est_ignore(sorties):
    f = lancer.fichier_etat()
    f.parent.mkdir(parents=True)
    f.write_text("pas du json")
    assert lancer.lire_etat() is None


def test_arreter_ferme_ce_qui_tourne(sorties):
    a, b = dormir(sorties, "a.log"), dormir(sorties, "b.log")
    assert lancer.vivant(a) and lancer.vivant(b)
    f = lancer.fichier_etat()
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"serveur": {"pid": a}, "appli": {"pid": b}}))
    assert lancer.lire_etat() is not None
    assert lancer.arreter() is True
    fin = time.monotonic() + 5
    while (lancer.vivant(a) or lancer.vivant(b)) and time.monotonic() < fin:
        time.sleep(0.1)
    assert not lancer.vivant(a) and not lancer.vivant(b)
    assert lancer.arreter() is False


def test_refuse_si_port_pris(sorties, monkeypatch):
    monkeypatch.setattr(lancer, "port_pris", lambda port: True)
    monkeypatch.setattr(lancer, "serveur_iretro", lambda port: False)
    with pytest.raises(lancer.ErreurLancement, match="déjà utilisé"):
        lancer.demarrer(ouvrir=False)


def test_node_manquant(sorties, monkeypatch):
    monkeypatch.setattr(lancer, "port_pris", lambda port: False)
    monkeypatch.setattr(lancer.shutil, "which", lambda nom: None)
    with pytest.raises(lancer.ErreurLancement, match="Node"):
        lancer.demarrer(ouvrir=False)


def test_port_pris_en_ipv6():
    """Vite écoute `localhost` sur ::1 seulement sous Windows : le port doit compter comme pris."""
    if not socket.has_ipv6:
        pytest.skip("pas d'IPv6")
    try:
        s = socket.socket(socket.AF_INET6)
        s.bind(("::1", 0))
    except OSError:
        pytest.skip("pas d'IPv6")
    with s:
        s.listen()
        port = s.getsockname()[1]
        assert lancer.port_pris(port)
    assert not lancer.port_pris(port)


def test_serveur_deja_lance_a_part(sorties, monkeypatch):
    monkeypatch.setattr(lancer, "port_pris", lambda port: True)
    monkeypatch.setattr(lancer, "serveur_iretro", lambda port: True)
    with pytest.raises(lancer.ErreurLancement, match="tourne déjà à part"):
        lancer.demarrer(ouvrir=False)
