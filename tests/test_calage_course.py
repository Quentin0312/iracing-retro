"""Calage de la course entière de bout en bout, sans iRacing : un faux simulateur (horloge simulée) reproduit
ce qui a été relevé sur les 10 courses du 21/12 : ma voiture absente au début de la session, caméra sans
effet tant qu'elle n'est pas là, 1re image en retard sur l'ordre de capture, replay figé un instant au lancement.
La vidéo est générée par ffmpeg d'après les caméras vraiment demandées."""
import itertools
import shutil
import subprocess
import sys
import types

import pytest

from iretro import course_entiere as ce
from iretro.formats import read_car_frames, session_time
from iretro.synchro import LATENCE_CAMERA_S, EcartHorloges

from .test_car_frames import Sim, lap, silent

FFMPEG = shutil.which("ffmpeg")
CHASE, REAR, FAR = 3, 4, 5
PRESENTE_S, DEPART_S = 8.0, 32.0


class Temps(types.SimpleNamespace):
    """Le module time, avec une horloge qui n'avance qu'en dormant."""

    def __init__(self):
        super().__init__(t=1000.0)

    def time(self): return self.t
    def perf_counter(self): return self.t
    def sleep(self, s): self.t += s
    def strftime(self, f): return "x"


class Simulateur:
    is_connected = True

    def __init__(self, temps, fige_s):
        self.temps, self.fige_s, self.capture_a, self.fin_a = temps, fige_s, None, None
        self.t0, self.session0, self.camera, self.coupes = temps.t, 0.3, FAR, []
        self.depart_absent, self.trous = None, []

    def session(self):
        ecoule = self.temps.t - self.t0
        if self.capture_a is not None:                       # figé juste après l'ordre de capture
            ecoule -= min(self.fige_s, max(0.0, self.temps.t - self.capture_a - 0.3))
        return session_time(round((self.session0 + ecoule) * 60) / 60, self.trous)      # l'heure saute, le replay défile

    def __getitem__(self, cle):
        s = self.session()
        la = PRESENTE_S <= s and (self.depart_absent is None or s < self.depart_absent)
        return {"SessionTime": s, "SessionNum": 2, "SessionState": 1 if s < DEPART_S else 4, "CamCarIdx": 0,
                "CamGroupNumber": self.camera, "CamCameraState": 0, "CarIdxTrackSurface": [3 if la else -1],
                "DriverInfo": {"DriverCarIdx": 0, "Drivers": [{"CarIdx": 0, "CarNumber": "10"}]},
                "CameraInfo": {"Groups": [{"GroupNum": n, "GroupName": g} for n, g in
                                          ((CHASE, "Chase"), (REAR, "Rear Chase"), (FAR, "Far Chase"))]}}[cle]

    def cam_switch_num(self, voiture, groupe, _):
        self.camera = groupe
        self.coupes.append((self.temps.t, self["CarIdxTrackSurface"][0] != -1, groupe))

    def cam_set_state(self, _): pass
    def replay_set_play_speed(self, _): pass

    def video_capture(self, ordre):
        if self.capture_a is None:
            self.capture_a = self.temps.t
        else:
            self.fin_a = self.temps.t


