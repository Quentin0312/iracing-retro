"""Allumage du PC à distance (docs/allumage-a-distance.md) : le hub du VPS, l'agent du PC, l'extinction, et la
chaîne entière avec le vrai programme de l'ESP32 compilé pour cette machine."""
import http.client
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

from iretro import batch_state
from iretro.config import ErreurConfig, user_file, write_setting
from iretro.media import media_file
from iretro.planification import PlanificationError, current_user, register
from iretro.remote_pc import agent as ag
from iretro.remote_pc import boot, hub as hb, power

FIRMWARE = Path(__file__).resolve().parent.parent / "firmware" / "atom-wake"
TOKENS = {("pc", "jeton-pc"), ("relay", "jeton-atom")}
MAC = "02:00:5E:00:53:01"
VIDEO = "videos/course 1/course_entiere.mp4"


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def vps():
    """Le serveur du VPS réduit à ce que le hub lui demande."""
    hub = hb.WakeHub(lambda role, token: (role, token) in TOKENS)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def _do(self):
            path = unquote(urlsplit(self.path).path)
            if path.startswith("/media/"):
                return hub.media(self, path.removeprefix("/media/"))
            if not hb.route(hub, self, self.command, path):
                self.send_error(404)

        do_GET = do_HEAD = do_POST = _do

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request, client_address):
            pass

    server = Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    server.hub = hub
    yield server
    server.shutdown()
    server.server_close()


