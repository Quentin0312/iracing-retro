"""Le serveur démarré et arrêté par la fenêtre de l'appli (docs/installation.md, section 2)."""
import http.client
import json
import threading

import pytest

from iretro import batch_state, ecran_capture, server
from iretro.formats import COURSE, EVENTS, write_json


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


def test_ecran_virtuel_laisse_retire_au_lancement_sauf_pendant_un_lot(tmp_path, monkeypatch, capsys):
    appels = []
    monkeypatch.setattr(ecran_capture, "retirer_reste", lambda: appels.append(1))
    with batch_state.Lock(tmp_path / "lot"):
        server.remove_leftover_screen(tmp_path).join(timeout=5)
    assert appels == []
    server.remove_leftover_screen(tmp_path).join(timeout=5)
    assert appels == [1]
    monkeypatch.setattr(ecran_capture, "retirer_reste", lambda: 1 / 0)
    server.remove_leftover_screen(tmp_path).join(timeout=5)       # l'appli marche quand même, l'erreur est au journal
    assert "ZeroDivisionError" in capsys.readouterr().err


@pytest.mark.parametrize("args, attendu", [(["--parent", "1"], 1), ([], 0)])
def test_seule_la_fenetre_de_l_appli_retire_l_ecran(tmp_path, monkeypatch, args, attendu):
    appels = []
    monkeypatch.setattr(server.data_move, "recover", lambda say: None)
    monkeypatch.setattr(server, "watch_parent", lambda srv, pid: None)
    monkeypatch.setattr(server, "remove_leftover_screen", appels.append)
    monkeypatch.setattr(server.LocalServer, "serve_forever", lambda self: None)
    assert server.main(["--port", "0", "--dossier", str(tmp_path), *args]) == 0
    assert len(appels) == attendu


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


# ---------------------------------------------------------------- données abîmées

@pytest.fixture()
def abimee(tmp_path):
    """Un serveur sur une course au bon format, mais au contenu abîmé (`voitures` n'est pas une liste)."""
    folder = tmp_path / "courses" / "abimee"
    folder.mkdir(parents=True)
    write_json(COURSE.path(folder), {"format": COURSE.name, "version": COURSE.version, "id": "abimee", "voitures": 3})
    write_json(EVENTS.path(folder), {"format": EVENTS.name, "version": EVENTS.version, "events": 3})
    (tmp_path / "videos").mkdir()
    (tmp_path / "videos" / "x.mp4").write_bytes(b"v" * 100)
    srv = server.make_server(tmp_path, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
    srv.shutdown()
    srv.server_close()


def demander(connexion, methode: str, adresse: str, corps: dict | None = None) -> tuple[int, dict]:
    connexion.request(methode, adresse, json.dumps(corps) if corps is not None else None, {"Content-Type": "application/json"})
    reponse = connexion.getresponse()
    return reponse.status, json.loads(reponse.read())


@pytest.mark.parametrize("methode, adresse, corps", [
    ("GET", "/api/races/abimee", None),
    ("GET", "/api/moments", None),
    ("POST", "/api/moments/favorite", {"id": "abimee/e01", "favorite": True}),
])
def test_donnees_abimees_repondent_une_erreur_et_non_une_coupure(abimee, capsys, methode, adresse, corps):
    statut, reponse = demander(abimee, methode, adresse, corps)
    assert statut == 500 and reponse == {"error": "L'action a échoué." if methode == "POST" else "Données illisibles."}
    assert "Traceback" in capsys.readouterr().err    # le détail est dans le journal
    assert demander(abimee, "GET", "/api/races")[0] == 200   # le serveur continue


def test_panne_en_pleine_video_coupe_sans_ecrire_dedans(abimee, monkeypatch):
    """La réponse est commencée : une erreur JSON ajoutée au milieu passerait pour des octets de la vidéo."""
    def lire(self, target, content_type):
        self._headers(200, content_type, 100)
        self.wfile.write(b"v" * 10)
        raise RuntimeError("disque débranché")
    monkeypatch.setattr(server.Handler, "_file", lire)
    abimee.request("GET", "/media/videos/x.mp4")
    with pytest.raises(http.client.IncompleteRead) as coupure:
        abimee.getresponse().read()
    assert coupure.value.partial == b"v" * 10


def test_journal_impossible_a_ecrire_repond_quand_meme(abimee, monkeypatch):
    class DisquePlein:
        def write(self, _):
            raise OSError(28, "plus de place")
        flush = write
    monkeypatch.setattr(server.sys, "stderr", DisquePlein())
    assert demander(abimee, "GET", "/api/races/abimee")[0] == 500