@pytest.fixture()
def filmer(tmp_path, monkeypatch):
    temps = Temps()
    monkeypatch.setattr(ce, "time", temps)
    monkeypatch.setattr("iretro.scan_replay.attendre_temps_frais", lambda lire: lire())      # sinon à l'horloge réelle
    monkeypatch.setattr(ce, "DATA_DIR", tmp_path)
    videos = tmp_path / "videos-iracing"
    videos.mkdir()
    monkeypatch.setattr(ce, "IRACING_VIDEOS", videos)
    monkeypatch.setitem(sys.modules, "irsdk", types.SimpleNamespace(
        CameraState=types.SimpleNamespace(ui_hidden=8),
        VideoCaptureMode=types.SimpleNamespace(start_video_capture=1, end_video_capture=2)))
    monkeypatch.setattr("iretro.scan_replay.seek", lambda *a, **k: True)
    monkeypatch.setattr("iretro.scan_replay.race_session_num", lambda ir: 2)
    son, muet = [], [False]

    class Micro:
        erreur = None

        def __init__(self, nom, wav):
            self.wav = wav

        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.wav.write_bytes(b"")
            self.prise = types.SimpleNamespace(wav=self.wav, muette=muet[0])

    monkeypatch.setattr("iretro.enregistreur_son.Enregistreur", Micro)
    monkeypatch.setattr("iretro.enregistreur_son.remettre_son", lambda f, prise, t, retard_s, **k: son.append(t + retard_s))

    def lancer(plan, retard_image_s, fige_s, **options):
        muet[0] = options.pop("muet", False)
        sim = Simulateur(temps, fige_s)
        sim.depart_absent, sim.trous = options.pop("depart_absent", None), options.get("time_jumps", [])

        def video(dossier, avant, timeout):
            debut, fin = sim.capture_a + retard_image_s, sim.fin_a
            # (instant dans la vidéo, vue) : fond unique tant que la voiture est absente, sa taille change ensuite
            vues = [(max(0.0, t + LATENCE_CAMERA_S - debut), g) for t, presente, g in sim.coupes if presente]
            boites = ",".join(
                f"drawbox=color=white:t=fill:x={100 if g == CHASE else 130}:y=70:"
                f"w={120 if g == CHASE else 60}:h={90 if g == CHASE else 45}:enable='between(t,{a:.4f},{b - 0.001:.4f})'"
                for (a, g), (b, _) in itertools.pairwise([*vues, (fin - debut, None)]))
            subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                            f"color=c=0x446644:size=320x180:rate=60:duration={fin - debut:.3f}," + boites,
                            "-pix_fmt", "yuv420p", str(dossier / "capture.mp4")], check=True)
            return dossier / "capture.mp4"

        monkeypatch.setattr("iretro.iracing.videos.wait_new_file", video)
        journal = []
        m = ce.filmer(sim, tmp_path / "courses" / "c", "Chase", plan=plan, son="virtuel", say=journal.append, **options)
        # la vérité, une fois le replay reparti : l'heure de la 1re image (sans trou avant elle), et son instant à l'horloge du PC
        vrai = sim.capture_a + retard_image_s - (sim.t0 + sim.fige_s - sim.session0)
        return types.SimpleNamespace(m=m, journal="\n".join(journal), vrai=vrai, sim=sim, son=son,
                                     image0_pc=sim.capture_a + retard_image_s)
    return lancer


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg absent")
@pytest.mark.parametrize("retard, fige", [(1.1, 0.0), (0.7, 0.75), (0.55, 1.1)])
def test_course_calee_par_les_reperes_de_la_grille(filmer, retard, fige):
    """Comme la course 8 : un seul changement de caméra prévu, donc rien d'autre pour dater la vidéo."""
    plan = [{"from_s": 0.3, "to_s": 40.0, "group": "Far Chase"}, {"from_s": 40.0, "to_s": 90.0, "group": "Chase"}]
    r = filmer(plan, retard, fige, fin_course_s=45.0)
    assert r.m["segments"][0]["synchro"] == "coupe", r.journal
    assert abs(r.m["debut_s"] - r.vrai) < 0.05
    assert r.son == [pytest.approx(r.image0_pc + ce.RETARD_SON_S, abs=0.05)]              # le son suit l'image, même après le gel
    assert r.m["sync_check"]["checked"] == r.m["sync_check"]["found"] == 1
    assert {c["group"] for c in r.m["camera_changes"]} == {"Chase", "Far Chase"}   # jamais de Rear Chase
    assert abs(r.m["fin_s"] - 50.0) < 0.6                                # 5 s après l'arrivée


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg absent")
@pytest.mark.parametrize("trous", [
    [(34.0, 35.95), (37.0, 38.54), (41.0, 43.04)],      # le Nordschleife du 30/12, en raccourci : trois arrêts du jeu en course
    [(12.0, 14.2), (38.0, 39.0)],                       # l'un pendant les coupes de repère de la grille
])
def test_le_jeu_s_est_fige_pendant_la_course(filmer, trous):
    """Le replay n'a pas ces secondes, la vidéo non plus : elle reste datée à l'image près, avant et après chacune."""
    jumps = [{"from_s": a, "to_s": b} for a, b in trous]
    plan = [{"from_s": 0.3, "to_s": 36.5, "group": "Far Chase"}, {"from_s": 36.5, "to_s": 40.0, "group": "Chase"},
            {"from_s": 40.0, "to_s": 90.0, "group": "Far Chase"}]
    r = filmer(plan, 0.7, 0.75, fin_course_s=45.0, time_jumps=jumps)
    assert r.m["segments"][0]["synchro"] == "coupe" and "figé en cours de capture" not in r.journal, r.journal
    assert abs(r.m["debut_s"] - r.vrai) < 0.05 and r.m["time_jumps"] == jumps
    assert r.m["sync_check"]["checked"] == r.m["sync_check"]["found"] == 2      # les changements d'après les trous aussi
    assert abs(r.m["sync_check"]["max_offset_s"]) < 0.05
    assert r.son == [pytest.approx(r.image0_pc + ce.RETARD_SON_S, abs=0.05)]
    assert abs(r.m["fin_s"] - 50.0) < 0.6


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg absent")
def test_capture_arretee_quand_ma_voiture_quitte_la_piste(filmer):
    r = filmer([{"from_s": 0.3, "to_s": 90.0, "group": "Chase"}], 0.9, 0.0, fin_course_s=40.0, depart_absent=41.5,
               taille=(1920, 1080))
    assert abs(r.m["fin_s"] - 41.5) < 0.6 and r.m["complete"]
    assert "course_entiere.mp4 est en 320x180 au lieu de 1920x1080" in r.journal      # gardée, mais dite


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg absent")
def test_abandon_capture_arretee_des_que_ma_voiture_disparait(filmer):
    """Sans attendre le damier (90 s ici) ; la trace a vu ma voiture pour la dernière fois à 41,3 s."""
    fin = ce.fin_de_course({"finish_s": None, "checkered_s": 90.0}, 41.3)
    r = filmer([{"from_s": 0.3, "to_s": 95.0, "group": "Chase"}], 0.9, 0.0, fin_course_s=fin, depart_absent=41.5)
    assert abs(r.m["fin_s"] - 41.5) < 0.6 and r.m["complete"]


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg absent")
def test_son_muet_ne_remplace_pas_celui_de_la_capture(filmer, tmp_path):
    """iRacing jouait ailleurs que sur la sortie virtuelle : un silence n'efface pas le son de sa propre capture."""
    r = filmer([{"from_s": 0.3, "to_s": 90.0, "group": "Chase"}], 0.9, 0.0, fin_course_s=40.0, muet=True)
    assert r.son == [] and "aucun son d'iRacing" in r.journal
    assert r.m["complete"] and not list((tmp_path / "courses" / "c").glob("*.wav"))