def ask(server, method, path, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
    try:
        conn.request(method, path, headers=headers or {})
        r = conn.getresponse()
        return r.status, r.headers, r.read()
    finally:
        conn.close()


def wait_for(condition, limit_s=15.0):
    end = time.monotonic() + limit_s
    while not condition():
        assert time.monotonic() < end, "rien au bout du délai"
        time.sleep(0.02)


@pytest.fixture
def data(tmp_path):
    """Une vidéo de plus de deux morceaux, et un fichier qui ne doit jamais sortir."""
    video = tmp_path / VIDEO
    video.parent.mkdir(parents=True)
    video.write_bytes(random.Random(1).randbytes(2 * hb.CHUNK + 12345))
    (tmp_path / "secret.toml").write_text("jeton", encoding="utf-8")
    return tmp_path


@pytest.fixture
def start_agent(vps, data):
    agents = []

    def start(**options):
        options = {"in_use": lambda: False, "analysing": lambda root: False, "uptime_s": lambda: 30.0,
                   "keep_awake": lambda on: None, "shut_down": lambda: True, "say": lambda m: None, **options}
        a = ag.Agent(f"http://127.0.0.1:{vps.server_address[1]}", "jeton-pc", lambda: data, **options)
        threading.Thread(target=a.run, daemon=True).start()
        agents.append(a)
        return a
    yield start
    for a in agents:
        a.stop()


# ---------------------------------------------------------------- état
def make_hub():
    clock = Clock()
    return hb.WakeHub(lambda role, token: True, clock=clock), clock


def test_du_reveil_a_l_extinction():
    hub, clock = make_hub()
    assert hub.state() == {"state": "off", "since": None, "relay_online": False, "eta_s": None}
    assert hub.relay_wait(0) is False
    assert hub.state()["relay_online"] is True
    assert hub.wake()["state"] == "waking"
    assert hub.relay_wait(0) is True
    assert hub.relay_wait(0) is False                      # pas en rafale
    clock.t += hb.RESEND_S
    assert hub.relay_wait(0) is True                       # le PC ne répond pas : renvoyé
    clock.t += 25
    assert hub.pc_wait(0)[0] == {"woken": True, "idle_s": 40.0, "job": None}
    assert hub.state()["state"] == "on" and hub.relay_wait(0) is False
    hub.pc_bye(0)
    assert hub.state()["state"] == "stopping"
    clock.t += hb.STOPPING_S
    assert hub.state()["state"] == "off" and hub.state()["eta_s"] == 40
    hub.wake()
    clock.t += 10
    assert hub.state()["eta_s"] == 30


def test_pc_allume_a_la_main_pas_reveille_par_nous():
    hub, clock = make_hub()
    assert hub.pc_wait(0)[0]["woken"] is False
    assert hub.wake()["state"] == "on" and hub.relay_wait(0) is False
    clock.t += hb.PC_SILENT_S
    assert hub.state()["state"] == "off"


def test_reveil_sans_reponse_puis_nouvel_essai():
    hub, clock = make_hub()
    hub.wake()
    clock.t += hb.START_MAX_S
    assert hub.state()["state"] == "failed" and hub.relay_wait(0) is False
    assert hub.wake()["state"] == "waking" and hub.relay_wait(0) is True


def test_reveil_demande_pendant_que_le_pc_s_eteint():
    hub, _ = make_hub()
    hub.pc_wait(0)
    hub.pc_bye(0)
    assert hub.wake()["state"] == "waking" and hub.relay_wait(0) is True


def test_quelqu_un_revient_au_moment_de_l_extinction():
    hub, clock = make_hub()
    hub.pc_wait(0)
    hub.watching()
    clock.t += 10
    assert hub.pc_bye(900) is False and hub.state()["state"] == "on"
    clock.t += 890
    hub.pc_wait(0)
    assert hub.pc_bye(900) is True and hub.state()["state"] == "stopping"


def test_since_est_l_heure_du_changement():
    clock = Clock()
    epoch = datetime(2026, 12, 24, 20, 0, tzinfo=UTC)
    hub = hb.WakeHub(lambda role, token: True, clock=clock, now=lambda: epoch + timedelta(seconds=clock.t - 1000))
    hub.pc_wait(0)
    clock.t += 30
    hub.pc_wait(0)                                         # personne n'a encore ouvert la page
    assert hub.state()["since"] == "2026-12-24T20:00:00+00:00"
    clock.t += 100
    assert hub.state()["state"] == "off" and hub.state()["since"] == "2026-12-24T20:01:10+00:00"
    hub.wake()
    assert hub.state()["since"] == "2026-12-24T20:02:10+00:00"


def test_l_ordre_part_des_que_la_page_le_demande():
    hub = hb.WakeHub(lambda role, token: True)
    got = []
    t = threading.Thread(target=lambda: got.append(hub.relay_wait(20)))
    t.start()
    hub.wake()
    t.join(timeout=5)
    assert got == [True]


# ---------------------------------------------------------------- jetons
@pytest.mark.parametrize(("path", "token"), [
    ("/device/wake", None), ("/device/wake", "faux"), ("/device/wake", "jeton-pc"),
    ("/device/pc/next", "jeton-atom"), ("/device/pc/bye", None), ("/device/autre", "jeton-atom")])
def test_jeton_exige_et_propre_a_chaque_role(vps, path, token):
    method = "POST" if path.endswith("bye") else "GET"
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    assert ask(vps, method, path, headers)[0] == 401
    assert vps.hub.state()["relay_online"] is False


def test_adresses_du_hub(vps):
    status, _, body = ask(vps, "GET", "/device/wake?wait=0", {"Authorization": "Bearer jeton-atom"})
    assert (status, body) == (200, b"wait\n")
    assert json.loads(ask(vps, "POST", "/api/pc/wake")[2])["state"] == "waking"
    assert json.loads(ask(vps, "GET", "/api/pc")[2])["state"] == "waking"
    assert ask(vps, "GET", "/api/races")[0] == 404         # pas au hub


# ---------------------------------------------------------------- vidéos
def test_video_par_morceaux(vps, data, start_agent):
    whole = (data / VIDEO).read_bytes()
    url = "/media/videos/course%201/course_entiere.mp4"
    status, _, body = ask(vps, "GET", url)
    assert status == 503 and "error" in json.loads(body)
    start_agent()
    wait_for(lambda: vps.hub.state()["state"] == "on")

    status, headers, body = ask(vps, "GET", url)
    assert status == 200 and body == whole and headers["Content-Type"] == "video/mp4"
    status, headers, body = ask(vps, "GET", url, {"Range": "bytes=100-"})
    assert status == 206 and body == whole[100:]
    assert headers["Content-Range"] == f"bytes 100-{len(whole) - 1}/{len(whole)}"
    middle = hb.CHUNK
    assert ask(vps, "GET", url, {"Range": f"bytes={middle - 5}-{middle + 4}"})[2] == whole[middle - 5:middle + 5]
    assert ask(vps, "GET", url, {"Range": "bytes=-10"})[2] == whole[-10:]
    status, headers, _ = ask(vps, "GET", url, {"Range": f"bytes={len(whole)}-"})
    assert status == 416 and headers["Content-Range"] == f"bytes */{len(whole)}"
    status, headers, body = ask(vps, "HEAD", url)
    assert status == 200 and int(headers["Content-Length"]) == len(whole) and body == b""


@pytest.mark.parametrize("path", ["secret.toml", "../secret.mp4", "/etc/passwd", "videos/absente.mp4", "videos"])
def test_rien_d_autre_que_les_videos_ne_sort(vps, start_agent, path):
    start_agent()
    wait_for(lambda: vps.hub.state()["state"] == "on")
    assert ask(vps, "GET", f"/media/{path}")[0] == 404


@pytest.mark.parametrize("path", [
    "//machine/partage/x.mp4", "\\\\machine\\partage\\x.mp4", "/\\machine/partage/x.mp4", "//./pipe/x.mp4", "//?/C:/x.mp4",
    "C:/x.mp4", "C:x.mp4", "/x.mp4", "videos/../../x.mp4", "videos\\..\\..\\x.mp4", "videos/x.mp4:y.mp4"])
def test_un_chemin_qui_sort_est_refuse_sans_etre_cherche(data, monkeypatch, path):
    """Chercher un partage réseau suffirait : Windows appellerait cette machine et s'y présenterait."""
    for look in ("resolve", "is_file", "stat"):
        monkeypatch.setattr(Path, look, lambda *a, **k: pytest.fail("cherché sur le disque"))
    assert media_file(data, path) is None


def test_saut_dans_la_video_ne_bloque_pas_la_suite(vps, data, start_agent):
    start_agent()
    wait_for(lambda: vps.hub.state()["state"] == "on")
    for _ in range(12):            # plus de sauts que de fils de l'agent
        s = socket.create_connection(vps.server_address)
        s.sendall(b"GET /media/videos/course%201/course_entiere.mp4 HTTP/1.1\r\nHost: x\r\nRange: bytes=0-\r\n\r\n")
        s.recv(1000)
        s.close()
    assert ask(vps, "GET", "/media/videos/course%201/course_entiere.mp4", {"Range": "bytes=0-9"})[0] == 206
    wait_for(lambda: not vps.hub._running and not vps.hub._jobs)


def test_attente_morte_apres_une_coupure(vps, start_agent, monkeypatch):
    """Une vieille connexion du PC, coupée sans que le VPS le sache, a pris le morceau : un fil vivant le reçoit."""
    monkeypatch.setattr(hb, "REOFFER_S", 0.3)
    vps.hub.pc_wait(0)
    lost = []
    t = threading.Thread(target=lambda: lost.append(vps.hub.pc_wait(10)[1]))
    t.start()
    got = []
    viewer = threading.Thread(target=lambda: got.append(ask(vps, "GET", "/media/videos/course%201/course_entiere.mp4",
                                                          {"Range": "bytes=0-9"})[0]))
    wait_for(lambda: vps.hub._polls)
    viewer.start()
    t.join(timeout=5)
    assert lost[0] is not None
    start_agent()
    viewer.join(timeout=10)
    assert got == [206]


def test_le_pc_ne_peut_faire_passer_une_video_pour_une_page(vps):
    """Ce qu'annonce le PC ne devient pas une page de la même adresse, avec ses droits."""
    head, answered = {"Authorization": "Bearer jeton-pc"}, []
    vps.hub.pc_wait(0)
    t = threading.Thread(target=lambda: answered.append(ask(vps, "HEAD", "/media/x.mp4")[1]["Content-Type"]), daemon=True)
    t.start()
    job = json.loads(ask(vps, "GET", "/device/pc/next?wait=10", head)[2])["job"]
    ask(vps, "POST", "/device/pc/answer", {**head, "Content-Length": "0", "X-Job": str(job["id"]), "X-Status": "200", "X-Size": "5",
                                           "X-Type": "text/html"})
    t.join(10)
    assert answered == ["application/octet-stream"]


def test_pc_muet_en_route_coupe_la_reponse(vps, monkeypatch):
    """Le PC promet un morceau puis disparaît : la réponse s'arrête, elle n'est jamais complétée par du faux."""
    monkeypatch.setattr(hb, "ANSWER_S", 0.5)
    auth = {"Authorization": "Bearer jeton-pc"}
    vps.hub.pc_wait(0)
    got = []
    t = threading.Thread(target=lambda: got.append(ask(vps, "GET", "/media/a.mp4")[0]))
    t.start()
    doc = json.loads(ask(vps, "GET", "/device/pc/next?wait=5", auth)[2])
    assert doc["job"] == {"id": 1, "path": "a.mp4", "start": 0, "length": 0}
    t.join(timeout=5)
    assert got == [503]
    late = {**auth, "X-Job": "1", "X-Status": "200", "X-Size": "5"}
    assert ask(vps, "POST", "/device/pc/answer", late)[0] == 410


# ---------------------------------------------------------------- extinction
def make_agent(clock, tmp_path, **options):
    log = []
    options = {"extinction": True, "delay_s": 900.0, "in_use": lambda: False, "analysing": lambda root: False,
               "uptime_s": lambda: 60.0, "keep_awake": lambda on: log.append(on), "shut_down": lambda: log.append("éteint") or True,
               "say": lambda m: None, **options}
    # Port 9 de la machine : personne n'écoute, l'au revoir échoue et ne doit rien empêcher.
    return ag.Agent("http://127.0.0.1:9", "x", lambda: tmp_path, clock=clock, **options), log


def test_s_eteint_quand_plus_personne_ne_regarde(tmp_path):
    clock = Clock()
    a, log = make_agent(clock, tmp_path)
    a._learn({"woken": True, "idle_s": 0})
    clock.t += 800
    assert not a.tick() and log == [True]                  # tenu éveillé tant qu'on regarde
    a._learn({"woken": False, "idle_s": 5})                # le VPS a redémarré : il a oublié, pas l'agent
    clock.t += 890
    assert not a.tick()
    clock.t += 10
    assert a.tick() and log[-2:] == [False, "éteint"]


def test_le_vps_retient_le_pc_si_quelqu_un_revient(vps, tmp_path):
    a = ag.Agent(f"http://127.0.0.1:{vps.server_address[1]}", "jeton-pc", lambda: tmp_path, extinction=True, delay_s=0.0,
                 in_use=lambda: False, analysing=lambda root: False, uptime_s=lambda: 60.0, keep_awake=lambda on: None,
                 shut_down=lambda: pytest.fail("éteint alors que quelqu'un regarde"), say=lambda m: None)
    a._learn({"woken": True, "idle_s": 1000})              # ce que le PC croit encore
    a._delay_s = 900.0
    a._started -= 1000
    vps.hub.watching()
    assert not a.tick() and not a._leaving.is_set()


@pytest.mark.parametrize("option", [
    {"extinction": False}, {"in_use": lambda: True}, {"analysing": lambda root: True},
    {"uptime_s": lambda: power.FRESH_BOOT_S}])
def test_reste_allume(tmp_path, option):
    clock = Clock()
    a, log = make_agent(clock, tmp_path, **option)
    a._learn({"woken": True, "idle_s": 0})
    clock.t += 5000
    assert not a.tick() and "éteint" not in log


def test_reste_allume_si_personne_ne_l_a_reveille(tmp_path):
    clock = Clock()
    a, log = make_agent(clock, tmp_path)
    a._learn({"woken": False, "idle_s": None})
    clock.t += 5000
    assert not a.tick() and log == [False]


def test_arret_refuse_par_windows_reessaye_plus_tard(tmp_path):
    clock = Clock()
    tries = []
    a, _ = make_agent(clock, tmp_path, shut_down=lambda: bool(tries.append(1)))
    a._learn({"woken": True, "idle_s": 0})
    clock.t += 1000
    assert not a.tick() and not a.tick() and len(tries) == 1
    assert not a._leaving.is_set()                         # la vidéo repasse
    clock.t += ag.SHUTDOWN_RETRY_S
    a.tick()
    assert len(tries) == 2


def test_analyse_en_cours_vue_par_le_verrou_du_lot(tmp_path):
    assert power.analysing(tmp_path) is False
    with batch_state.Lock(tmp_path / "lot"):
        assert power.analysing(tmp_path) is True


@pytest.mark.windows
def test_session_windows_lue():
    assert isinstance(power.in_use(), bool) and all(isinstance(u, str) for u in power._session_users())
    assert power.uptime_s() > 0
    power.keep_awake(True)
    power.keep_awake(False)


# ---------------------------------------------------------------- réglages, tâche
@pytest.mark.parametrize("address", ["http://exemple.fr", "exemple.fr", "ftp://exemple.fr", "https://"])
def test_jeton_jamais_en_clair(address):
    with pytest.raises(ErreurConfig):
        ag.link_address(address)


def test_adresse():
    assert ag.link_address("https://exemple.fr/courses/") == (True, "exemple.fr", 443, "/courses")


def test_sans_reglage_rien_ne_tourne(capsys):
    assert ag.main() == 0
    assert "rien à faire" in capsys.readouterr().out


def test_les_reglages_changes_comptent_tout_de_suite(vps, data, tmp_path, monkeypatch):
    """Un jeton refait est repris sans redémarrer le PC ; un PC délié ne répond plus, et l'agent s'arrête."""
    monkeypatch.setenv("IRETRO_CONFIG_DIR", str(tmp_path / "reglages"))
    monkeypatch.setenv("IRETRO_DIR", str(data))
    monkeypatch.setattr(ag, "TICK_S", 0.05)
    monkeypatch.setattr(ag, "POLL_S", 0.2)
    write_setting("reveil", "adresse", f"http://127.0.0.1:{vps.server_address[1]}")
    write_setting("reveil", "jeton", "ancien-jeton")
    ended = []
    t = threading.Thread(target=lambda: ended.append(ag.main()), daemon=True)
    t.start()
    log = data / "logs" / "reveil.log"
    wait_for(lambda: log.is_file() and "jeton refusé" in log.read_text(encoding="utf-8"))
    write_setting("reveil", "jeton", "jeton-pc")
    wait_for(lambda: vps.hub.state()["state"] == "on")
    write_setting("reveil", "jeton", None)
    t.join(10)
    assert ended == [0]


def test_un_changement_de_reglages_garde_le_reveil(tmp_path, monkeypatch):
    """Allumé à distance puis relié avec un nouveau jeton, le PC s'éteindra encore tout seul."""
    monkeypatch.setenv("IRETRO_CONFIG_DIR", str(tmp_path))
    write_setting("reveil", "adresse", "https://retro.exemple.fr")
    write_setting("reveil", "jeton", "jeton-pc")
    before = []

    class Agent:
        def __init__(self, *_, woken, **__):
            before.append(woken)
            self.woken = True               # le VPS vient de le dire

        def run(self):
            return len(before) == 2         # réglages changés, puis extinction
    monkeypatch.setattr(ag, "Agent", Agent)
    monkeypatch.setattr(ag, "journal", lambda _: None)
    assert ag.main() == 0 and before == [False, True]


def test_tache_au_demarrage_sans_session():
    root = ET.fromstring(boot.task_xml("PC\\A & B", "S-1-5-21-1-2", executable="C:\\appli\\python.exe", workdir=Path("code")))
    ns = {"t": boot.TASK_NS}
    assert root.find("t:Triggers/t:BootTrigger", ns) is not None
    assert root.findtext(".//t:LogonType", namespaces=ns) == "S4U"
    assert root.findtext(".//t:RunLevel", namespaces=ns) == "LeastPrivilege"
    assert root.findtext(".//t:UserId", namespaces=ns) == "PC\\A & B"
    assert root.findtext(".//t:Arguments", namespaces=ns) == "-m iretro.remote_pc.agent"
    assert root.findtext(".//t:ExecutionTimeLimit", namespaces=ns) == "PT0S"
    assert "(A;;FA;;;S-1-5-21-1-2)" in root.findtext(".//t:SecurityDescriptor", namespaces=ns)


def test_identifiant_du_compte():
    assert boot.parse_sid('"pc\\quelqu\'un","S-1-5-21-10-20-30-1001"\n') == "S-1-5-21-10-20-30-1001"
    with pytest.raises(PlanificationError):
        boot.parse_sid("")


def test_l_installateur_vise_la_meme_tache():
    script = (FIRMWARE.parent.parent / "app" / "installer.nsh").read_text(encoding="utf-8-sig")
    assert script.count(f'"{boot.TASK_NAME}"') == 4


@pytest.mark.windows
@pytest.mark.skipif(os.environ.get("IRETRO_CI") != "1", reason="crée une vraie tâche Windows : en CI seulement")
def test_vraie_tache_windows(vps, data, tmp_path):
    """La vraie tâche, sans session ouverte (« S4U ») : elle relie ce PC au VPS et sert une vidéo, elle a le droit
    d'éteindre le PC, et l'installateur, qui n'est pas administrateur, peut l'arrêter et la supprimer."""
    settings = user_file({**os.environ, "IRETRO_CONFIG_DIR": ""})      # le vrai : la tâche n'hérite pas de l'environnement
    assert not settings.exists()
    rights = tmp_path / "droits.txt"
    open_dir = settings.parent / "essai"       # tmp_path est fermé à un compte sans droits d'administrateur (Python 3.14)

    def tasks(*args):
        return subprocess.run(["schtasks", *args], capture_output=True, text=True, errors="replace")

    def as_user(line):
        """Sans les droits d'administrateur du compte de la CI (« utilisateur de base »)."""
        done = open_dir / f"fait-{len(line)}.txt"
        script = open_dir / f"fait-{len(line)}.cmd"
        script.write_text(f"@{line} > \"{done}.tmp\" 2>&1\n@>> \"{done}.tmp\" echo %errorlevel%\n@move \"{done}.tmp\" \"{done}\"\n",
                          encoding="utf-8")
        ran = subprocess.run(["runas", "/trustlevel:0x20000", f'cmd /c "{script}"'], capture_output=True, timeout=30)
        try:
            wait_for(done.exists, 30)
        except AssertionError:
            raise AssertionError(f"{ran}, {[(f.name, f.read_bytes()) for f in open_dir.iterdir()]}") from None
        out = done.read_text(encoding="utf-8", errors="replace")
        assert out.split()[-1] == "0", out

    open_dir.mkdir(parents=True)
    settings.write_text(f"[dossiers]\nsorties = '{data}'\n[reveil]\nadresse = 'http://127.0.0.1:{vps.server_address[1]}'\n"
                        "jeton = 'jeton-pc'\n", encoding="utf-8")
    probe = boot.TASK_NAME + " essai"
    xml = boot.task_xml(current_user(), boot.current_sid())
    try:
        command = re.sub(r"<Command>.*</Arguments>", lambda m: "<Command>cmd.exe</Command><Arguments>/c whoami /priv &gt; "
                         f'"{rights}.tmp" &amp; move "{rights}.tmp" "{rights}"</Arguments>', xml, flags=re.S)
        assert register(probe, command) == 0 and tasks("/Run", "/TN", probe).returncode == 0
        wait_for(rights.exists, 30)
        assert "SeShutdownPrivilege" in rights.read_text(encoding="utf-8", errors="replace")

        assert register(boot.TASK_NAME, xml) == 0
        as_user(f'schtasks /Run /TN "{boot.TASK_NAME}"')
        wait_for(lambda: vps.hub.state()["state"] == "on", 60)
        assert ask(vps, "GET", "/media/videos/course%201/course_entiere.mp4")[2] == (data / VIDEO).read_bytes()
        as_user(f'schtasks /End /TN "{boot.TASK_NAME}"')
        wait_for(lambda: vps.hub.state()["state"] == "off", 60)      # plus aucun agent n'appelle
        as_user(f'schtasks /Delete /F /TN "{boot.TASK_NAME}"')
        assert tasks("/Query", "/TN", boot.TASK_NAME).returncode != 0
    finally:
        for name in (probe, boot.TASK_NAME):
            tasks("/End", "/TN", name)
            tasks("/Delete", "/TN", name, "/F")
        settings.unlink()
        shutil.rmtree(open_dir)


# ---------------------------------------------------------------- ESP32
@pytest.fixture(scope="module")
def atom_sim(tmp_path_factory):
    """Le programme de l'Atom Lite, compilé pour cette machine."""
    gxx = shutil.which("g++")
    if sys.platform == "win32" or not gxx:
        pytest.skip("g++ sous Linux nécessaire")
    exe = tmp_path_factory.mktemp("atom") / "atom-sim"
    subprocess.run([gxx, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-o", str(exe), str(FIRMWARE / "sim" / "main.cpp")], check=True)
    return exe


def test_reglages_de_l_atom(atom_sim):
    lines = ["set ssid Ma Box 5G", "set password a b=c", "set mac 02-00-5e-00-53", "set mac 02-00-5e-00-53-01",
             "set url http://exemple.fr", "set url https://exemple.fr/", "set token abc", "set autre x", "bonjour"]
    out = subprocess.run([atom_sim, "--lines"], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True)
    assert out.stdout.split("\n")[:-1] == ["ok", "ok", "refuse", "ok", "refuse", "ok", "ok", "refuse", "refuse",
                                           "send=1 poll=1 url=https://exemple.fr password=a b=c"]


def test_chaine_entiere(vps, data, start_agent, atom_sim, monkeypatch):
    """PC éteint ; la page demande le réveil ; l'ESP32 envoie le paquet ; le PC démarre, sert la vidéo, puis
    s'éteint quand plus personne ne regarde ; un second réveil le rallume."""
    monkeypatch.setattr(ag, "TICK_S", 0.1)
    page = lambda method, path: json.loads(ask(vps, method, path)[2])  # noqa: E731
    pc = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    pc.bind(("127.0.0.1", 0))
    pc.settimeout(15)
    atom = subprocess.Popen([atom_sim, str(vps.server_address[1]), "jeton-atom", MAC, str(pc.getsockname()[1])],
                            stdout=subprocess.DEVNULL)
    try:
        wait_for(lambda: page("GET", "/api/pc")["relay_online"])
        assert page("GET", "/api/pc")["state"] == "off"
        for _ in range(2):
            page("POST", "/api/pc/wake")
            packet = pc.recv(1000)
            assert packet == b"\xff" * 6 + bytes.fromhex(MAC.replace(":", "")) * 16
            off = threading.Event()
            start_agent(extinction=True, delay_s=1.0, shut_down=lambda off=off: off.set() or True)
            wait_for(lambda: page("GET", "/api/pc")["state"] == "on")
            url = "/media/videos/course%201/course_entiere.mp4"
            assert ask(vps, "GET", url)[2] == (data / VIDEO).read_bytes()
            assert off.wait(15)
            assert page("GET", "/api/pc")["state"] in ("stopping", "off")
            pc.setblocking(False)
            while True:                # le même paquet est envoyé trois fois
                try:
                    pc.recv(1000)
                except BlockingIOError:
                    break
            pc.settimeout(15)
    finally:
        atom.kill()
        atom.wait()
        pc.close()
