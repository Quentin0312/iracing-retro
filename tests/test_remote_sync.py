"""Accès à distance, du PC au navigateur : une vraie course envoyée à un faux VPS, puis relue."""
import json
import shutil
import subprocess
import sys
import threading
import time

import pytest

from iretro import analyses_actions, batch_state, config, course_data, data_move, events, highlights, moments_view, perf, race_view, week_view
from iretro import trace as tr
from iretro.ffmpeg import trouver_outils
from iretro.formats import COURSE, FAVORITES, MOMENTS, TRACK_PHOTO, circuit_folder
from iretro.remote import one_send, server, sync
from iretro.remote.access import Access
from iretro.remote.publication import TYPES, remote_page

from .test_oulton_park import DONNEES
from .test_remote_server import PASSWORD, Page

pytestmark = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg absent")
RACE = "course-essai"


@pytest.fixture(scope="module")
def race_root(tmp_path_factory):
    """Une vraie course (données anonymisées) et sa vidéo, toute petite."""
    root = tmp_path_factory.mktemp("pc") / "iRacingRetro"
    d = root / "courses" / RACE
    d.mkdir(parents=True)
    shutil.copy(DONNEES / "trace.jsonl.gz", d / "trace.jsonl.gz")
    MOMENTS.write(d, highlights.filter_score(highlights.detect(tr.load(d / "trace.jsonl.gz")), 25))
    course_data.extraire(d, say=lambda *_: None)
    perf.analyser_dossier(d, root)
    events.build(d, say=lambda *_: None)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=128x72:r=2:d=800", "-f", "lavfi", "-i", "sine=r=8000:d=800",
                    "-c:v", "libx264", "-preset", "ultrafast", "-g", "4", "-c:a", "aac", "-b:a", "16k", str(d / "course_entiere.mp4")], check=True)
    course = COURSE.load(d)
    course["videos"]["course_entiere"] = {"fichier": f"courses/{RACE}/course_entiere.mp4", "video_debut_s": 30.0,
                                          "video_fin_s": 830.0, "camera": "Chase", "segments": []}
    COURSE.write(d, course)
    course_data.update_index(root / "courses")
    return root


