"""Accès à distance, côté VPS : qui entre, ce qui est servi, les étoiles."""
import gzip
import hashlib
import http.client
import json
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import pytest
from jsonschema import Draft202012Validator

from iretro.formats import PUBLICATION, SCHEMAS_DIR
from iretro.remote import access, admin, server
from iretro.remote.access import BROWSER, SEEN_EVERY_S, SESSION_S, Access, Throttle, random_password
from iretro.remote.store import Store, StoreError
from iretro.remote_pc import agent

PASSWORD = "un mot de passe long"
MOMENT = {"id": "course/e01", "race": "course", "type": "overtake", "peak_s": 100.5, "opponent_car_idx": 3, "favorite": False,
          "video": {"path": "courses/course/course_entiere.mp4", "start_s": 96, "end_s": 108}, "image": "posters/course/e01.jpg"}


class Page:
    """Un navigateur minimal : il garde son cookie et ne suit pas les redirections."""

    def __init__(self, base):
        self.base, self.cookie = base, None

    def ask(self, method, path, body=None, headers=None):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        data = json.dumps(body).encode() if isinstance(body, dict) else body
        h = {"Content-Type": "application/json", **({"Cookie": self.cookie} if self.cookie else {}), **(headers or {})}
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            r = urllib.request.build_opener(NoRedirect).open(request, timeout=10)
        except urllib.error.HTTPError as e:
            r = e
        with r:
            content = r.read()
            if r.headers.get("Set-Cookie"):
                self.cookie = r.headers["Set-Cookie"].split(";")[0]
            if r.headers.get("Content-Encoding") == "gzip":
                content = gzip.decompress(content)
            return r.status, content, r.headers

    def json(self, method, path, body=None, headers=None):
        status, content, _ = self.ask(method, path, body, headers)
        return status, json.loads(content)

    def sign_in(self, password=PASSWORD):
        return self.json("POST", "/api/session", {"password": password})


def files_of(contents):
    """La fiche et le contenu de chaque fichier, comme le PC les prépare."""
    entries, by_sha = {}, {}
    for path, (kind, data) in contents.items():
        packed = gzip.compress(data, mtime=0)
        sha = hashlib.sha256(packed).hexdigest()
        entries[path], by_sha[sha] = {"sha256": sha, "type": kind, "gzip": True}, packed
    return entries, by_sha


def publication(moments=(MOMENT,), **more):
    contents = {"index.html": ("text/html; charset=utf-8", b"<html data-remote></html>"),
                "assets/app-1a2b.js": ("text/javascript; charset=utf-8", b"1"),
                "posters/course.jpg": ("image/jpeg", b"image"),
                "api/races": ("application/json; charset=utf-8", b'{"courses": []}'),
                "api/moments": ("application/json; charset=utf-8", json.dumps({"moments": list(moments)}).encode()), **more}
    entries, by_sha = files_of(contents)
    return {"format": "iretro.publication", "version": "1.0", "files": entries}, by_sha