def test_reperes_seulement_sur_la_grille():
    def suite(g, prevue="far chase", **k):
        d = {"presente": lambda t: t >= 8, "etat": lambda t: 1, **k}
        vues = [(t / 10, g.camera(t / 10, d["presente"](t / 10), d["etat"](t / 10), prevue)) for t in range(0, 400)]
        return [(b[0], b[1]) for a, b in itertools.pairwise(vues) if a[1] != b[1]]

    groupes = {"chase": 3, "far chase": 5}
    assert suite(ce.ReperesDeGrille(groupes)) == [(10.0, "chase"), (13.5, "far chase"), (17.0, "chase"), (20.5, "far chase")]
    # départ donné pendant les repères : retour aussitôt à la caméra prévue
    assert suite(ce.ReperesDeGrille(groupes), etat=lambda t: 4 if t >= 11 else 1) == [(10.0, "chase"), (11.0, "far chase")]
    assert suite(ce.ReperesDeGrille(groupes), presente=lambda t: False) == []
    assert suite(ce.ReperesDeGrille({"chase": 3}), prevue="chase") == []          # pas de Chase reculée


def test_ecart_des_horloges():
    h = EcartHorloges()
    assert h.ecart() is None and h.derive() == 0.0
    for i in range(400):
        gel = 0.0 if i < 3 else 0.74                         # figé au lancement : écarté
        h.noter(100.0 + i, i - gel + (0.3 if i == 200 else 0.0))   # une lecture isolée en retard
    assert h.ecart() == pytest.approx(100.74) and h.derive() < 0.01
    for i in range(400, 600):
        h.noter(100.0 + i, i - 1.24)                         # figé une seconde fois, en pleine course
    assert h.derive() == pytest.approx(0.5)


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg absent")
def test_les_voitures_sont_relevees_sans_que_le_filmage_en_depende(filmer, tmp_path, monkeypatch):
    """Même vidéo, mêmes données, que le relevé marche ou que sa connexion au simulateur reste bloquée."""
    plan, releve = [{"from_s": 0.3, "to_s": 90.0, "group": "Chase"}], Sim(tmp_path / "memoire", lap(1000, 1050, _0=(0.1, 0.0, 3, 3, 1)))
    monkeypatch.setattr("iretro.iracing.car_recorder.PAUSE_S", 0)
    monkeypatch.setattr("iretro.iracing.car_recorder.STOP_S", 0.1)
    monkeypatch.setattr("iretro.iracing.car_recorder.connect", lambda _: releve)
    monkeypatch.setattr("iretro.enregistreur_son.Enregistreur.__enter__", lambda son: releve.done.wait(20))     # lu avant la capture
    marche = filmer(plan, 0.9, 0.0, fin_course_s=40.0)
    assert "1 voitures relevées sur 50 images, 0 manquées" in marche.journal
    assert len(read_car_frames(tmp_path / "courses" / "c").frame) == 50
    (tmp_path / "courses" / "c" / "course_entiere.mp4").unlink()
    monkeypatch.setattr("iretro.iracing.car_recorder.connect", silent)
    bloque = filmer(plan, 0.9, 0.0, fin_course_s=40.0)
    assert "voitures non relevées (la lecture ne s'est pas arrêtée)" in bloque.journal
    assert bloque.m == marche.m and bloque.m["complete"]
