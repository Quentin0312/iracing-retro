"""Le serveur démarré et arrêté par la fenêtre de l'appli (docs/installation.md, section 2)."""
import json
import threading

from iretro import server


def test_port_pris_un_autre_libre_si_demande(tmp_path):
    premier = server.make_server(tmp_path, 0)
    pris = premier.server_address[1]
    try:
        try:
            server.bind(tmp_path, pris)
            raise AssertionError("le port pris aurait dû être refusé")
        except OSError:
            pass
        second = server.bind(tmp_path, pris, fallback=True)
        assert second.server_address[1] not in (0, pris)
        second.server_close()
    finally:
        premier.server_close()


def test_ligne_prete_donne_le_port(tmp_path):
    srv = server.make_server(tmp_path, 0)
    try:
        doc = json.loads(server.ready_line(srv))
        port = srv.server_address[1]
        assert doc["ready"] is True and doc["port"] == port and doc["url"] == f"http://127.0.0.1:{port}/"
        assert "version" in doc
    finally:
        srv.server_close()


def test_s_arrete_quand_la_fenetre_disparait(tmp_path):
    srv = server.make_server(tmp_path, 0)
    tourne = threading.Thread(target=srv.serve_forever, daemon=True)
    tourne.start()
    fin = threading.Event()
    surveillant = server.watch_parent(srv, 12345, wait=fin.wait)
    fin.set()
    surveillant.join(timeout=5)
    tourne.join(timeout=5)
    srv.server_close()
    assert not tourne.is_alive()


def test_journal_dans_les_sorties_et_rotation(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "JOURNAL_MAX", 10)
    with server.open_journal(tmp_path) as f:
        f.write("x" * 20 + "\n")
    with server.open_journal(tmp_path) as f:
        f.write("nouveau\n")
    logs = tmp_path / "logs"
    assert (logs / "serveur.1.log").read_text(encoding="utf-8").startswith("x")
    assert (logs / "serveur.log").read_text(encoding="utf-8") == "nouveau\n"


def test_surveillance_du_vrai_processus_parent(tmp_path):
    """Un vrai processus qui se termine : la surveillance rend la main (handle sous Windows)."""
    import subprocess
    import sys
    enfant = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.5)"])
    attendre = server.parent_watcher(enfant.pid, interval_s=0.05)
    t = threading.Thread(target=attendre, daemon=True)
    t.start()
    enfant.wait()
    t.join(timeout=10)
    assert not t.is_alive()


def test_aucun_autre_site_ne_lit_le_serveur(tmp_path):
    """Pas d'en-tête CORS ; adresse autre que la machine refusée ; origine « null » refusée."""
    import urllib.error
    import urllib.request
    srv = server.make_server(tmp_path, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        with urllib.request.urlopen(f"{base}/api/races") as r:
            assert r.status == 200 and r.headers.get("Access-Control-Allow-Origin") is None
        autre = urllib.request.Request(f"{base}/api/races", headers={"Host": "pirate.example:80"})
        try:
            urllib.request.urlopen(autre)
            raise AssertionError("Host étranger accepté")
        except urllib.error.HTTPError as e:
            assert e.code == 403
        nul = urllib.request.Request(f"{base}/api/analyses/run", data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json", "Origin": "null"})
        try:
            urllib.request.urlopen(nul)
            raise AssertionError("origine null acceptée")
        except urllib.error.HTTPError as e:
            assert e.code == 403
    finally:
        srv.shutdown()
        srv.server_close()


def test_connexion_abandonnee_hors_du_journal(capsys):
    """Une lecture de vidéo coupée par la fenêtre (connexion abandonnée) n'écrit rien dans le journal ;
    une vraie erreur, si."""
    from iretro.server import LocalServer

    def erreur(exc):
        try:
            raise exc
        except Exception:
            LocalServer.handle_error(object.__new__(LocalServer), None, ("127.0.0.1", 1))
        return capsys.readouterr().err

    assert erreur(ConnectionAbortedError(10053, "abandonnée")) == ""
    assert erreur(ConnectionResetError()) == ""
    assert erreur(BrokenPipeError()) == ""
    assert "ValueError" in erreur(ValueError("vraie erreur"))
