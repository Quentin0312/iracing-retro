"""Accès à distance, côté VPS : qui entre, ce qui est servi, les étoiles, les adresses signées du stockage."""
import dataclasses
import gzip
import hashlib
import json
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import quote

import pytest
from jsonschema import Draft202012Validator

from iretro.formats import PUBLICATION, SCHEMAS_DIR
from iretro.remote import admin, server
from iretro.remote.access import BROWSER, SESSION_S, Access, Throttle
from iretro.remote.s3 import Bucket, StorageError
from iretro.remote.store import Store, StoreError

from .remote_fakes import FakeStorage

PASSWORD = "un mot de passe long"
MOMENT = {"id": "course/e01", "race": "course", "type": "overtake", "peak_s": 100.5, "opponent_car_idx": 3, "favorite": False,
          "video": {"path": "moments/course/e01-abc.mp4", "start_s": 0, "end_s": 12}}
CLIP = MOMENT["video"]["path"]


@pytest.fixture()
def storage():
    s = FakeStorage()
    yield s
    s.close()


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


def publication(moments=(MOMENT,), clips=(CLIP,), **more):
    contents = {"index.html": ("text/html; charset=utf-8", b"<html data-remote></html>"),
                "assets/app-1a2b.js": ("text/javascript; charset=utf-8", b"1"),
                "posters/course.jpg": ("image/jpeg", b"image"),
                "api/races": ("application/json; charset=utf-8", b'{"courses": []}'),
                "api/moments": ("application/json; charset=utf-8", json.dumps({"moments": list(moments)}).encode()), **more}
    entries, by_sha = files_of(contents)
    return {"format": "iretro.publication", "version": "1.0", "files": entries, "clips": list(clips)}, by_sha


@pytest.fixture()
def site(tmp_path, storage):
    """Le serveur du VPS, une première publication faite avec le vrai échange."""
    access = Access(tmp_path)
    access.set_password(PASSWORD)
    srv = server.make_server(tmp_path, 0, storage=(storage.bucket, 10 ** 9))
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
    for clip in plan["clips"]:
        urllib.request.urlopen(urllib.request.Request(clip["url"], data=b"video", method="PUT")).close()
        assert page.json("POST", "/sync/clip", {"path": clip["path"], "bytes": 5}, page.pc)[0] == 200
    assert page.json("POST", "/sync/publish", {"publication": doc, "stars_last": stars_last}, page.pc)[0] == 200
    return plan


# ---------------------------------------------------------------- l'adresse signée