@pytest.fixture()
def world(race_root, tmp_path):
    """Le PC et le VPS, prêts à se parler."""
    root = tmp_path / "iRacingRetro"
    shutil.copytree(race_root, root)
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_bytes(b'<!doctype html>\n<html lang="fr">\n<meta\n  http-equiv="Content-Security-Policy"\n content="x" />\n</html>')
    (dist / "assets" / "app.js").write_text("1")
    (dist / "assets" / "app.js.map").write_text("pas envoyé")
    vps = tmp_path / "vps"
    vps.mkdir()
    access = Access(vps)
    access.set_password(PASSWORD)
    srv = server.make_server(vps, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    class World:
        pass
    w = World()
    w.root, w.server, w.said = root, srv, []
    w.address = f"http://127.0.0.1:{srv.server_address[1]}"
    w.token = access.add("pc", "PC fixe")
    w.tools = trouver_outils(None, "x264", False)
    w.send = lambda **k: sync.run(root, sync.Site(w.address, w.token), w.tools, dist=dist, say=w.said.append, **k)
    w.page = Page(w.address)
    w.page.sign_in()
    yield w
    srv.shutdown()
    srv.server_close()


def test_du_pc_a_la_page(world):
    mine = moments_view.build(world.root)["moments"]
    assert mine, "la course d'essai doit avoir de belles actions"
    sent = world.send()
    assert (sent["stars"], world.said) == (0, [])
    # les mêmes réponses que l'appli
    assert world.page.json("GET", f"/api/races/{RACE}")[1] == json.loads(json.dumps(race_view.build(world.root / "courses" / RACE, world.root)))
    weeks = world.page.json("GET", "/api/weeks")[1]
    key = weeks["weeks"][0]["key"]
    sent_week, week = world.page.json("GET", f"/api/weeks/{key}")[1], json.loads(json.dumps(week_view.build(world.root, key)))
    assert {**sent_week["week"], "calcul": None} == {**week["week"], "calcul": None} and sent_week["map"] == week["map"]
    # l'image de la course ne demande pas le PC
    poster = world.page.json("GET", "/api/races")[1]["courses"][0]["vignette"]["fichier"]
    assert world.page.ask("GET", f"/media/{poster}")[1][:2] == b"\xff\xd8"
    # chaque moment, le même, avec son image ; sa vidéo, comme toutes les autres, se lit sur le PC
    online = world.page.json("GET", "/api/moments")[1]["moments"]
    assert [{**m, "image": None} for m in online] == [{**m, "image": None} for m in mine]
    assert len({m["image"] for m in online}) == len(mine)
    for m in online:
        status, image, headers = world.page.ask("GET", f"/media/{m['image']}")
        assert (status, image[:2], headers["Content-Type"]) == (200, b"\xff\xd8", "image/jpeg")
        assert world.page.ask("GET", f"/media/{m['video']['path']}")[0] == 503
    assert not any(path.endswith((".mp4", ".webm")) for path in world.server.RequestHandlerClass.store._published["files"])
    # l'interface, repérée comme page web et sans la règle de sécurité du PC
    assert world.page.ask("GET", "/")[1].decode() == '<!doctype html>\n<html data-remote lang="fr">\n</html>'
    assert world.page.ask("GET", "/assets/app.js.map")[0] == 404
    # rien de nouveau : rien ne repart
    assert world.send() == {"files": 0, "stars": 0}


def test_la_photo_d_un_circuit_se_lit_pc_eteint(world):
    where, image = circuit_folder(world.root, 180), b"RIFF la photo"
    (where / "photo" / "a").mkdir(parents=True)
    (where / "photo" / "a" / "whole.webp").write_bytes(image)
    picture = {"image": "photo/a/whole.webp", "left_m": 0, "top_m": 0, "width_m": 8, "height_m": 8, "m_per_px": 0.8}
    TRACK_PHOTO.write(where, {"track": {"id": 180, "length_m": 4286.5, "origin": [53.18, -2.61]}, "pictures": [picture, {**picture, "image": "photo/a/20-0-0.webp"}]})
    world.send()
    url = "/media/circuits/180/photo/a"
    status, seen, headers = world.page.ask("GET", f"{url}/whole.webp")
    assert (status, seen, headers["Content-Type"], headers["Cache-Control"]) == (200, image, "image/webp", "private, max-age=31536000, immutable")
    assert world.page.ask("GET", f"{url}/20-0-0.webp")[0] == 404 and ["180" in line for line in world.said] == [True]   # un morceau manque : le reste part
    assert world.page.ask("GET", "/circuits/180/photo/a/whole.webp")[0] == 404
    assert Page(world.address).ask("GET", f"{url}/whole.webp")[0] == 401


def test_rien_du_pc_dans_ce_qui_part(world):
    """Ni chemin du PC ni nom de session dans les fichiers publiés."""
    world.send()
    import gzip
    for f in (world.server.RequestHandlerClass.store.folder / "files").iterdir():
        data = f.read_bytes()
        data = gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
        assert str(world.root.parent).encode() not in data


def test_une_etoile_fait_l_aller_retour(world):
    world.send()
    mine = moments_view.build(world.root)["moments"]
    world.page.json("POST", "/api/moments/favorite", {"id": mine[-1]["id"], "favorite": True})
    assert world.send()["stars"] == 1
    assert [m["id"] for m in moments_view.build(world.root)["moments"] if m["favorite"]] == [mine[-1]["id"]]
    assert world.send()["stars"] == 0                              # reprise une seule fois
    moments_view.set_favorite(world.root, {"id": mine[-1]["id"], "favorite": False})
    world.send()
    assert not any(m["favorite"] for m in world.page.json("GET", "/api/moments")[1]["moments"])


def test_un_envoi_arrete_ne_reprend_pas_deux_fois_une_etoile(world):
    """Reprise, puis retirée sur le PC : l'ancienne ne revient pas."""
    world.send()
    last = moments_view.build(world.root)["moments"][-1]["id"]
    world.page.json("POST", "/api/moments/favorite", {"id": last, "favorite": True})
    with pytest.raises(sync.Stopped):
        world.send(stop=lambda: True)
    shown = {m["id"]: m["favorite"] for m in world.page.json("GET", "/api/moments")[1]["moments"]}
    assert shown[last]                                              # la page la montre toujours
    moments_view.set_favorite(world.root, {"id": last, "favorite": False})
    assert world.send()["stars"] == 0
    assert not any(m["favorite"] for m in moments_view.build(world.root)["moments"])
    assert not any(m["favorite"] for m in world.page.json("GET", "/api/moments")[1]["moments"])


def test_une_etoile_d_un_moment_disparu_est_ignoree(world):
    change = {"race": "effacée", "type": "overtake", "peak_s": 10.0, "opponent_car_idx": 2, "favorite": True}
    assert moments_view.apply_stars(world.root, [change]) == 0
    assert not FAVORITES.path(world.root).exists()


def test_iracing_s_ouvre_pendant_l_envoi(world):
    """Tout s'arrête, la page ne change pas ; l'envoi suivant ne refait pas les images déjà prêtes."""
    asked = []

    def stop():
        asked.append(1)
        return len(asked) > 5
    with pytest.raises(sync.Stopped):
        world.send(stop=stop)
    assert world.page.json("GET", "/api/moments")[0] == 404
    ready = len(list((world.root / "distance").rglob("*")))
    assert ready
    world.send()
    assert world.page.json("GET", "/api/moments")[1]["moments"]


def test_une_video_abimee_n_empeche_pas_le_reste(world):
    (world.root / "courses" / RACE / "course_entiere.mp4").write_bytes(b"\0" * 5000)
    world.send()
    moments = world.page.json("GET", "/api/moments")[1]["moments"]
    assert moments and all(m["image"] is None for m in moments) and any("pas d'image" in s for s in world.said)
    assert world.page.json("GET", "/api/races")[1]["courses"][0]["vignette"] is None
    assert world.page.json("GET", f"/api/races/{RACE}")[0] == 200


def test_refus_et_pannes_sont_dits(world):
    with pytest.raises(sync.SyncError, match="https"):
        sync.Site("http://ailleurs.example", "x")
    with pytest.raises(sync.SyncError, match="jeton refusé"):
        sync.Site(world.address, "faux").post("/sync/plan", {})


# ---------------------------------------------------------------- quand il part

@pytest.fixture()
def settings(world, tmp_path, monkeypatch):
    monkeypatch.setenv("IRETRO_DIR", str(world.root))
    monkeypatch.setenv("IRETRO_CONFIG_DIR", str(tmp_path / "reglages"))
    monkeypatch.setattr(one_send, "LOCK_FILE", f"{tmp_path.name}.lock")
    monkeypatch.setattr(one_send, "STOP_FILE", f"{tmp_path.name}.stop")
    return world


def test_sans_reglage_rien_ne_part(settings, monkeypatch):
    monkeypatch.setattr(sync, "run", lambda *a, **k: pytest.fail("rien ne doit partir"))
    assert sync.main([]) == 0


def test_relier_le_pc(settings, monkeypatch, capsys):
    sent, started = [], []
    monkeypatch.setattr(sync, "run", lambda *a, **k: sent.append(1) or {"files": 1, "stars": 0})
    monkeypatch.setattr(sync, "_start_agent", lambda: started.append(1))
    for wrong, why in (("\x16", "pas un jeton"), ("x" * 43, "jeton refusé")):    # Ctrl+V qui n'a rien collé ; jeton d'avant
        monkeypatch.setattr(sync.getpass, "getpass", lambda _, wrong=wrong: wrong)
        assert sync.main(["--regler", settings.address]) == 1 and config.config().distance.jeton is None and not sent + started
        assert why in capsys.readouterr().err
    monkeypatch.setattr(sync.getpass, "getpass", lambda _: settings.token)
    assert sync.main(["--regler", settings.address]) == 0 and sent == started == [1]          # tout part, sans autre commande
    assert config.config().distance == config.Distance(settings.address, settings.token)
    assert config.config().reveil == config.Reveil(settings.address, settings.token)          # un seul jeton à coller
    shown = config.decrire(config.config())
    assert settings.address in shown and settings.token not in shown
    with batch_state.Lock(settings.root / "lot"):                           # une analyse tourne : elle enverra à sa fin
        assert sync.main([]) == 3 and sync.main(["--lot"]) == 0
        assert sync.main(["--regler", settings.address]) == 0 and "partira tout seul" in capsys.readouterr().out
    monkeypatch.setattr(sync, "sim_open", lambda: True)
    assert sync.main([]) == 3 and len(sent) == 2
    monkeypatch.setattr(sync, "sim_open", lambda: False)
    with sync.only_one():
        assert sync.main([]) == 3
    assert "Page à jour" in (settings.root / "logs" / "distance.log").read_text(encoding="utf-8")
    assert sync.main(["--delier"]) == 0                                     # plus rien ne part, l'agent des vidéos s'arrête
    assert sync.configured() is None and config.config().reveil == config.Reveil()


def test_l_appli_arrete_l_envoi_avant_de_toucher_aux_fichiers(settings, monkeypatch):
    """Déplacer, tout supprimer, installer une mise à jour : l'envoi en cours est sorti avant."""
    assert one_send.stop_running()                                          # rien ne tourne
    started, left = threading.Event(), []

    def send():
        with one_send.only_one() as mine:
            started.set()
            while mine and not one_send.stop_asked():
                time.sleep(0.02)
            left.append(mine)
    t = threading.Thread(target=send)
    t.start()
    assert started.wait(5) and one_send.stop_running() and left == [True]
    t.join()
    assert not one_send.stop_asked()                                        # le suivant peut partir
    monkeypatch.setattr(one_send, "STOP_WAIT_S", 0.2)
    with one_send.only_one():
        assert not one_send.stop_running()
        with pytest.raises(analyses_actions.ActionError, match="envoi"):
            analyses_actions.reset(settings.root, {"answer": "hamilton"})
        with pytest.raises(data_move.MoveError, match="envoi"):
            data_move.Mover().start(settings.root, str(settings.root.parent / "dist"))
    assert batch_state.read_lock(settings.root / "lot") is None and COURSE.path(settings.root / "courses" / RACE).is_file()


def test_deux_programmes_gardent_toutes_leurs_etoiles(settings):
    """L'envoi reprend des étoiles pendant que j'en pose dans l'appli : aucune ne se perd."""
    code = ("import sys, pathlib; from iretro import moments_view as v; root = pathlib.Path(sys.argv[1])\n"
            "for m in v.build(root)['moments'][int(sys.argv[2])::2]: v.set_favorite(root, {'id': m['id'], 'favorite': True})")
    both = [subprocess.Popen([sys.executable, "-c", code, str(settings.root), str(i)], cwd=config.REPO_DIR) for i in range(2)]
    assert [p.wait(60) for p in both] == [0, 0]
    assert all(m["favorite"] for m in moments_view.build(settings.root)["moments"])


def test_la_signature_suit_ce_qui_change(world):
    before = sync.signature(world.root)
    assert sync.signature(world.root) == before
    moments_view.set_favorite(world.root, {"id": moments_view.build(world.root)["moments"][0]["id"], "favorite": True})
    assert sync.signature(world.root) != before


def test_la_vraie_page_de_l_appli_devient_la_page_web():
    html = (config.REPO_DIR / "app" / "index.html").read_text(encoding="utf-8")
    page = remote_page(html)
    assert "data-remote" in page and "127.0.0.1" not in page and 'id="root"' in page
    assert ".woff2" in TYPES