@pytest.fixture()
def site(tmp_path):
    """Le serveur du VPS, une première publication faite avec le vrai échange."""
    access = Access(tmp_path)
    access.set_password(PASSWORD)
    srv = server.make_server(tmp_path, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    page = Page(f"http://127.0.0.1:{srv.server_address[1]}")
    page.pc = {"Authorization": f"Bearer {access.add('pc', 'PC fixe')}"}
    page.folder, page.server = tmp_path, srv
    page.publish = lambda doc, by_sha, stars_last=0: publish(page, doc, by_sha, stars_last)
    page.publish(*publication())
    yield page
    srv.shutdown()
    srv.server_close()


def publish(page, doc, by_sha, stars_last):
    status, plan = page.json("POST", "/sync/plan", {"publication": doc}, page.pc)
    assert status == 200, plan
    for sha in plan["files"]:
        assert page.ask("PUT", f"/sync/files/{sha}", by_sha[sha], page.pc)[0] == 200
    assert page.json("POST", "/sync/publish", {"publication": doc, "stars_last": stars_last}, page.pc)[0] == 200
    return plan


# ---------------------------------------------------------------- entrer

def test_sans_mot_de_passe_rien_de_personnel(site):
    for path in ("/api/races", "/api/moments", "/api/pc", "/media/posters/course.jpg", "/media/courses/x.mp4"):
        assert site.ask("GET", path)[0] == 401, path
    assert site.ask("GET", "/posters/course.jpg")[0] == 404
    assert site.ask("GET", "/api/session")[1] == b'{"signed_in":false}'
    assert site.ask("GET", "/moments")[1] == b"<html data-remote></html>"          # l'interface seule : l'écran de connexion
    assert site.ask("POST", "/api/moments/favorite", {"id": MOMENT["id"], "favorite": True})[0] == 401


def test_un_appareil_entre_une_fois_pour_toutes(site):
    status, _, headers = site.ask("POST", "/api/session", {"password": PASSWORD}, {"User-Agent": "Mozilla/5.0 (Linux; Android 15) Chrome/140 Safari/537"})
    assert status == 200
    assert all(x in headers["Set-Cookie"] for x in ("HttpOnly", "Secure", "SameSite=Strict", f"Max-Age={SESSION_S}"))
    assert site.json("GET", "/api/races") == (200, {"courses": []})
    assert site.json("GET", "/api/session")[1] == {"signed_in": True}
    phone = next(d for d in Access(site.folder).devices() if d["role"] == BROWSER)
    assert phone["name"] == "Chrome sur Android"
    assert Access(site.folder).revoke(phone["id"])                                  # téléphone perdu : retiré depuis le VPS
    assert site.ask("GET", "/api/races")[0] == 401


def test_les_mots_de_passe_devines_sont_freines(site):
    ici, ailleurs = {"X-Forwarded-For": "203.0.113.9"}, {"X-Forwarded-For": "203.0.113.9, 198.51.100.7"}
    assert [site.ask("POST", "/api/session", {"password": f"non {i}"}, ici)[0] for i in range(6)] == [401] * 5 + [429]
    assert site.ask("POST", "/api/session", {"password": PASSWORD}, ici)[0] == 429
    assert site.ask("POST", "/api/session", {"password": PASSWORD}, ailleurs)[0] == 200    # l'adresse ajoutée par le proxy fait foi


def test_le_frein_se_relache():
    t = Throttle()
    for i in range(5):
        assert t.attempt("a", now=i)
    assert not t.attempt("a", now=10) and t.attempt("b", now=10) and t.attempt("a", now=905)


def test_un_abonne_ipv6_compte_pour_une_adresse():
    """Il en a des milliards : en changer à chaque essai ne contourne pas le frein."""
    t = Throttle()
    assert [t.attempt(f"2001:db8:1:2:{i:x}::1", now=0) for i in range(1, 7)] == [True] * 5 + [False]
    assert t.attempt("2001:db8:1:3::1", now=0)                                      # un autre abonné
    for _ in range(5):
        t.attempt("203.0.113.9", now=0)
    assert not t.attempt("::ffff:203.0.113.9", now=0)                               # la même adresse IPv4, écrite en IPv6


def test_cent_mots_de_passe_envoyes_ensemble_comptent_pour_cent(site):
    ici = {"X-Forwarded-For": "203.0.113.9"}
    with ThreadPoolExecutor(20) as pool:
        seen = list(pool.map(lambda i: site.ask("POST", "/api/session", {"password": f"non {i}"}, ici)[0], range(20)))
    assert sorted(seen) == [401] * 5 + [429] * 15


def test_une_action_vient_de_la_page(site):
    site.sign_in()
    star = {"id": MOMENT["id"], "favorite": True}
    assert site.ask("POST", "/api/moments/favorite", star, {"Origin": "https://ailleurs.example"})[0] == 403
    assert site.ask("POST", "/api/moments/favorite", star, {"Content-Type": "text/plain"})[0] == 403
    assert site.ask("POST", "/api/moments/favorite", star, {"Origin": site.base})[0] == 200


@pytest.mark.parametrize("where", ["cross-site", "same-site"])
def test_une_autre_page_ne_lit_ni_donnee_ni_video(site, where):
    """« same-site » : une adresse voisine en sslip.io, à qui le navigateur confierait notre cookie."""
    site.sign_in()
    for path in ("/api/session", "/api/races", "/media/posters/course.jpg", "/media/courses/x.mp4"):
        assert site.ask("GET", path, headers={"Sec-Fetch-Site": where})[0] == 403, path
    assert site.ask("GET", "/moments", headers={"Sec-Fetch-Site": where})[0] == 200          # un lien vers la page s'ouvre
    assert site.ask("GET", "/api/races", headers={"Sec-Fetch-Site": "same-origin"})[0] == 200


def test_un_cookie_pose_par_une_page_voisine_ne_deconnecte_pas(site):
    site.sign_in()
    mine = site.cookie
    assert mine.startswith("__Host-iretro=")                    # le navigateur n'en accepte un que de cette adresse, en HTTPS
    for others in ('a="; ', "iretro=faux; ", "=; ;; ", "Path=/; __Host-iretro-2=x; "):
        site.cookie = others + mine
        assert site.ask("GET", "/api/races")[0] == 200, others


def test_les_jetons_ne_servent_qu_a_leur_role(site):
    """Le cookie d'un navigateur n'envoie rien, le jeton du PC n'ouvre pas la page, celui de l'ESP32 n'est pas celui du PC."""
    relay = Access(site.folder).add("relay", "ESP32")
    doc = {"publication": publication()[0]}
    assert site.ask("POST", "/sync/plan", doc)[0] == 401
    assert site.ask("POST", "/sync/plan", doc, {"Authorization": f"Bearer {relay}"})[0] == 401
    site.cookie = f"__Host-iretro={site.pc['Authorization'].split()[1]}"
    assert site.ask("GET", "/api/races")[0] == 401


def test_seules_des_empreintes_sont_gardees(tmp_path):
    a = Access(tmp_path)
    a.set_password(PASSWORD)
    token = a.add("pc", "PC fixe")
    text = (tmp_path / "access.json").read_text()
    assert PASSWORD not in text and token not in text
    assert a.device(token, "pc") and a.device(a.add("pc", "PC fixe"), "pc") and a.device(token, "pc") is None    # un seul jeton par machine


@pytest.mark.parametrize("password", ["court", "motdepasse", "Mot de passe", "1234567890", "azertyuiop1", "iracing2024", "aaaaaaaaaaaa",
                                      "Password12345", "motdepasse12345", "azerty12345", "0987654321", "abcdefghijkl", "1q2w3e4r5t"])
def test_un_mot_de_passe_trop_facile_est_refuse(tmp_path, password):
    a = Access(tmp_path)
    with pytest.raises(ValueError, match="trop"):
        a.set_password(password)
    assert not a.check_password(password)


def test_entree_tire_un_mot_de_passe_au_hasard(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(admin.getpass, "getpass", lambda _: "")
    assert admin.main(["--dossier", str(tmp_path), "mot-de-passe"]) == 0
    drawn = capsys.readouterr().out.split()[-1]
    assert Access(tmp_path).check_password(drawn) and len({random_password() for _ in range(50)}) == 50
    answers = iter(["un mot de passe long", "un autre, long aussi"])
    monkeypatch.setattr(admin.getpass, "getpass", lambda _: next(answers))
    assert admin.main(["--dossier", str(tmp_path), "mot-de-passe"]) == 1 and Access(tmp_path).check_password(drawn)


@pytest.mark.skipif(sys.platform == "win32", reason="le VPS est sous Linux")
def test_un_appareil_retire_ne_revient_pas(tmp_path):
    """Le service note une visite pendant que je retire le téléphone perdu, dans un autre programme."""
    service, mine = Access(tmp_path), Access(tmp_path)
    token = service.add(BROWSER, "téléphone", now=0)
    assert service.device(token, BROWSER, now=1)
    with ThreadPoolExecutor(1) as pool:
        with mine._changing() as doc:
            visit = pool.submit(service.device, token, BROWSER, SEEN_EVERY_S + 1)
            time.sleep(0.2)
            doc["devices"].clear()
        assert visit.result(10) is None
    assert service.devices() == mine.devices() == []


def test_un_disque_plein_ne_ferme_pas_la_page(tmp_path, monkeypatch):
    """La visite n'est pas notée, chaque demande passe quand même."""
    a = Access(tmp_path)
    token = a.add(BROWSER, "téléphone", now=0)

    def no_space(*_):
        raise OSError("disque plein")
    monkeypatch.setattr(access, "write_bytes_atomic", no_space)
    assert a.device(token, BROWSER, now=SEEN_EVERY_S + 1) and a.device(token, BROWSER, now=SEEN_EVERY_S + 2)
    with pytest.raises(OSError, match="plein"):
        a.revoke(a.devices()[0]["id"])                      # un retrait raté, lui, se dit


def test_un_nouveau_mot_de_passe_deconnecte_les_navigateurs(tmp_path):
    a = Access(tmp_path)
    a.set_password(PASSWORD)
    phone, pc = a.add(BROWSER, "x", now=0), a.add("pc", "PC fixe")
    assert a.device(phone, BROWSER, now=SESSION_S + 1) is None                      # jamais revenu
    a.set_password("un autre, long aussi")
    assert a.device(phone, BROWSER, now=1) is None and a.device(pc, "pc")


# ---------------------------------------------------------------- lire

def test_les_videos_viennent_du_pc_et_les_images_du_vps(site):
    site.sign_in()
    assert site.ask("GET", "/media/posters/course.jpg")[1] == b"image"
    assert site.ask("GET", "/media/courses/x/course_entiere.mp4")[0] == 503         # PC éteint
    seen = []

    class Pc:
        def route(self, request, method, path):
            seen.append((method, path))
            request._json({"state": "off"})
            return True

        def media(self, request, path):
            seen.append(("media", path))
            request._send(200, "video/mp4", b"du pc")
    site.server.RequestHandlerClass.pc = Pc()
    assert site.ask("GET", "/media/courses/ma%20course/course_entiere.mp4")[1] == b"du pc"
    assert site.json("GET", "/api/pc")[1] == {"state": "off"}
    # le corps d'une action ne traîne pas dans la connexion gardée ouverte par le proxy
    import http.client
    kept = http.client.HTTPConnection(site.base.removeprefix("http://"), timeout=10)
    for _ in range(2):
        kept.request("POST", "/api/pc/wake", b"{}", {"Content-Type": "application/json", "Cookie": site.cookie})
        assert json.loads(kept.getresponse().read()) == {"state": "off"}
    kept.close()
    del seen[2:]
    site.cookie = None
    assert site.ask("GET", "/api/pc")[0] == 401
    site.ask("GET", "/device/relay/next")                                           # sans cookie : le PC et l'ESP32 ont leur jeton
    assert seen == [("media", "courses/ma course/course_entiere.mp4"), ("GET", "/api/pc"), ("GET", "/device/relay/next")]


def test_la_page_lit_la_video_sur_le_vrai_allumage(site, tmp_path):
    data = tmp_path / "pc"
    (data / "courses" / "x").mkdir(parents=True)
    (data / "courses" / "x" / "course_entiere.mp4").write_bytes(b"du vrai pc")
    site.sign_in()
    assert site.json("GET", "/api/pc")[1]["state"] == "off"
    pc = agent.Agent(site.base, site.pc["Authorization"].removeprefix("Bearer "), lambda: data, keep_awake=lambda *_: None,
                     say=lambda _: None)
    threading.Thread(target=pc.run, daemon=True).start()
    try:
        for _ in range(100):
            if site.json("GET", "/api/pc")[1]["state"] == "on":
                break
            time.sleep(0.05)
        assert site.ask("GET", "/media/courses/x/course_entiere.mp4")[1] == b"du vrai pc"
    finally:
        pc.stop()


def test_en_tetes_de_protection(site):
    site.sign_in()
    for method, path, status in (("GET", "/", 200), ("GET", "/api/races", 200), ("GET", "/media/courses/x.mp4", 503), ("GET", "/api/pc", 200),
                                 ("GET", "/device/wake", 401), ("DELETE", "/", 501)):
        got, _, h = site.ask(method, path)
        assert got == status, path
        assert "noindex" in h["X-Robots-Tag"] and "frame-ancestors 'none'" in h["Content-Security-Policy"] and h["Referrer-Policy"] == "no-referrer"
        assert h["X-Content-Type-Options"] == "nosniff" and h["Cross-Origin-Resource-Policy"] == "same-origin" and h["Strict-Transport-Security"]
    assert "immutable" in site.ask("GET", "/assets/app-1a2b.js")[2]["Cache-Control"]
    assert site.ask("GET", "/assets/absent.js")[0] == 404
    assert site.ask("GET", "/../access.json")[0] == 404


# ---------------------------------------------------------------- demandes mal faites

def raw(site, head, body=b""):
    """(statut, le serveur a fermé) : la connexion que le proxy garde ouverte et partage entre visiteurs."""
    with socket.create_connection(("127.0.0.1", site.server.server_address[1]), timeout=10) as s:
        s.sendall(head.replace("\n", "\r\n").encode() + b"\r\n\r\n" + body)
        r = http.client.HTTPResponse(s, method=head.split()[0])
        r.begin()
        r.read()
        s.settimeout(0.5)
        try:
            closed = s.recv(1) == b""
        except TimeoutError:
            closed = False
        except ConnectionError:
            closed = True
        return r.status, closed


@pytest.mark.parametrize(("head", "status"), [
    ("GET /api/session HTTP/1.1\nHost: x\nContent-Length: 4", 400),
    ("GET /api/session HTTP/1.1\nHost: x\nTransfer-Encoding: chunked", 411),
    ("POST /api/session HTTP/1.1\nHost: x\nContent-Type: application/json\nTransfer-Encoding: chunked", 411),
    ("POST /api/session HTTP/1.1\nHost: x\nContent-Type: application/json\nContent-Length: 2\nContent-Length: 4", 411),
    ("POST /api/session HTTP/1.1\nHost: x\nContent-Type: application/json\nContent-Length: +4", 411),
    ("POST /api/races HTTP/1.1\nHost: x\nContent-Type: application/json\nContent-Length: 4", 401)])
def test_une_connexion_ou_reste_un_corps_ne_ressert_pas(site, head, status):
    """Le proxy partage ses connexions entre visiteurs : il ne doit rien rester de l'un pour l'autre."""
    assert raw(site, head, b"abcd") == (status, True)


def test_une_connexion_propre_ressert(site):
    assert raw(site, "GET /api/session HTTP/1.1\nHost: x") == (200, False)
    wrong = b'{"password": "non"}'
    assert raw(site, f"POST /api/session HTTP/1.1\nHost: x\nContent-Type: application/json\nContent-Length: {len(wrong)}", wrong) == (401, False)


def test_un_corps_au_compte_gouttes_est_coupe(site, monkeypatch):
    """Il n'occupe pas un fil du serveur : la durée compte en tout, pas à chaque goutte."""
    monkeypatch.setattr(server, "BODY_S", 0.5)
    with socket.create_connection(("127.0.0.1", site.server.server_address[1]), timeout=10) as s:
        s.sendall(b"POST /api/session HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: 1000\r\n\r\n")
        started = time.monotonic()
        with pytest.raises(ConnectionError):
            while time.monotonic() - started < 5:
                s.sendall(b" ")
                time.sleep(0.05)
        assert time.monotonic() - started < 3


@pytest.mark.parametrize("body", [b"[" * 4000, b"1" * 4096, b"\xff\xfe", b"[]"])
def test_une_demande_illisible_se_refuse_sans_bruit(site, capsys, body):
    assert site.ask("POST", "/api/session", body)[0] == 400
    assert capsys.readouterr().err == ""


def test_trop_de_connexions_a_la_fois(tmp_path, monkeypatch):
    """Au-delà, une connexion est fermée aussitôt ; une place libérée ressert."""
    monkeypatch.setattr(server, "MAX_CONNECTIONS", 2)
    srv = server.make_server(tmp_path, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def answered(s):
        try:
            s.sendall(b"GET /api/session HTTP/1.1\r\nHost: x\r\n\r\n")
            return s.recv(1) != b""
        except ConnectionError:
            return False
    try:
        held = [socket.create_connection(srv.server_address, timeout=10) for _ in range(2)]
        assert all(answered(s) for s in held)
        with socket.create_connection(srv.server_address, timeout=10) as third:
            assert not answered(third)
        for s in held:
            s.close()
        for _ in range(100):
            with socket.create_connection(srv.server_address, timeout=10) as again:
                if answered(again):
                    break
            time.sleep(0.05)
        else:
            pytest.fail("la place n'est pas rendue")
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------- étoiles

def test_une_etoile_posee_a_distance_attend_le_pc(site):
    site.sign_in()
    assert site.json("POST", "/api/moments/favorite", {"id": MOMENT["id"], "favorite": True})[0] == 200
    assert site.json("GET", "/api/moments")[1]["moments"][0]["favorite"] is True
    plan = site.publish(*publication(), stars_last=0)                               # le PC n'a encore rien repris
    assert site.json("GET", "/api/moments")[1]["moments"][0]["favorite"] is True
    assert plan["stars"] == [{"n": 1, "race": "course", "type": "overtake", "peak_s": 100.5, "opponent_car_idx": 3, "favorite": True}]
    site.json("POST", "/api/moments/favorite", {"id": MOMENT["id"], "favorite": False})    # changée pendant l'envoi
    plan = site.publish(*publication([{**MOMENT, "favorite": True}]), stars_last=1)
    assert [s["n"] for s in plan["stars"]] == [2]
    assert site.json("GET", "/api/moments")[1]["moments"][0]["favorite"] is False   # la plus récente gagne
    assert site.json("POST", "/api/moments/favorite", {"id": "course/e99", "favorite": True})[0] == 404
    assert site.json("POST", "/api/moments/favorite", {"id": MOMENT["id"], "favorite": "oui"})[0] == 422


# ---------------------------------------------------------------- publier

def test_une_publication_incomplete_ne_remplace_rien(site):
    doc, _ = publication(moments=[])
    status, answer = site.json("POST", "/sync/publish", {"publication": doc, "stars_last": 0}, site.pc)
    assert status == 422 and "pas encore reçus" in answer["error"]
    site.sign_in()
    assert len(site.json("GET", "/api/moments")[1]["moments"]) == 1
    sha = hashlib.sha256(b"a").hexdigest()
    assert site.ask("PUT", f"/sync/files/{sha}", b"b", site.pc)[0] == 422           # abîmé en route


def test_ce_qui_ne_sert_plus_est_efface(site):
    """La publication d'avant reste entière un tour : une page ouverte lit encore ses images."""
    before, empty = {f.name for f in (site.folder / "files").iterdir()}, publication(moments=[])
    site.publish(*empty)
    assert before <= {f.name for f in (site.folder / "files").iterdir()}
    site.publish(*empty)
    kept = {e["sha256"] for e in empty[0]["files"].values()}
    assert {f.name for f in (site.folder / "files").iterdir()} == kept


@pytest.mark.parametrize("path", ["../access.json", "a/../../b", "x" * 300, "c:\\x", "a\nb", ".."])
def test_un_chemin_douteux_est_refuse(tmp_path, path):
    doc, _ = publication()
    doc["files"][path] = next(iter(doc["files"].values()))
    with pytest.raises(StoreError):
        Store(tmp_path).plan(doc)


@pytest.mark.parametrize("race", ["course (1)", "l'été à Spa", "50% #2 ? non..", "a..b"])
def test_une_course_garde_le_nom_de_son_replay(site, race):
    doc, contents = publication()
    doc["files"][f"api/races/{race}"] = doc["files"]["api/races"]
    site.publish(doc, contents)
    site.sign_in()
    assert site.ask("GET", f"/api/races/{quote(race, safe='')}")[0] == 200


def test_la_publication_respecte_son_schema(site):
    schema = json.loads((SCHEMAS_DIR / "publication.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(PUBLICATION.load(site.folder))