def test_adresse_signee_comme_dans_la_documentation_d_aws():
    """L'exemple publié par AWS (« Authenticating Requests: Using Query Parameters »), signature comprise."""
    b = Bucket("https://examplebucket.s3.amazonaws.com", "test.txt", "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "us-east-1")
    url = b.url("GET", expires_s=86400, now=datetime(2013, 5, 24, tzinfo=timezone.utc))
    assert url.endswith("&X-Amz-Signature=aeeed9bbccd4d02ee5c0109b86d86835f995330da4c265957d157751f604d404")


def test_la_region_se_lit_dans_l_adresse():
    assert Bucket("https://s3.eu-central-003.backblazeb2.com", "x", "k", "s").signing_region == "eu-central-003"


def test_le_stockage_est_essaye_avant_d_etre_garde(storage):
    admin.try_storage(storage.bucket)
    assert storage.files == {}
    with pytest.raises(StorageError):
        admin.try_storage(Bucket(storage.bucket.endpoint, storage.bucket.name, storage.bucket.key_id, "mauvais secret"))


# ---------------------------------------------------------------- entrer

def test_sans_mot_de_passe_rien_de_personnel(site):
    for path in ("/api/races", "/api/moments", "/api/pc", f"/media/{CLIP}", "/media/posters/course.jpg", "/media/courses/x.mp4"):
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


def test_les_jetons_ne_servent_qu_a_leur_role(site):
    """Le cookie d'un navigateur n'envoie rien, le jeton du PC n'ouvre pas la page, celui de l'ESP32 n'est pas celui du PC."""
    relay = Access(site.folder).add("relay", "ESP32")
    doc = {"publication": publication()[0]}
    assert site.ask("POST", "/sync/plan", doc)[0] == 401
    assert site.ask("POST", "/sync/plan", doc, {"Authorization": f"Bearer {relay}"})[0] == 401
    site.cookie = f"iretro={site.pc['Authorization'].split()[1]}"
    assert site.ask("GET", "/api/races")[0] == 401


def test_seules_des_empreintes_sont_gardees(tmp_path):
    a = Access(tmp_path)
    a.set_password(PASSWORD)
    token = a.add("pc", "PC fixe")
    text = (tmp_path / "access.json").read_text()
    assert PASSWORD not in text and token not in text
    assert a.device(token, "pc") and a.device(a.add("pc", "PC fixe"), "pc") and a.device(token, "pc") is None    # un seul jeton par machine
    with pytest.raises(ValueError):
        a.set_password("court")


def test_un_nouveau_mot_de_passe_deconnecte_les_navigateurs(tmp_path):
    a = Access(tmp_path)
    a.set_password(PASSWORD)
    phone, pc = a.add(BROWSER, "x", now=0), a.add("pc", "PC fixe")
    assert a.device(phone, BROWSER, now=SESSION_S + 1) is None                      # jamais revenu
    a.set_password("un autre, long aussi")
    assert a.device(phone, BROWSER, now=1) is None and a.device(pc, "pc")


# ---------------------------------------------------------------- lire

def test_les_videos_de_mes_moments_se_lisent_dans_le_stockage(site, storage):
    site.sign_in()
    status, _, headers = site.ask("GET", f"/media/{CLIP}")
    assert status == 302 and headers["Cache-Control"] == "no-store"
    with urllib.request.urlopen(headers["Location"]) as r:
        assert r.read() == b"video"
    assert site.ask("GET", "/media/moments/course/inconnu.mp4")[0] == 404
    assert site.ask("GET", "/media/posters/course.jpg")[1] == b"image"
    assert storage.bucket.endpoint in headers["Content-Security-Policy"]


def test_les_autres_videos_viennent_du_pc(site):
    site.sign_in()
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


def test_en_tetes_de_protection(site):
    _, _, h = site.ask("GET", "/")
    assert "noindex" in h["X-Robots-Tag"] and "frame-ancestors 'none'" in h["Content-Security-Policy"] and h["Referrer-Policy"] == "no-referrer"
    assert "immutable" in site.ask("GET", "/assets/app-1a2b.js")[2]["Cache-Control"]
    assert site.ask("GET", "/assets/absent.js")[0] == 404
    assert site.ask("GET", "/../access.json")[0] == 404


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


def test_ce_qui_ne_sert_plus_est_efface(site, storage):
    """La publication d'avant reste entière un tour : une page ouverte lit encore ses vidéos."""
    empty = publication(moments=[], clips=[])
    site.publish(*empty)
    assert CLIP in storage.files
    store = site.server.RequestHandlerClass.store
    storage.refuse = True
    site.publish(*empty)
    store.cleaner.join(10)
    assert CLIP in storage.files
    storage.refuse = False                                                         # stockage en panne : retenté la fois d'après
    site.publish(*empty)
    store.cleaner.join(10)
    assert storage.files == {} and store.plan(empty[0])["used_bytes"] == 0
    kept = {e["sha256"] for e in empty[0]["files"].values()}
    assert {f.name for f in (site.folder / "files").iterdir()} == kept


@pytest.mark.parametrize("path", ["../access.json", "a/../../b", "x" * 300, "c:\\x", "a\nb", ".."])
def test_un_chemin_douteux_est_refuse(tmp_path, path):
    doc, _ = publication()
    doc["files"][path] = next(iter(doc["files"].values()))
    with pytest.raises(StoreError):
        Store(tmp_path).plan(doc)
    with pytest.raises(StoreError):
        Store(tmp_path).plan({**publication()[0], "clips": [path]})


def test_la_page_repond_pendant_que_le_stockage_efface(site, storage):
    empty = publication(moments=[], clips=[])
    site.publish(*empty)
    storage.wait = threading.Event()
    site.publish(*empty)
    assert site.ask("GET", "/")[0] == 200 and storage.files                       # l'effacement, lui, attend encore
    storage.wait.set()
    site.server.RequestHandlerClass.store.cleaner.join(10)
    assert storage.files == {}


def test_une_copie_a_effacer_redemandee_reste(site, storage):
    store, empty = site.server.RequestHandlerClass.store, publication(moments=[], clips=[])
    storage.refuse = True
    site.publish(*empty)
    site.publish(*empty)
    store.cleaner.join(10)
    storage.refuse = False
    assert store.plan(publication()[0])["clips"] == []                             # toujours là : rien à redéposer
    assert store.clip_url(CLIP)


def test_un_autre_seau_est_vide(site, storage):
    bucket = dataclasses.replace(storage.bucket, name="nouveau")
    store = Store(site.folder, bucket, 10 ** 9)
    assert store.clip_url(CLIP) is None and [c["path"] for c in store.plan(publication()[0])["clips"]] == [CLIP]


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
