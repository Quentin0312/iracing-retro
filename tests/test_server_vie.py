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
    vivant = iter([True, False])
    surveillant = server.watch_parent(srv, 12345, interval_s=0.01, alive=lambda pid: next(vivant))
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
