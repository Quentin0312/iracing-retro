import io
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

from iretro import batch_state
from iretro.lot import archive, paths, pc, process, progress, race, recovery, steps, stop
from iretro.lot.journal import Double
from iretro.lot.main import main, sans_detache
from iretro import course_entiere as ce
from iretro import planification as pl
from iretro import perf
from iretro.formats import COURSE, FULL_RACE, REFERENCE_GAP, is_filmed
from iretro.perf import synthetique


def etat(**replays):
    return {"version": 1, "dernier_lot": None, "replays": replays}


def test_selection_nouveaux_et_reprises():
    depuis = 1000.0
    replays = [("vieux.rpy", 500.0), ("b.rpy", 1200.0), ("a.rpy", 1100.0), ("rate.rpy", 400.0),
               ("fini.rpy", 1300.0), ("abandon.rpy", 1300.0), ("trop.rpy", 300.0)]
    e = etat(**{"rate.rpy": {"statut": "echec", "essais": 1},
                "fini.rpy": {"statut": "fait", "essais": 1},
                "abandon.rpy": {"statut": "abandonne", "essais": 3},
                "trop.rpy": {"statut": "echec", "essais": 3}})
    # du plus ancien au plus récent ; l'ancien raté est repris, le vieux jamais vu est ignoré
    assert batch_state.select(replays, e, depuis) == ["rate.rpy", "a.rpy", "b.rpy"]


def test_codes_de_retro():
    assert progress.etapes_apres_retro(0, True) == {"retro": "ok", "course": "ok"}
    assert progress.etapes_apres_retro(0, False) == {"retro": "ok", "course": "ignoree"}
    assert progress.etapes_apres_retro(3, True) == {"retro": "ok", "course": "echec"}
    assert progress.etapes_apres_retro(1, True)["retro"] == "echec"
    assert progress.etapes_apres_retro(-1, False) == {"retro": "echec", "course": "ignoree"}


def test_statut_final():
    base = {"archive": "ok", "retro": "ok", "course": "ok"}
    assert progress.statut_final({**base, "extraction": "ok"}) == "fait"
    assert progress.statut_final({**base, "extraction": "module absent"}) == "fait"
    assert progress.statut_final({**base, "extraction": "echec"}) == "echec"
    assert progress.statut_final({**base, "course": "echec", "extraction": "ok"}) == "echec"
    assert progress.statut_final({**base, "archive": "echec", "extraction": "ok"}) == "echec"


def test_commande_retro():
    cmd = steps.commande_retro("x.rpy", True, "Chase", None)
    assert cmd[1:] == ["-m", "iretro.retro", "x.rpy", "--reprendre", "--sans-montage", "--camera-course", "Chase"]
    assert "--sans-capture" in steps.commande_retro("x.rpy", False, "Chase", 40)
    assert steps.commande_retro("x.rpy", False, "Chase", 40)[-2:] == ["--score-min", "40"]


def test_archivage_copie_sans_toucher_l_original(tmp_path):
    src_dir = tmp_path / "iRacing" / "replay"
    src_dir.mkdir(parents=True)
    src = src_dir / "course.rpy"
    src.write_bytes(b"replay-1")
    racine = tmp_path / "iRacingRetro"
    info = archive.archiver(src, racine / "replays", racine / "courses" / "course")
    assert src.read_bytes() == b"replay-1"                       # original intact
    assert (racine / "replays" / "course.rpy").read_bytes() == b"replay-1"
    assert info["replay_archive"] == "replays/course.rpy"
    rj = json.loads((racine / "courses" / "course" / "replay.json").read_text(encoding="utf-8"))
    assert rj["sha256"] == info["sha256"] and rj["taille"] == 8
    # relancer ne recopie rien et n'écrase rien
    archive.archiver(src, racine / "replays", racine / "courses" / "course")
    assert sorted(p.name for p in (racine / "replays").iterdir()) == ["course.rpy"]
    # même nom, contenu différent : les deux sont gardés
    src.write_bytes(b"replay-2")
    info2 = archive.archiver(src, racine / "replays", racine / "courses" / "course")
    assert len(list((racine / "replays").iterdir())) == 2
    assert info2["replay_archive"] != "replays/course.rpy"
    assert (racine / "replays" / "course.rpy").read_bytes() == b"replay-1"


def test_extraction_a_jour(tmp_path):
    d = tmp_path
    (d / "trace.jsonl.gz").write_text("t")
    assert not steps.extraction_a_jour(d)
    (d / "course.json").write_text(json.dumps({"format": COURSE.name, "version": COURSE.version}))
    past = time.time() - 100  # noqa: TID251
    os.utime(d / "trace.jsonl.gz", (past, past))
    assert steps.extraction_a_jour(d)
    (d / "course_entiere.json").write_text("{}")             # vidéo de la course ajoutée après
    os.utime(d / "course.json", (past - 10, past - 10))
    assert not steps.extraction_a_jour(d)


def test_etat_illisible_garde_et_remplace(tmp_path):
    f = tmp_path / "etat.json"
    f.write_text("{pas du json")
    e = batch_state.load_state(f)
    assert e["replays"] == {}
    assert any(p.name.startswith("etat.illisible") for p in tmp_path.iterdir())
    e["replays"]["a.rpy"] = {"statut": "fait"}
    batch_state.save_state(f, e)
    assert batch_state.load_state(f)["replays"]["a.rpy"]["statut"] == "fait"


def test_verrou(tmp_path):
    v = tmp_path / "lot.verrou"
    with batch_state.Lock(v):
        assert v.exists()
        try:
            with batch_state.Lock(v):
                raise AssertionError("deux lots en même temps")
        except SystemExit:
            pass
    assert not v.exists()


def test_verrou_dit_quels_replays_le_lot_traite(tmp_path):
    v = tmp_path / "lot.verrou"
    with batch_state.Lock(v, ["a.rpy", "b.rpy"]):
        lu = batch_state.read_lock(v)
        assert lu["replays"] == ["a.rpy", "b.rpy"] and lu["pid"] == os.getpid() and lu["started"]
    assert batch_state.read_lock(v) is None


def test_lire_verrou_ancien_format_et_perime(tmp_path):
    v = tmp_path / "lot.verrou"
    v.write_text(str(os.getpid()))                    # verrou d'avant : le pid seul
    assert batch_state.read_lock(v) == {"pid": os.getpid(), "started": None, "replays": []}
    vieux = time.time() - batch_state.LOCK_STALE_S - 10  # noqa: TID251
    os.utime(v, (vieux, vieux))
    assert batch_state.read_lock(v) is None                 # abandonné : un nouveau lot peut partir
    with batch_state.Lock(v):
        pass


def test_verrou_d_un_lot_arrete_abandonne(tmp_path):
    import subprocess
    import sys
    mort = subprocess.Popen([sys.executable, "-c", "pass"])
    mort.wait()
    v = tmp_path / "lot.verrou"
    v.write_text(json.dumps({"pid": mort.pid, "started": "2026-12-20T20:00:00", "replays": ["a.rpy"]}))
    assert batch_state.read_lock(v) is None
    assert batch_state.pid_vivant(os.getpid())


def test_simulation_ne_fait_rien(tmp_path, monkeypatch, capsys):
    rdir = tmp_path / "replay"
    rdir.mkdir()
    (rdir / "ce_soir.rpy").write_bytes(b"x")
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(rdir))
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    main(["--simulation"])
    out = capsys.readouterr().out
    assert "ce_soir.rpy" in out
    assert not (tmp_path / "sorties" / "replays").exists()
    assert not (tmp_path / "sorties" / "lot" / "etat.json").exists()


# ---------- course entière ----------
def test_nom_des_segments():
    assert ce.nom_segment(1, ".mp4") == "course_entiere.mp4"
    assert ce.nom_segment(2, ".mp4") == "course_entiere-02.mp4"


def test_camera_jamais_tv():
    groupes = {"tv1": 1, "chase": 2, "far chase": 3, "blimp": 4}
    assert ce.choisir_camera("Chase", groupes) == "chase"
    assert ce.choisir_camera("TV1", groupes) == "chase"
    assert ce.choisir_camera("Blimp", {"blimp": 4, "gyro": 5}) == "gyro"
    assert ce.choisir_camera("Chase", {"tv1": 1, "scenic": 2}) is None


def test_manifeste_et_course_filmee(tmp_path):
    racine = tmp_path / "iRacingRetro"
    d = racine / "courses" / "c"
    d.mkdir(parents=True)
    v = d / "course_entiere.mp4"
    v.write_bytes(b"v")
    seg = [{"fichier": ce.relatif(v, racine), "debut_s": 491.2, "fin_s": 2100.5}]
    m = ce.manifeste(seg, "Chase", "12", 2)
    assert m["fichier"] == "courses/c/course_entiere.mp4"
    assert m["debut_s"] == 491.2 and m["fin_s"] == 2100.5 and m["camera_changes"] is None
    assert not is_filmed(d)
    FULL_RACE.write(d, m)
    assert json.loads((d / ce.FICHIER_JSON).read_text(encoding="utf-8"))["format"] == "iretro.full-race"
    assert is_filmed(d)
    (d / ce.FICHIER_JSON).write_text(json.dumps({**m, "version": 1}), encoding="utf-8")   # fichier 1.0
    assert is_filmed(d)
    v.rename(d / "autre.mp4")
    assert not is_filmed(d)


# ---------- planification ----------
def test_heure():
    assert pl.verifier_heure("23:30") == "23:30"
    assert pl.verifier_heure("9h05") == "09:05"
    for bad in ("24:00", "23:60", "demain"):
        try:
            pl.verifier_heure(bad)
            raise AssertionError(bad)
        except ValueError:
            pass


def test_commande_planificateur(tmp_path):
    cmd = pl.commande_installer(tmp_path / "t.xml")
    assert cmd[:2] == ["schtasks", "/Create"] and cmd[cmd.index("/XML") + 1] == str(tmp_path / "t.xml")
    assert "/F" in cmd


def test_tache_en_xml(tmp_path):
    """La tâche lance le lot avec le Python courant, depuis le dossier du paquet : ni .venv ni
    script du dépôt supposés (une appli installée la programme aussi)."""
    import xml.etree.ElementTree as ET
    from datetime import date
    xml = pl.task_xml("9h05", ["--eteindre"], user="PC\\pilote", workdir=tmp_path / "appli",
                      executable=str(tmp_path / "Mon Python" / "python.exe"), today=date(2026, 12, 20))
    ns = {"t": pl.TASK_NS}
    t = ET.fromstring(xml)
    assert t.find("t:Triggers/t:CalendarTrigger/t:StartBoundary", ns).text == "2026-12-20T09:05:00"
    assert t.find("t:Triggers/t:CalendarTrigger/t:ScheduleByDay/t:DaysInterval", ns).text == "1"
    # seulement session ouverte : l'appli iRacing a besoin de l'écran
    assert t.find("t:Principals/t:Principal/t:LogonType", ns).text == "InteractiveToken"
    assert t.find("t:Principals/t:Principal/t:RunLevel", ns).text == "LeastPrivilege"
    assert t.find("t:Principals/t:Principal/t:UserId", ns).text == "PC\\pilote"
    exe = t.find("t:Actions/t:Exec", ns)
    assert exe.find("t:Command", ns).text == "cmd.exe"
    assert exe.find("t:Arguments", ns).text == (f'/c title {pl.TITRE_CONSOLE} & '
                                               f'"{tmp_path / "Mon Python" / "python.exe"}" -m iretro.lot --eteindre')
    assert exe.find("t:WorkingDirectory", ns).text == str(tmp_path / "appli")
    assert pl.code_dir() == Path(pl.__file__).resolve().parent.parent
    assert "&amp;" in xml   # le & de cmd est échappé dans le XML


def test_python_console_plutot_que_pythonw(tmp_path):
    (tmp_path / "python.exe").write_bytes(b"")
    assert pl.console_python(str(tmp_path / "pythonw.exe")) == str(tmp_path / "python.exe")
    assert pl.console_python(str(tmp_path / "python.exe")) == str(tmp_path / "python.exe")
    assert pl.lot_command(["--eteindre"], str(tmp_path / "python.exe"))[1:] == ["-m", "iretro.lot", "--eteindre"]


def test_reprise_apres_echec_puis_abandon(tmp_path, monkeypatch):
    import types
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    monkeypatch.setattr(steps, "extraire", lambda nom: progress.OK)
    import iretro.fermeture as f
    monkeypatch.setattr(f, "fermer_iracing", lambda *a, **k: [])
    src = tmp_path / "r.rpy"
    src.write_bytes(b"x")
    a = types.SimpleNamespace(avant_lot=set(), sans_course_entiere=False, camera_course="Chase",
                              score_min=None, duree_max_h=1)
    e = etat()
    codes = iter([3, 0])                       # 1er soir : course entière ratée ; 2e soir : reprise OK
    lances = []
    monkeypatch.setattr(process, "lancer", lambda cmd, d, **k: lances.append(cmd) or next(codes))
    r = race.traiter("r.rpy", src, e, a)
    assert r["statut"] == "echec" and r["etapes"]["retro"] == "ok" and r["etapes"]["course"] == "echec"
    r = race.traiter("r.rpy", src, e, a)
    assert r["statut"] == "fait" and r["essais"] == 2 and "--reprendre" in lances[-1]
    # une course qui échoue toujours est abandonnée au 3e essai
    monkeypatch.setattr(process, "lancer", lambda cmd, d, **k: 1)
    for _ in range(3):
        r = race.traiter("x.rpy", src, e, a)
    assert r["statut"] == "abandonne"


@pytest.mark.parametrize("nom_code, statut", [("CODE_SPECTATEUR", batch_state.SPECTATED), ("CODE_SANS_COURSE", batch_state.NO_RACE),
                                              ("CODE_DEJA_FILMEE", batch_state.DUPLICATE)])
def test_replay_ecarte_sans_etre_retente(tmp_path, monkeypatch, nom_code, statut):
    import types

    from iretro import analyses_view, retro
    from iretro.formats import BATCH_STATE
    from iretro.ecran_capture import CODE_SANS_ECRAN
    from iretro.iracing.display_mode import CODE_NOT_ON_MONITOR
    code = getattr(retro, nom_code)
    assert code == getattr(progress, nom_code) and len(progress.ECARTES) == 3
    assert code not in (0, 1, 2, progress.CODE_COURSE_RATEE, CODE_SANS_ECRAN, CODE_NOT_ON_MONITOR)
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    monkeypatch.setattr(steps, "extraire", lambda nom: pytest.fail("rien à extraire"))
    import iretro.fermeture as f
    monkeypatch.setattr(f, "fermer_iracing", lambda *a, **k: [])
    src = tmp_path / "r.rpy"
    src.write_bytes(b"x")
    a = types.SimpleNamespace(avant_lot=set(), sans_course_entiere=False, camera_course="Chase",
                              score_min=None, duree_max_h=1)
    # raté une première fois avant cette règle : l'échec noté disparaît
    e = etat(**{"r.rpy": {"statut": "echec", "essais": 1, "erreur": "chaîne retro : code 1",
                          "etapes": {"archive": "ok", "retro": "echec", "course": "echec", "extraction": "echec"}}})
    monkeypatch.setattr(process, "lancer", lambda cmd, d, **k: code)
    r = race.traiter("r.rpy", src, e, a)
    assert r["statut"] == statut and "erreur" not in r and r["progress"]["current"] is None
    assert r["etapes"] == {"archive": "ok", "retro": "ignoree", "course": "ignoree"}
    assert batch_state.select([("r.rpy", 10.0)], e, 0.0) == [] and not batch_state.will_retry(r)
    steps.rattraper_une("r.rpy", r)                                  # rien à rattraper non plus
    _valide(BATCH_STATE, BATCH_STATE.stamp(e))
    batch_state.save_state(tmp_path / "sorties" / "lot", e)
    vue = analyses_view.build(tmp_path / "sorties", replays=[("r.rpy", src.stat().st_mtime)], free_bytes=10**12)
    assert vue["queue"] == [] and vue["history"] == []


def test_essai_court():
    cmd = steps.commande_retro("x.rpy", True, "Chase", 70, 2)
    assert cmd[-4:] == ["--score-min", "70", "--course-max-min", "2"] or "--course-max-min" in cmd
    try:
        main(["--essai"])
        raise AssertionError("--essai sans --replay")
    except SystemExit:
        pass


def test_essai_court_refuse_une_course_deja_analysee(tmp_path, monkeypatch):
    """Il réécrirait ses moments forts (les plus forts seulement), puis tout ce qui en est tiré."""
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(tmp_path))
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    (tmp_path / "r.rpy").write_bytes(b"x")
    d = paths.dossier_course("r.rpy")
    d.mkdir(parents=True)
    main(["--essai", "--replay", "r.rpy", "--simulation"])            # jamais analysée : permis
    (d / "moments.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit, match="Essai refusé"):
        main(["--essai", "--replay", "r.rpy"])
    # essai précédent (ou capture coupée) : la vraie analyse refera tout, un nouvel essai est permis
    FULL_RACE.write(d, {"segments": [], "complete": False})
    main(["--essai", "--replay", "r.rpy", "--simulation"])


def test_temps_frais_ignore_la_valeur_d_avant_le_saut():
    from iretro.scan_replay import attendre_temps_frais
    # 491 (périmé) puis la lecture repart de 0 s
    lectures = iter([491.0, 491.0, 0.0, 0.0, 0.016, 0.033, 0.05, 0.066])
    horloge = iter(range(1000))
    t = attendre_temps_frais(lambda: next(lectures), horloge=lambda: next(horloge), dormir=lambda s: None)
    assert t == 0.033


def test_essai_ou_manifeste_faux_a_refaire(tmp_path):
    (tmp_path / "course_entiere.mp4").write_bytes(b"v")
    seg = [{"fichier": "courses/c/course_entiere.mp4", "debut_s": 0.0, "fin_s": 120.0}]
    for m, attendu in ((ce.manifeste(seg, "Chase", "10", 2, complete=False), False),
                       ({**ce.manifeste(seg, "Chase", "10", 2), "debut_s": 491.0}, False),
                       (ce.manifeste(seg, "Chase", "10", 2), True)):
        (tmp_path / ce.FICHIER_JSON).write_text(json.dumps(m), encoding="utf-8")
        assert is_filmed(tmp_path) is attendu


def test_compression_reelle(tmp_path):
    import shutil
    import subprocess
    import pytest
    from iretro import compression as co
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg absent")
    d = tmp_path / "courses" / "c"
    d.mkdir(parents=True)
    src = d / "course_entiere.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=320x240:r=30:d=3",
                    "-f", "lavfi", "-i", "sine=d=3", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(src)],
                   check=True)
    seg = [{"fichier": "courses/c/course_entiere.mp4", "debut_s": 0.0, "fin_s": 3.0}]
    (d / "course_entiere.json").write_text(json.dumps(ce.manifeste(seg, "Chase", "10", 2)), encoding="utf-8")
    assert steps.a_compresser(d)
    assert co.compresser_course(d, remplacer=False, say=lambda m: None)   # --garder-original
    m = json.loads((d / "course_entiere.json").read_text(encoding="utf-8"))
    assert m["fichier"] == "courses/c/course_entiere-hevc.mp4"
    assert m["segments"][0]["original"] == "courses/c/course_entiere.mp4"
    assert src.exists() and (d / "course_entiere-hevc.mp4").exists()     # originale gardée
    assert not steps.a_compresser(d) and is_filmed(d)
    assert not list(d.glob("*.part.mp4"))



def test_compression_remplace_l_originale_par_defaut(tmp_path):
    import shutil
    import subprocess
    import pytest
    from iretro import compression as co
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg absent")
    d = tmp_path / "courses" / "c"
    d.mkdir(parents=True)
    src = d / "course_entiere.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=320x240:r=30:d=2",
                    "-c:v", "libx264", str(src)], check=True)
    seg = [{"fichier": "courses/c/course_entiere.mp4", "debut_s": 0.0, "fin_s": 2.0}]
    (d / "course_entiere.json").write_text(json.dumps(ce.manifeste(seg, "Chase", "10", 2)), encoding="utf-8")
    assert co.compresser_course(d, say=lambda m: None)
    assert not src.exists() and (d / "course_entiere-hevc.mp4").exists()
    m = json.loads((d / "course_entiere.json").read_text(encoding="utf-8"))
    assert "original" not in m["segments"][0] and is_filmed(d)


def test_nom_libre(tmp_path):
    from iretro import compression as co
    p = tmp_path / "course_entiere-hevc.mp4"
    assert co.nom_libre(p) == p
    p.write_bytes(b"x")
    (tmp_path / "course_entiere-hevc-2.mp4").write_bytes(b"x")
    assert co.nom_libre(p) == tmp_path / "course_entiere-hevc-3.mp4"


def test_compression_ne_reprend_pas_la_video_d_un_essai(tmp_path):
    """Lot du 20/12 : la version compressée d'un essai de 2 min existait déjà ; la vraie course
    filmée ensuite n'était pas compressée et le manifeste pointait vers l'essai."""
    import shutil
    import subprocess
    import pytest
    from iretro import compression as co
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg absent")
    d = tmp_path / "courses" / "c"
    d.mkdir(parents=True)
    def video(p, s):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=s=320x240:r=30:d={s}",
                        "-c:v", "libx264", str(p)], check=True)
    essai = d / "course_entiere-hevc.mp4"
    video(essai, 1)
    video(d / "course_entiere.mp4", 4)
    seg = [{"fichier": "courses/c/course_entiere.mp4", "debut_s": 0.0, "fin_s": 4.0}]
    (d / "course_entiere.json").write_text(json.dumps(ce.manifeste(seg, "Chase", "10", 2)), encoding="utf-8")
    assert co.compresser_course(d, say=lambda m: None)
    m = json.loads((d / "course_entiere.json").read_text(encoding="utf-8"))
    assert m["fichier"] == "courses/c/course_entiere-hevc-2.mp4"
    assert essai.exists() and (d / "course_entiere-hevc-2.mp4").exists()   # rien d'écrasé
    assert is_filmed(d)


def test_course_dite_faite_mais_coupee_est_a_refilmer(tmp_path):
    """Simulateur perdu pendant la capture (20/12) : manifeste complete: false, vidéo gardée."""
    d = tmp_path / "c"
    d.mkdir()
    (d / "course_entiere.mp4").write_bytes(b"x")
    seg = [{"fichier": "courses/c/course_entiere.mp4", "debut_s": 0.0, "fin_s": 300.0}]
    (d / "course_entiere.json").write_text(json.dumps(ce.manifeste(seg, "Chase", "10", 2, complete=False)),
                                           encoding="utf-8")
    assert not steps.course_filmee(d)
    (d / "course_entiere.json").write_text(json.dumps(ce.manifeste(seg, "Chase", "10", 2)), encoding="utf-8")
    assert steps.course_filmee(d)


def test_capture_coupee_est_un_echec_sauf_en_essai():
    """Simulateur perdu ou vidéo illisible : retro sort en « course ratée » dès ce lot-ci."""
    seg = [{"fichier": "courses/c/course_entiere.mp4", "debut_s": 0.0, "fin_s": 300.0}]
    assert ce.capture_ratee(None)
    assert not ce.capture_ratee(ce.manifeste(seg, "Chase", "10", 2))
    coupee = ce.manifeste(seg, "Chase", "10", 2, complete=False)
    assert ce.capture_ratee(coupee)
    assert not ce.capture_ratee(coupee, essai=True)


def test_compressee_corrompue_n_est_ni_reprise_ni_ecrasee(tmp_path, monkeypatch):
    from iretro import compression as co

    class Outils:
        ffmpeg = "ffmpeg"

        def lancer(self, args, **k):
            Path(args[-1]).write_bytes(b"y")

    monkeypatch.setattr(co, "defaut_copie", lambda o, s, c, say: "illisible" if c.read_bytes() == b"corrompu" else None)
    src = tmp_path / "course_entiere.mp4"
    src.write_bytes(b"x")
    (tmp_path / "course_entiere-hevc.mp4").write_bytes(b"corrompu")
    dest = co.compresser_fichier(src, Outils(), False, say=lambda m: None)
    assert dest.name == "course_entiere-hevc-2.mp4"
    assert (tmp_path / "course_entiere-hevc.mp4").read_bytes() == b"corrompu"


class OutilsFactices:
    """Compression sans ffmpeg (la relecture des copies est essayée dans test_compression.py)."""
    ffmpeg = "ffmpeg"

    def lancer(self, args, **k):
        Path(args[-1]).write_bytes(b"hevc")


def _course_a_compresser(tmp_path, monkeypatch):
    from iretro import compression as co
    monkeypatch.setattr(co, "nvenc_available", lambda ffmpeg, codec: False)
    monkeypatch.setattr(co, "defaut_copie", lambda *a: None)
    d = tmp_path / "courses" / "c"
    d.mkdir(parents=True)
    (d / "course_entiere.mp4").write_bytes(b"originale")
    seg = [{"fichier": "courses/c/course_entiere.mp4", "debut_s": 0.0, "fin_s": 10.0}]
    (d / "course_entiere.json").write_text(json.dumps(ce.manifeste(seg, "Chase", "10", 2)), encoding="utf-8")
    return co, d


def _segment(d):
    return json.loads((d / "course_entiere.json").read_text(encoding="utf-8"))["segments"][0]


class Coupure(BaseException):
    """Le programme s'arrête net (PC éteint, processus tué)."""


@pytest.mark.parametrize("supprimee", [False, True], ids=["avant la suppression", "après"])
def test_compression_coupee_autour_de_la_suppression_de_l_originale(tmp_path, monkeypatch, supprimee):
    """Audit, défaut 6 : l'originale était supprimée avant la mise à jour du manifeste (course
    refilmée pour rien), et une coupure juste avant la laissait pour toujours."""
    co, d = _course_a_compresser(tmp_path, monkeypatch)
    vraie = Path.unlink

    def coupe(p, *a, **k):
        if p.name != "course_entiere.mp4":
            return vraie(p, *a, **k)
        if supprimee:
            vraie(p, *a, **k)
        raise Coupure

    with monkeypatch.context() as mp:
        mp.setattr(Path, "unlink", coupe)
        with pytest.raises(Coupure):
            co.compresser_course(d, outils=OutilsFactices(), say=lambda m: None)
    assert is_filmed(d)                      # le manifeste pointe déjà vers la version compressée
    assert steps.a_compresser(d)               # le lot sait qu'il reste à finir
    assert co.compresser_course(d, outils=OutilsFactices(), say=lambda m: None)
    assert sorted(p.name for p in d.iterdir()) == ["course_entiere-hevc.mp4", "course_entiere.json"]
    assert "original_to_delete" not in _segment(d) and not steps.a_compresser(d)


def test_originale_impossible_a_supprimer_reste_a_faire(tmp_path, monkeypatch):
    """Vidéo ouverte ailleurs (Windows) : la compression est à finir, puis l'est, ou l'originale
    est gardée si on le demande entre-temps."""
    co, d = _course_a_compresser(tmp_path, monkeypatch)
    vraie = Path.unlink

    def ouverte(p, *a, **k):
        if p.name == "course_entiere.mp4":
            raise PermissionError("utilisée par un autre programme")
        return vraie(p, *a, **k)

    with monkeypatch.context() as mp:
        mp.setattr(Path, "unlink", ouverte)
        assert not co.compresser_course(d, outils=OutilsFactices(), say=lambda m: None)
    assert is_filmed(d) and steps.a_compresser(d)
    assert co.compresser_course(d, remplacer=False, outils=OutilsFactices(), say=lambda m: None)
    assert _segment(d)["original"] == "courses/c/course_entiere.mp4" and not steps.a_compresser(d)
    assert (d / "course_entiere.mp4").exists()


def test_compression_garde_une_nouvelle_capture_du_meme_nom(tmp_path, monkeypatch):
    """Course refilmée avec une suppression encore notée : la nouvelle vidéo n'est pas supprimée."""
    co, d = _course_a_compresser(tmp_path, monkeypatch)
    hevc, neuve = d / "course_entiere-hevc.mp4", d / "course_entiere.mp4"
    hevc.write_bytes(b"ancienne")
    os.utime(hevc, (1000, 1000))
    seg = [{"fichier": "courses/c/course_entiere-hevc.mp4", "debut_s": 0.0, "fin_s": 10.0,
            "original_to_delete": "courses/c/course_entiere.mp4"}]
    (d / "course_entiere.json").write_text(json.dumps(ce.manifeste(seg, "Chase", "10", 2)), encoding="utf-8")
    assert co.compresser_course(d, outils=OutilsFactices(), say=lambda m: None)
    assert neuve.exists() and "original_to_delete" not in _segment(d)


def test_course_refilmee_ne_reprend_pas_l_ancienne_compressee(tmp_path, monkeypatch):
    """Même durée qu'avant : l'ancienne version compressée n'est pas celle de la nouvelle capture."""
    co, d = _course_a_compresser(tmp_path, monkeypatch)
    ancienne = d / "course_entiere-hevc.mp4"
    ancienne.write_bytes(b"ancienne")
    os.utime(ancienne, (1000, 1000))
    assert co.compresser_course(d, outils=OutilsFactices(), say=lambda m: None)
    assert _segment(d)["fichier"] == "courses/c/course_entiere-hevc-2.mp4"
    assert ancienne.read_bytes() == b"ancienne"


def test_noter_avancement():
    from datetime import datetime
    from iretro.lot.progress import noter_avancement
    e, sauvees = {}, []
    t = lambda h: datetime(2026, 12, 20, h, 0, 0)  # noqa: E731
    noter_avancement(e, "capture", sauver=lambda: sauvees.append(1), maintenant=t(20))
    assert e["progress"] == {"current": "capture", "current_since": "2026-12-20T20:00:00", "finished": {}}
    noter_avancement(e, finie="capture", maintenant=t(21))
    noter_avancement(e, "compression", maintenant=t(21))
    assert e["progress"]["finished"] == {"capture": "2026-12-20T21:00:00"}
    assert e["progress"]["current"] == "compression"
    noter_avancement(e, finie="compression", maintenant=t(22))
    assert e["progress"]["current"] is None and e["progress"]["current_since"] is None
    assert sauvees == [1]


# ---------- bouton Arrêter de la page Analyses ----------
def test_lancer_interrompt_l_etape_quand_l_arret_est_demande(tmp_path, monkeypatch):
    import sys
    import threading
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(process, "DELAI_ARRET_PROPRE_S", 10)
    (tmp_path / "lot").mkdir()
    threading.Timer(1.0, lambda: stop.fichier_arret().write_text("")).start()
    t0 = time.monotonic()
    code = process.lancer([sys.executable, "-c", "import time; time.sleep(60)"], 120)
    assert code == process.CODE_ARRETE and time.monotonic() - t0 < 20


def test_une_etape_n_ouvre_jamais_de_fenetre():
    # Avec une console (terminal, console cachée de la tâche du soir ou du bouton Analyser),
    # l'étape la partage ; sans console, elle reçoit une console cachée, jamais une fenêtre.
    assert process.drapeaux_etape(windows=True, console=True) == process.NEW_GROUP
    assert process.drapeaux_etape(windows=True, console=False) == process.NEW_GROUP | process.NO_WINDOW
    assert process.drapeaux_etape(windows=False, console=False) == 0


ETAPE_LONGUE = """
import signal, sys, time
from pathlib import Path
signal.signal(signal.SIGBREAK, signal.default_int_handler)   # comme common.arret_propre
Path(sys.argv[1]).with_name("prete.txt").write_text("")      # prête à recevoir l'arrêt
try:
    for _ in range(600):     # pas de long sleep : sous Windows, CTRL+BREAK ne l'interrompt pas
        time.sleep(0.1)
except KeyboardInterrupt:
    Path(sys.argv[1]).write_text("propre")
"""

LOT_SANS_CONSOLE = """
import sys, threading, time
from pathlib import Path
from iretro.lot import paths, process, stop
racine = Path(sys.argv[1])
paths.DATA_DIR = racine
process.DELAI_ARRET_PROPRE_S = 15
assert not process.a_une_console()
def arreter_quand_prete():
    # L'arrêt est demandé une fois l'étape prête, pas après un délai fixe : sur une machine
    # lente, un CTRL+BREAK arrivé avant son gestionnaire la tuerait (faux échec).
    while not (racine / "prete.txt").exists():
        time.sleep(0.05)
    stop.fichier_arret().write_text("")
threading.Thread(target=arreter_quand_prete, daemon=True).start()
code = process.lancer([sys.executable, "-c", sys.argv[2], str(racine / "etape.txt")], 120)
(racine / "lot.txt").write_text(str(code))
"""


@pytest.mark.windows
@pytest.mark.skipif(sys.prefix != sys.base_prefix,
                    reason="le python.exe d'un venv est un lanceur : il donne sa propre console cachée au vrai Python")
def test_lot_sans_console_arrete_l_etape_proprement_sans_fenetre(tmp_path):
    # Le lot lancé sans console (pythonw, session sans terminal) : l'étape tourne dans une console
    # cachée, et le bouton Arrêter la prévient quand même par CTRL+BREAK (arrêt propre, pas net).
    import subprocess
    (tmp_path / "lot").mkdir()
    detache = 0x00000008      # DETACHED_PROCESS : aucune console pour le lot
    r = subprocess.run([sys.executable, "-c", LOT_SANS_CONSOLE, str(tmp_path), ETAPE_LONGUE],
                       cwd=Path(__file__).parent.parent, creationflags=detache, timeout=60,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "lot.txt").read_text() == str(process.CODE_ARRETE), r.stdout
    assert (tmp_path / "etape.txt").is_file(), r.stdout       # arrêt propre, pas arrêt net


def test_traiter_s_arrete_avant_l_etape_suivante(tmp_path, monkeypatch):
    import types
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    monkeypatch.setattr(stop, "arret_demande", lambda: True)
    src = tmp_path / "r.rpy"
    src.write_bytes(b"x")
    a = types.SimpleNamespace(avant_lot=set(), sans_course_entiere=False, camera_course="Chase", score_min=None, duree_max_h=1)
    try:
        race.traiter("r.rpy", src, etat(), a)
        raise AssertionError("l'arrêt demandé n'a pas arrêté la course")
    except stop.Arrete:
        pass


def test_lot_arrete_remet_la_course_comme_avant_et_n_eteint_pas(tmp_path, monkeypatch):
    import iretro.ecran_capture as ec
    import iretro.fermeture as f
    rdir = tmp_path / "replay"
    rdir.mkdir()
    (rdir / "deja.rpy").write_bytes(b"x")
    (rdir / "neuve.rpy").write_bytes(b"x")
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(rdir))
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    (tmp_path / "sorties" / "lot").mkdir(parents=True)
    avant = {"statut": "fait", "essais": 1, "dernier_essai": "2026-12-19T01:00:00", "etapes": {"retro": "ok"}}
    batch_state.save_state(paths.dossier_lot() / "etat.json", {"version": 1, "dernier_lot": None, "replays": {"deja.rpy": dict(avant)}})
    monkeypatch.setattr(pc, "attendre_sim_ferme", lambda s: True)
    monkeypatch.setattr(paths, "espace_libre_go", lambda: 1000.0)
    monkeypatch.setattr(steps, "extraire", lambda nom: progress.OK)
    monkeypatch.setattr(f, "fermer_iracing", lambda *a, **k: [])
    monkeypatch.setattr(ec, "restaurer", lambda *a, **k: None)
    eteint = []
    monkeypatch.setattr(pc, "eteindre", lambda *a, **k: eteint.append(1))

    def filme_puis_arret(cmd, delai, **k):          # Quentin clique Arrêter pendant le filmage
        stop.fichier_arret().write_text("")
        return process.CODE_ARRETE
    monkeypatch.setattr(process, "lancer", filme_puis_arret)

    assert main(["--replay", "deja", "--replay", "neuve", "--eteindre"]) == 3
    e = batch_state.load_state(paths.dossier_lot() / "etat.json")
    assert e["replays"] == {"deja.rpy": avant}       # remise comme avant (et pas d'essai compté)
    assert "neuve.rpy" not in e["replays"]          # jamais commencée
    assert eteint == [] and not stop.fichier_arret().exists() and not (paths.dossier_lot() / "lot.verrou").exists()


@pytest.mark.parametrize("casque", [False, True])
def test_sans_ecran_le_lot_s_arrete_sans_compter_d_essai(tmp_path, monkeypatch, capsys, casque):
    """Écran virtuel absent, ou jeu qui s'ouvrirait dans le casque VR."""
    import iretro.ecran_capture as ec
    from iretro.iracing.display_mode import CODE_NOT_ON_MONITOR
    code = CODE_NOT_ON_MONITOR if casque else ec.CODE_SANS_ECRAN
    import iretro.fermeture as f
    rdir = tmp_path / "replay"
    rdir.mkdir()
    for n in ("a.rpy", "b.rpy"):
        (rdir / n).write_bytes(b"x")
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(rdir))
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    (tmp_path / "sorties" / "lot").mkdir(parents=True)
    monkeypatch.setattr(pc, "attendre_sim_ferme", lambda s: True)
    monkeypatch.setattr(paths, "espace_libre_go", lambda: 1000.0)
    monkeypatch.setattr(f, "fermer_iracing", lambda *a, **k: [])
    monkeypatch.setattr(ec, "restaurer", lambda *a, **k: None)
    lances, eveille = [], []
    monkeypatch.setattr("iretro.awake.keep_awake", lambda: eveille.append(True))
    monkeypatch.setattr(process, "lancer", lambda cmd, delai, **k: lances.append((cmd, eveille[0])) or code)
    assert main(["--replay", "a", "--replay", "b"]) == 0
    e = batch_state.load_state(paths.dossier_lot() / "etat.json")
    assert len(lances) == 1 and e["replays"] == {n: {"essais": 0, "etapes": {}} for n in ("a.rpy", "b.rpy")}
    assert ("Le jeu ne s'ouvre pas à l'écran" in capsys.readouterr().out) == casque


def test_course_ancienne_arretee_reste_a_analyser(tmp_path, monkeypatch):
    import iretro.ecran_capture as ec
    import iretro.fermeture as f
    rdir = tmp_path / "replay"
    rdir.mkdir()
    ancien = rdir / "ancien.rpy"
    ancien.write_bytes(b"x")
    os.utime(ancien, (1_000_000_000, 1_000_000_000))      # bien avant minuit
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(rdir))
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    (tmp_path / "sorties" / "lot").mkdir(parents=True)
    monkeypatch.setattr(pc, "attendre_sim_ferme", lambda s: True)
    monkeypatch.setattr(paths, "espace_libre_go", lambda: 1000.0)
    monkeypatch.setattr(f, "fermer_iracing", lambda *a, **k: [])
    monkeypatch.setattr(ec, "restaurer", lambda *a, **k: None)

    def arret(cmd, delai, **k):
        stop.fichier_arret().write_text("")
        return process.CODE_ARRETE
    monkeypatch.setattr(process, "lancer", arret)
    assert main(["--replay", "ancien"]) == 3
    e = batch_state.load_state(paths.dossier_lot() / "etat.json")
    assert batch_state.select([("ancien.rpy", 1_000_000_000)], e, batch_state.since(e, time.time())) == ["ancien.rpy"]  # noqa: TID251


def test_lot_d_un_seul_replay_date_le_lot_sans_cacher_les_autres(tmp_path, monkeypatch):
    import iretro.ecran_capture as ec
    import iretro.fermeture as f
    rdir = tmp_path / "replay"
    rdir.mkdir()
    for n in ("a.rpy", "b.rpy"):
        (rdir / n).write_bytes(b"x")
    # Il y a 10 min, mais jamais hier : sans lot précédent, une course est nouvelle depuis minuit.
    recente = max(time.time() - 600, batch_state.start_of_day(time.time()))  # noqa: TID251
    os.utime(rdir / "b.rpy", (recente, recente))
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(rdir))
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    (tmp_path / "sorties" / "lot").mkdir(parents=True)
    monkeypatch.setattr(pc, "attendre_sim_ferme", lambda s: True)
    monkeypatch.setattr(paths, "espace_libre_go", lambda: 1000.0)
    monkeypatch.setattr(f, "fermer_iracing", lambda *a, **k: [])
    monkeypatch.setattr(ec, "restaurer", lambda *a, **k: None)
    monkeypatch.setattr(race, "traiter", lambda nom, src, etat, a, sauver=None: etat["replays"].setdefault(nom, {"statut": "fait"}))
    monkeypatch.setattr(race, "lire_plus_rapide", lambda *a: progress.IGNOREE)
    assert main(["--replay", "a"]) == 0
    e = batch_state.load_state(paths.dossier_lot() / "etat.json")
    assert e["dernier_lot"] is not None
    assert batch_state.select([("b.rpy", recente)], e, batch_state.since(e, time.time())) == ["b.rpy"]  # noqa: TID251


def test_rattrapage_saute_les_courses_de_ce_lot(tmp_path, monkeypatch):
    vues = []
    monkeypatch.setattr(steps, "rattraper_une", lambda nom, e: vues.append(nom))
    steps.rattraper_extractions({"replays": {"a.rpy": {}, "b.rpy": {}}}, {"a.rpy"})
    assert vues == ["b.rpy"]


def test_rattrapage_refait_une_course_de_ce_lot_dont_le_releve_a_change(tmp_path, monkeypatch):
    """Un autre replay de la même course, lu après elle, lui a laissé son relevé, plus long (iretro.same_race)."""
    vues = []
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(steps, "rattraper_une", lambda nom, e: vues.append(nom))
    monkeypatch.setattr(steps, "extraction_a_jour", lambda dossier: dossier.name != paths.dossier_course("a.rpy").name)
    faite = {"etapes": {"extraction": "ok"}}
    steps.rattraper_extractions({"replays": {"a.rpy": faite, "b.rpy": faite}}, {"a.rpy", "b.rpy"})
    assert vues == ["a.rpy"]


def test_duree_cumule_les_essais(tmp_path, monkeypatch):
    import types
    import iretro.fermeture as f
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    monkeypatch.setattr(f, "fermer_iracing", lambda *a, **k: [])
    (tmp_path / "sorties" / "lot").mkdir(parents=True)
    monkeypatch.setattr(process, "lancer", lambda cmd, d, **k: 0)
    monkeypatch.setattr(steps, "a_compresser", lambda d: False)
    monkeypatch.setattr(steps, "course_filmee", lambda d: True)
    monkeypatch.setattr(steps, "extraire", lambda n: progress.ECHEC)
    src = tmp_path / "r.rpy"
    src.write_bytes(b"x")
    a = types.SimpleNamespace(avant_lot=set(), sans_course_entiere=False, camera_course="Chase", score_min=None, duree_max_h=1)
    e = etat(**{"r.rpy": {"essais": 1, "statut": "echec", "duree_min": 40.0, "etapes": {}}})
    assert race.traiter("r.rpy", src, e, a)["duree_min"] >= 40.0


def test_arret_pendant_une_etape_de_donnees_ne_compte_pas_d_echec(tmp_path, monkeypatch):
    import types
    import iretro.fermeture as f
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    monkeypatch.setattr(f, "fermer_iracing", lambda *a, **k: [])
    (tmp_path / "sorties" / "lot").mkdir(parents=True)
    monkeypatch.setattr(process, "lancer", lambda cmd, d, **k: 0)
    monkeypatch.setattr(steps, "a_compresser", lambda d: False)
    monkeypatch.setattr(steps, "course_filmee", lambda d: True)

    def extraction_arretee(nom):               # Quentin clique Arrêter pendant la lecture des données
        stop.fichier_arret().write_text("")
        return progress.ECHEC
    monkeypatch.setattr(steps, "extraire", extraction_arretee)
    src = tmp_path / "r.rpy"
    src.write_bytes(b"x")
    a = types.SimpleNamespace(avant_lot=set(), sans_course_entiere=False, camera_course="Chase", score_min=None, duree_max_h=1)
    try:
        race.traiter("r.rpy", src, etat(), a)
        raise AssertionError("l'arrêt pendant l'extraction a été noté comme un échec")
    except stop.Arrete:
        pass


@pytest.fixture
def soir(tmp_path, monkeypatch):
    """Un soir de trois courses, sans iRacing : `lances` dit dans l'ordre ce que le lot lance, `codes` ce que chaque lecture répond."""
    import types
    import iretro.common as common
    import iretro.ecran_capture as ec
    import iretro.fermeture as f
    faits = types.SimpleNamespace(lances=[], codes={}, ouverts=set(), remis=0, envois=0, place=1000.0)
    rdir = tmp_path / "replay"
    rdir.mkdir()
    for heure, n in enumerate("abc", 19):
        (rdir / f"{n}.rpy").write_bytes(b"x" * heure)
        os.utime(rdir / f"{n}.rpy", (datetime(2026, 12, 30, heure).timestamp(),) * 2)
    monkeypatch.setenv("IRETRO_REPLAY_DIR", str(rdir))
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    monkeypatch.setattr(common, "IRACING_VIDEOS", tmp_path / "videos")
    (tmp_path / "sorties" / "lot").mkdir(parents=True)
    monkeypatch.setattr(pc, "attendre_sim_ferme", lambda s: True)
    monkeypatch.setattr(paths, "espace_libre_go", lambda: faits.place)
    monkeypatch.setattr(f, "instantane", lambda: set(faits.ouverts))
    monkeypatch.setattr(f, "fermer_iracing", lambda *a, **k: [])
    monkeypatch.setattr(ec, "restaurer", lambda *a, **k: None)
    monkeypatch.setattr(steps, "a_compresser", lambda d: False)
    monkeypatch.setattr(steps, "controler_son", lambda d: None)
    monkeypatch.setattr(steps, "envoyer_a_distance", lambda: setattr(faits, "envois", faits.envois + 1))
    for etape in ("extraire", "analyser", "comparer", "telemetrie", "dessiner_tour", "evenements"):
        monkeypatch.setattr(steps, etape, lambda nom: progress.OK)
    monkeypatch.setattr(recovery, "remettre_apres_lecture_tuee", lambda avant: setattr(faits, "remis", faits.remis + 1))
    monkeypatch.setattr(recovery, "reprendre_lecture_morte", lambda: None)

    def lancer(cmd, delai, **k):
        module, nom = cmd[2].removeprefix("iretro."), Path(cmd[3]).stem
        faits.lances.append(f"{module} {nom}")
        code = faits.codes.get(f"{module} {nom}", 0)
        return code() if callable(code) else code
    monkeypatch.setattr(process, "lancer", lancer)
    faits.courses = lambda: batch_state.load_state(paths.dossier_lot())["replays"]
    faits.analyser = lambda: main(["--depuis", "2026-12-30"])
    return faits


def test_les_plus_rapides_se_lisent_apres_toutes_les_courses(soir):
    # Lus chacun après la sienne, ils faisaient attendre la suivante un quart d'heure de plus.
    soir.codes = {"retro b": 1, "seen_laps c": 2}
    assert soir.analyser() == 0
    assert soir.lances == ["retro a", "retro b", "retro c", "seen_laps a", "seen_laps c"], "b, ratée, n'a pas de tour à lire"
    r = soir.courses()
    assert [r[n]["statut"] for n in ("a.rpy", "b.rpy", "c.rpy")] == ["fait", "echec", "fait"]
    assert [r[n]["etapes"].get("plus_rapide") for n in ("a.rpy", "b.rpy", "c.rpy")] == ["ok", None, "ignoree"]
    assert r["a.rpy"]["progress"]["current"] is None and list(r["a.rpy"]["progress"]["finished"])[-2:] == ["telemetrie", "plus_rapide"]
    assert soir.envois == 2, "les courses sont envoyées sans attendre, puis les tours lus"


@pytest.mark.parametrize("code, dit, essais", [(1, "echec", 1), (-1, "echec", 1), (process.CODE_FIGEE, "echec", 2), (OSError("disque absent"), "echec", 1)])
def test_une_lecture_ratee_manque_seulement(soir, code, dit, essais):
    def rater():
        if isinstance(code, Exception):
            raise code
        return code
    soir.codes = {"seen_laps a": rater}
    assert main(["--replay", "a", "--replay", "b"]) == 0
    assert soir.lances == ["retro a", "retro b"] + ["seen_laps a"] * essais + ["seen_laps b"]
    r = soir.courses()
    assert r["a.rpy"]["statut"] == "fait" and r["a.rpy"]["etapes"]["plus_rapide"] == dit and r["a.rpy"]["progress"]["current"] is None
    assert r["b.rpy"]["etapes"]["plus_rapide"] == "ok"
    assert soir.remis == essais + 1 - isinstance(code, Exception), "iRacing est remis en ordre après chaque essai"


def test_arreter_pendant_une_lecture_garde_les_courses_faites(soir):
    def cliquer():
        r = soir.courses()["a.rpy"]
        assert r["statut"] == "fait" and r["progress"]["current"] == "plus_rapide", "la page la dit prête, et ce qui se filme"
        stop.fichier_arret().write_text("")
        return process.CODE_ARRETE
    soir.codes = {"seen_laps a": cliquer}
    assert soir.analyser() == 3
    assert soir.lances[-1] == "seen_laps a" and soir.envois == 1
    assert {(e["statut"], e["etapes"].get("plus_rapide")) for e in soir.courses().values()} == {("fait", "echec"), ("fait", None)}


def test_un_pc_coupe_pendant_une_lecture_ne_fait_rien_refaire(soir):
    # Sa course restait « en cours » : la nuit suivante recommençait par elle, et une lecture qui plantait le PC bloquait les autres.
    class Coupure(BaseException):
        pass

    def couper():
        raise Coupure
    soir.codes = {"seen_laps a": couper}
    with pytest.raises(Coupure):
        main(["--replay", "a"])
    f = paths.dossier_lot() / "etat.json"
    e = batch_state.load_state(f)
    e["replays"]["a.rpy"]["progress"].update(current="plus_rapide", current_since="2026-12-31T04:00:00")      # rien n'a pu être remis
    batch_state.save_state(f, e)
    soir.lances.clear()
    assert soir.analyser() == 0
    assert soir.lances == ["retro b", "retro c", "seen_laps b", "seen_laps c"]
    a = soir.courses()["a.rpy"]
    assert a["statut"] == "fait" and a["etapes"]["plus_rapide"] == "echec" and a["progress"]["current"] is None and "erreur" not in a


@pytest.mark.parametrize("avant, ensuite, lu", [(set(), {"iracingui.exe"}, False), ({"iracingui.exe"}, {"iracingui.exe"}, True)])
def test_iracing_rouvert_pendant_l_analyse_n_est_pas_pris_a_quentin(soir, avant, ensuite, lu):
    # Le lot referme ce qu'il ouvre : l'application rouverte depuis, c'est lui qui s'apprête à courir.
    soir.ouverts = avant
    soir.codes = {"retro a": lambda: setattr(soir, "ouverts", ensuite) or 0}
    assert main(["--replay", "a"]) == 0
    assert soir.lances == ["retro a"] + ["seen_laps a"] * lu and soir.courses()["a.rpy"]["statut"] == "fait"


@pytest.mark.parametrize("codes, lances", [
    ({"retro c": 4}, ["retro a", "retro b", "retro c"]),                                      # écran virtuel disparu
    ({"seen_laps a": 7}, ["retro a", "retro b", "retro c", "seen_laps a"])])                  # le jeu ne s'ouvre pas à l'écran
def test_sans_ecran_les_plus_rapides_ne_s_essaient_pas_un_par_un(soir, codes, lances):
    soir.codes = codes
    assert soir.analyser() == 0 and soir.lances == lances
    assert {n: e.get("statut") for n, e in soir.courses().items()} == {"a.rpy": "fait", "b.rpy": "fait", "c.rpy": None if "retro c" in codes else "fait"}


def test_rien_a_lire_sans_place_ni_pour_un_essai(soir, monkeypatch):
    soir.codes = {"retro a": lambda: setattr(soir, "place", 1.0) or 0}
    assert main(["--replay", "a"]) == 0 and soir.lances == ["retro a"]
    soir.lances, soir.codes, soir.place = [], {}, 1000.0
    monkeypatch.setattr(steps, "analyse_a_garder", lambda dossier: False)
    assert main(["--replay", "a", "--essai"]) == 0 and soir.lances == ["retro a"]


def test_arret_pendant_le_rattrapage_ne_change_rien(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    (tmp_path / "sorties" / "lot").mkdir(parents=True)
    monkeypatch.setattr(steps, "extraction_a_jour", lambda d: False)

    def extraction_arretee(nom):
        stop.fichier_arret().write_text("")
        return progress.ECHEC
    monkeypatch.setattr(steps, "extraire", extraction_arretee)
    e = {"version": 1, "replays": {"a.rpy": {"statut": "fait", "etapes": {"retro": "ok", "extraction": "ok"}}}}
    steps.rattraper_extractions(e)
    assert e["replays"]["a.rpy"]["etapes"]["extraction"] == "ok"


def test_course_deja_faite_recoit_sa_comparaison(tmp_path, monkeypatch):
    """Une course analysée avant l'étape `comparaison` la reçoit au lot suivant, et une seule fois."""
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    folder = paths.dossier_course("a.rpy")
    synthetique.ecrire(folder)
    perf.analyser_dossier(folder)
    for step in ("extraction", "analyse", "telemetrie", "evenements"):
        monkeypatch.setattr(steps, f"{step}_a_jour", lambda d: True)
    e = {"etapes": {"retro": "ok", "extraction": "ok", "analyse": "ok"}}
    steps.rattraper_une("a.rpy", e)
    assert e["etapes"]["comparaison"] == "ok" and REFERENCE_GAP.load(folder)["lap_gap"]
    monkeypatch.setattr(steps, "comparer", lambda nom: pytest.fail("déjà à jour"))
    steps.rattraper_une("a.rpy", e)


def test_capture_interrompue_ne_laisse_ni_video_ni_son_partiels(tmp_path):
    from iretro.iracing.videos import discard_interrupted_capture, snapshot
    vdir = tmp_path / "videos"
    vdir.mkdir()
    ancienne = vdir / "ancienne.mp4"
    ancienne.write_bytes(b"x")
    avant = snapshot(vdir)
    (vdir / "partielle.mp4").write_bytes(b"y" * 100)       # laissée par iRacing à l'arrêt
    son = tmp_path / "course_entiere.wav"
    son.write_bytes(b"z")
    dits = []
    discard_interrupted_capture(vdir, avant, [son], say=dits.append)
    assert ancienne.exists() and not (vdir / "partielle.mp4").exists() and not son.exists()
    assert any("interrompue" in d for d in dits)


def test_python_verifie_avant_de_programmer(tmp_path, monkeypatch):
    pl.verifier_python(sys.executable)      # le Python des tests a les dépendances du lot
    with pytest.raises(pl.PlanificationError, match="Impossible de lancer"):
        pl.verifier_python(str(tmp_path / "python.exe"))
    monkeypatch.setattr(pl, "MODULES_DU_LOT", ("iretro.lot.main", "module_absent_du_venv"))
    with pytest.raises(pl.PlanificationError, match="ne peut pas lancer.*module_absent_du_venv"):
        pl.verifier_python(sys.executable)


def _valide(fmt, doc):
    from jsonschema import Draft202012Validator
    schema = json.loads(fmt.schema.read_text(encoding="utf-8"))
    assert list(Draft202012Validator(schema).iter_errors(doc)) == []


def test_replay_json_versionne_et_ancien_relu(tmp_path):
    from iretro.formats import REPLAY_ARCHIVE
    src = tmp_path / "course.rpy"
    src.write_bytes(b"replay-1")
    course = tmp_path / "courses" / "course"
    archive.archiver(src, tmp_path / "replays", course)
    doc = json.loads((course / "replay.json").read_text(encoding="utf-8"))
    assert doc["format"] == "iretro.replay-archive" and doc["version"] == REPLAY_ARCHIVE.version
    _valide(REPLAY_ARCHIVE, doc)
    ancien = {"version": 1, "replay": "course.rpy", "replay_archive": "replays/course.rpy", "origine": "x",
              "taille": 8, "sha256": doc["sha256"], "archive_le": "2026-12-19T01:00:00"}
    (course / "replay.json").write_text(json.dumps(ancien), encoding="utf-8")
    assert REPLAY_ARCHIVE.load(course)["sha256"] == doc["sha256"]
    _valide(REPLAY_ARCHIVE, ancien)


def test_etat_du_lot_versionne_et_ancien_relu(tmp_path):
    from iretro.formats import BATCH_STATE, FormatError
    ancien = {"version": 1, "dernier_lot": None,
              "replays": {"a.rpy": {"statut": "fait", "essais": 1, "etapes": {"extraction": "module absent"}}}}
    _valide(BATCH_STATE, ancien)
    (tmp_path / "etat.json").write_text(json.dumps(ancien), encoding="utf-8")
    e = batch_state.load_state(tmp_path)
    assert e["replays"]["a.rpy"]["statut"] == "fait"
    batch_state.save_state(tmp_path, e)
    doc = json.loads((tmp_path / "etat.json").read_text(encoding="utf-8"))
    assert doc["format"] == "iretro.batch-state" and doc["version"] == "1.3"
    _valide(BATCH_STATE, doc)
    # écrit par un outil plus récent : refusé, jamais écrasé
    (tmp_path / "etat.json").write_text(json.dumps({**doc, "version": "2.0"}), encoding="utf-8")
    with pytest.raises(FormatError):
        batch_state.load_state(tmp_path)


def test_essais_relus_a_l_usage(monkeypatch, tmp_path):
    """Le nombre d'essais vient du réglage relu à chaque appel, pas d'une constante figée à l'import."""
    cfg = tmp_path / "config.toml"
    cfg.write_text("[lot]\nmax_essais = 5\n", encoding="utf-8")
    monkeypatch.setenv("IRETRO_CONFIG", str(cfg))
    assert batch_state.max_tries() == 5
    assert batch_state.will_retry({"statut": "echec", "essais": 4})


def test_etat_inaccessible_un_instant_n_est_pas_mis_de_cote(tmp_path, monkeypatch):
    """Antivirus ou fichier ouvert ailleurs : l'erreur remonte, le bon fichier n'est jamais écarté."""
    f = tmp_path / "etat.json"
    batch_state.save_state(f, batch_state.reset_entries(["a.rpy"]))
    lire = Path.read_bytes

    def verrouille(self):
        if self.name == "etat.json":
            raise PermissionError("fichier ouvert ailleurs")
        return lire(self)
    monkeypatch.setattr(Path, "read_bytes", verrouille)
    monkeypatch.setattr("iretro.formats.core.READ_FOR_S", 0.05)
    with pytest.raises(OSError):
        batch_state.load_state(tmp_path)
    monkeypatch.undo()
    assert sorted(x.name for x in tmp_path.iterdir()) == ["etat.json"]
    assert batch_state.load_state(tmp_path)["replays"] == {"a.rpy": {"essais": 0, "etapes": {}}}


# ---------- étape figée, lot mort en route ----------
ETAPE_MUETTE = "import time; print('course entière : 5 min de course filmées', flush=True); time.sleep(120)"


def test_etape_figee_arretee_net_avec_sa_cause(tmp_path, monkeypatch, capsys):
    # Une étape qui n'écrit plus rien et ne touche plus aucun fichier surveillé est arrêtée net,
    # bien avant le temps limite, et le journal dit pourquoi et où elle en était.
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(process, "VERIF_SILENCE_S", 0.2)
    (tmp_path / "lot").mkdir()
    t0 = time.monotonic()
    code = process.lancer([sys.executable, "-c", ETAPE_MUETTE], 600, surveiller=[tmp_path / "course"], silence_max_s=2)
    sortie = capsys.readouterr().out
    assert code == process.CODE_FIGEE and time.monotonic() - t0 < 30
    assert "Étape figée" in sortie and "5 min de course filmées" in sortie.split("Étape figée")[1]


ETAPE_QUI_ECRIT = """
import sys, time
from pathlib import Path
video = Path(sys.argv[1]) / "course_entiere.part.mp4"
video.parent.mkdir(parents=True, exist_ok=True)
with video.open("wb") as f:                # la vidéo compressée grossit, rien n'est écrit au journal
    for _ in range(25):
        f.write(b"x" * 1000)
        f.flush()
        time.sleep(0.2)
"""


def test_etape_qui_fait_grossir_ses_fichiers_n_est_pas_figee(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(process, "VERIF_SILENCE_S", 0.2)
    (tmp_path / "lot").mkdir()
    course = tmp_path / "course"
    code = process.lancer([sys.executable, "-c", ETAPE_QUI_ECRIT, str(course)], 600, surveiller=[course],
                      silence_max_s=2)
    assert code == 0


def test_signe_de_vie_et_silence(tmp_path):
    assert process.signe_de_vie([tmp_path / "absent"]) == (0, 0, 0.0)
    (tmp_path / "clips").mkdir()
    f = tmp_path / "clips" / "c01.mp4"
    f.write_bytes(b"x")
    os.utime(f, (5_000, 5_000))
    avant = process.signe_de_vie([tmp_path])
    assert avant == (1, 1, 5_000)
    f.write_bytes(b"xx")
    os.utime(f, (5_000, 5_000))                 # date en retard (fichier ouvert sous Windows) :
    assert process.signe_de_vie([tmp_path]) != avant  # la taille suffit à voir qu'il grossit
    (tmp_path / "course_entiere.wav").write_bytes(b"son")   # le son s'enregistre tout seul : pas un signe
    assert process.signe_de_vie([tmp_path]) == (1, 2, 5_000)
    assert process.silence_s(6_000, derniere_ligne=4_000, dernier_changement=5_000) == 1_000


def test_detache_jamais_relance_sans_fin():
    # argparse accepte --det pour --detache : le lot lancé ne doit pas le recevoir.
    assert sans_detache(["--det", "--replay", "r.rpy"]) == ["--replay", "r.rpy"]
    assert sans_detache(["--detache", "--depuis", "2026-12-18"]) == ["--depuis", "2026-12-18"]


def test_verrou_rafraichi_par_le_lot_vivant(tmp_path):
    # Un lot qui dure plus de 12 h n'est jamais pris pour mort : il rafraîchit son verrou.
    with batch_state.Lock(tmp_path):
        f = tmp_path / batch_state.LOCK_NAME
        os.utime(f, (1_000, 1_000))
        assert batch_state.read_lock(tmp_path) is None          # vu comme abandonné…
        batch_state.touch_lock(tmp_path)
        assert batch_state.read_lock(tmp_path) is not None      # …jusqu'au signe de vie suivant
    batch_state.touch_lock(tmp_path)                            # plus de verrou : rien à faire


def test_simulateur_ferme_seulement_sur_un_replay_hors_ligne():
    class Ir(dict):
        pass
    assert recovery.replay_hors_ligne(Ir(IsReplayPlaying=True, IsOnTrack=False, WeekendInfo={"SimMode": "replay"}))
    assert not recovery.replay_hors_ligne(Ir(IsReplayPlaying=True, IsOnTrack=False, WeekendInfo={"SimMode": "full"}))
    assert not recovery.replay_hors_ligne(Ir(IsReplayPlaying=False, IsOnTrack=True, WeekendInfo={"SimMode": "full"}))
    assert not recovery.replay_hors_ligne(Ir())                      # connexion muette : on ne sait pas


def test_capture_figee_retentee_une_fois(tmp_path, monkeypatch):
    import types
    import iretro.fermeture as f
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    monkeypatch.setattr(steps, "extraire", lambda nom: progress.OK)
    monkeypatch.setattr(f, "fermer_iracing", lambda *a, **k: [])
    remises = []
    monkeypatch.setattr(recovery, "remettre_apres_capture_tuee", lambda nom, depuis: remises.append(nom))
    monkeypatch.setattr(recovery, "lacher_son", lambda: None)
    src = tmp_path / "r.rpy"
    src.write_bytes(b"x")
    a = types.SimpleNamespace(avant_lot=set(), sans_course_entiere=False, camera_course="Chase",
                              score_min=None, duree_max_h=1)
    codes, surveilles = iter([process.CODE_FIGEE, 0]), []
    monkeypatch.setattr(process, "lancer", lambda cmd, d, **k: surveilles.append(k.get("surveiller")) or next(codes))
    r = race.traiter("r.rpy", src, etat(), a)
    assert r["etapes"]["retro"] == "ok" and remises == ["r.rpy"] and len(surveilles) == 2
    assert paths.dossier_course("r.rpy") in surveilles[0]      # dossier de la course surveillé
    monkeypatch.setattr(process, "lancer", lambda cmd, d, **k: process.CODE_FIGEE)
    r = race.traiter("r2.rpy", src, etat(), a)                 # figée deux fois : échec, cause notée
    assert r["etapes"]["retro"] == "echec" and "figée" in r["erreur"]


def test_lot_mort_en_pleine_capture_remis_en_ordre(tmp_path, monkeypatch, capsys):
    # Le lot du 21/12 a disparu en pleine capture de la course 9 : replay resté « en cours »,
    # iRacing ouvert sur le replay, vidéo commencée dans le dossier d'iRacing, son partiel.
    import iretro.common as common
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path / "sorties")
    videos = tmp_path / "videos"
    videos.mkdir()
    monkeypatch.setattr(common, "IRACING_VIDEOS", videos)
    debut = datetime(2026, 12, 21, 22, 44, 0)
    vieille, partielle = videos / "vieille.mp4", videos / "2026-12-21 22-46-37_0_0.mp4"
    vieille.write_bytes(b"x")
    partielle.write_bytes(b"")
    os.utime(vieille, (debut.timestamp() - 3600,) * 2)
    os.utime(partielle, (debut.timestamp() + 120,) * 2)
    plus_tard = videos / "filmee-par-quentin.mp4"          # le lendemain, par Quentin : gardée
    plus_tard.write_bytes(b"q")
    os.utime(plus_tard, (debut.timestamp() + 2 * 86400,) * 2)
    son = paths.dossier_course("rf_1600_oulton_park9.rpy") / "course_entiere.wav"
    son.parent.mkdir(parents=True)
    son.write_bytes(b"w")
    rangee = son.with_name("course_entiere.mp4")            # déjà rangée, jamais datée (pas de manifeste)
    rangee.write_bytes(b"v")
    os.utime(rangee, (debut.timestamp() + 1500,) * 2)
    faits = []
    monkeypatch.setattr(recovery, "fermer_sim_orphelin", lambda: faits.append("simulateur"))
    monkeypatch.setattr(recovery, "remettre_son_et_appli", lambda: faits.append("son"))
    import iretro.ecran_capture as ecran
    monkeypatch.setattr(ecran, "restaurer", lambda say=print: faits.append("écran"))
    e = etat(**{"rf_1600_oulton_park9.rpy": {"statut": "en_cours", "essais": 1, "etapes": {"archive": "ok"},
                                             "progress": {"current": "capture", "current_since": debut.isoformat(),
                                                          "finished": {}}},
                "rf_1600_oulton_park8.rpy": {"statut": "fait", "essais": 1, "etapes": {}}})
    morts = recovery.lots_morts(e)
    assert morts == [("rf_1600_oulton_park9.rpy", "capture", debut.timestamp())]
    sauvees, ouvert = [], []
    monkeypatch.setattr("iretro.fermeture.sim_ouvert", lambda: ouvert.append(1) or True)
    monkeypatch.setattr(recovery, "remettre_mode_affichage", lambda: pytest.fail("Quentin est peut-être en course"))
    recovery.reprendre_apres_lot_mort(e, morts, sauver=lambda: sauvees.append(1))
    r = e["replays"]["rf_1600_oulton_park9.rpy"]
    assert faits == ["simulateur", "écran", "son"] and sauvees == [1] and ouvert
    assert r["statut"] == "echec" and "capture" in r["erreur"] and r["progress"]["current"] is None
    if os.name != "nt":                   # l'heure de création ne se règle pas sous Windows
        assert vieille.exists() and plus_tard.exists()
        assert not partielle.exists() and not son.exists() and not rangee.exists()
    assert "s'est arrêté net pendant « capture »" in capsys.readouterr().out
    assert batch_state.select([("rf_1600_oulton_park9.rpy", 0)], e, 1) == ["rf_1600_oulton_park9.rpy"]


@pytest.mark.parametrize("ouvert_apres", [False, True])
def test_une_lecture_tuee_net_est_remise_en_ordre_avant_le_lot(tmp_path, monkeypatch, capsys, ouvert_apres):
    # iRacing, ouvert par la lecture, enregistre encore : le lot attendait des heures qu'il se ferme, puis se reportait.
    import iretro.common as common
    from iretro.formats import write_json
    from iretro.seen_laps import cut_short, filming, note
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr(filming, "remove_cameras", lambda: faits.append("caméras"))
    films, faits, ouvert = tmp_path / "courses" / "une" / "seen_laps_films", [], [True]
    (films / "5-H60").mkdir(parents=True)
    (films / "5-H60" / "film.mp4").write_bytes(b"x")
    monkeypatch.setattr("iretro.fermeture.sim_ouvert", lambda: ouvert[0])
    monkeypatch.setattr(recovery, "fermer_sim_orphelin", lambda: faits.append("simulateur") or ouvert.__setitem__(0, ouvert_apres))
    for nom, fait in (("remettre_ecran", "écran"), ("remettre_son_et_appli", "son")):
        monkeypatch.setattr(recovery, nom, lambda fait=fait: faits.append(fait))
    recovery.reprendre_lecture_morte()
    assert faits == [], "rien n'a été laissé : rien n'est touché"
    write_json(note(), {"films": str(films)})
    recovery.reprendre_lecture_morte()
    assert faits[:3] == ["simulateur", "écran", "son"] and "arrêtée net" in capsys.readouterr().out
    if ouvert_apres:
        assert films.exists() and cut_short(), "Quentin s'en sert : ce qui reste attend la prochaine fois"
    else:
        assert faits[3:] == ["caméras"] and not films.exists() and not cut_short()


def test_un_fichier_occupe_n_arrete_pas_l_analyse(tmp_path, monkeypatch, capsys):
    import iretro.common as common
    from iretro.formats import write_json
    from iretro.seen_laps import cut_short, filming, note

    def occupe():
        raise PermissionError("utilisé par un autre programme")
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr("iretro.fermeture.sim_ouvert", lambda: False)
    monkeypatch.setattr(recovery, "remettre_iracing", lambda: None)
    monkeypatch.setattr(filming, "remove_cameras", occupe)
    write_json(note(), {"films": str(tmp_path / "films")})
    recovery.reprendre_lecture_morte()
    assert cut_short() and "non effacés" in capsys.readouterr().out, "nouvel essai à la prochaine analyse"


@pytest.mark.parametrize("tuee, a_remettre, ferme", [(True, ["app.ini"], True), (True, [], False), (False, [], False)])
def test_seul_l_iracing_de_la_lecture_se_referme(tmp_path, monkeypatch, tuee, a_remettre, ferme):
    # Figé, il ne répond plus : ses réglages encore à remettre disent que c'est le sien. Sans eux, Quentin l'a rouvert depuis ;
    # sans lecture arrêtée net, il l'a ouvert pendant que la course se compressait.
    import iretro.common as common
    from iretro.formats import write_json
    from iretro.seen_laps import note
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr("iretro.fermeture.sim_ouvert", lambda: True)
    monkeypatch.setattr("iretro.ecran_capture.reglages_a_remettre", lambda: a_remettre)
    faits = []
    monkeypatch.setattr("iretro.fermeture.fermer_iracing", lambda avant, ir, say=print: faits.append(avant))
    for nom in ("lacher_son", "remettre_mode_affichage", "remettre_iracing"):
        monkeypatch.setattr(recovery, nom, lambda: None)
    if tuee:
        write_json(note(), {"films": str(tmp_path / "films")})
    recovery.remettre_apres_lecture_tuee({"discord.exe"})
    assert faits == ([{"discord.exe"}] if ferme else [])


def test_lot_mort_detecte_seulement_verrou_pris(tmp_path, monkeypatch):
    # Un autre lot vivant tient le verrou : son replay « en cours » n'est pas celui d'un lot mort,
    # rien n'est touché. Le lot mort (pid disparu) ne bloque pas : son verrou est ignoré.
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path)
    (tmp_path / "lot").mkdir()
    batch_state.save_state(tmp_path / "lot", etat(**{"r.rpy": {"statut": "en_cours", "essais": 1, "etapes": {},
                                                             "progress": {"current": "capture"}}}))
    monkeypatch.setattr("iretro.launch_replay.list_replays", lambda: [])
    appels = []
    monkeypatch.setattr(recovery, "reprendre_apres_lot_mort", lambda etat, morts, sauver=None: appels.append(morts))
    (tmp_path / "lot" / "lot.verrou").write_text(json.dumps({"pid": os.getpid()}))
    with pytest.raises(SystemExit):
        main([])
    assert appels == []
    (tmp_path / "lot" / "lot.verrou").write_text(json.dumps({"pid": 2 ** 22 + 12345}))   # lot mort
    main([])
    assert appels == [[("r.rpy", "capture", None)]]


def test_lot_detache(monkeypatch, capsys):
    vus = {}
    monkeypatch.setattr("iretro.filet.demarrer_detache",
                        lambda cmd, cwd=None, console=False, **k: vus.update(cmd=cmd, console=console) or 4321)
    assert main(["--detache", "--replay", "r.rpy", "--eteindre"]) == 0
    assert vus["cmd"][-5:] == ["-m", "iretro.lot", "--replay", "r.rpy", "--eteindre"] and vus["console"]
    assert "4321" in capsys.readouterr().out


def test_etape_courte_sans_chien_de_garde(tmp_path, monkeypatch):
    # Extraction, analyse : rien à surveiller, seul leur temps limite compte (un calcul muet n'est pas figé).
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(process, "VERIF_SILENCE_S", 0.2)
    (tmp_path / "lot").mkdir()
    assert process.lancer([sys.executable, "-c", "import time; time.sleep(2)"], 600, silence_max_s=0.5) == 0


def test_appli_iracing_d_un_lot_mort_fermee_et_remise_en_place(monkeypatch):
    # Essai du 21/12 : l'appli iRacing ouverte par le lot mort restait ouverte, sur l'écran virtuel.
    # Elle est fermée avec le simulateur si la chaîne l'a ouverte et déplacée ; jamais sinon.
    import iretro.common as common
    import iretro.ecran_capture as ec
    import iretro.fenetres_ui as fui
    import iretro.fermeture as f
    fermes = []
    monkeypatch.setattr(f, "fermer_iracing", lambda avant, ir, **k: fermes.append(set(avant)) or [])
    monkeypatch.setattr(recovery, "lacher_son", lambda: None)
    monkeypatch.setattr(recovery, "replay_hors_ligne", lambda ir: True)
    monkeypatch.setattr(common, "connect", lambda timeout_s=0: object())
    ouverts = {f.SIM_EXE.lower(): [1], f.UI_EXE.lower(): [2]}
    monkeypatch.setattr(f, "processus", lambda: ouverts)
    monkeypatch.setattr(f, "sim_ouvert", lambda: f.SIM_EXE.lower() in ouverts)
    monkeypatch.setattr(ec, "reglages_a_remettre", lambda: False)
    recovery.fermer_sim_orphelin()
    assert fermes == []                     # refermé depuis, tout est remis : celui-ci est à Quentin, même sur un replay
    monkeypatch.setattr(ec, "reglages_a_remettre", lambda: True)
    for deplacee, attendu in ((True, set()), (False, {f.UI_EXE})):
        monkeypatch.setattr(fui, "appli_deplacee", lambda d=deplacee: d)
        fermes.clear()
        recovery.fermer_sim_orphelin()
        assert fermes == [attendu]          # set() : simulateur et appli ; {appli} : simulateur seul
    del ouverts[f.SIM_EXE.lower()]          # simulateur déjà fermé, appli du lot mort restée ouverte
    monkeypatch.setattr(fui, "appli_deplacee", lambda: True)
    fermes.clear()
    recovery.fermer_sim_orphelin()
    assert fermes == [{f.SIM_EXE}]          # l'appli seule
    monkeypatch.setattr(fui, "appli_deplacee", lambda: False)
    fermes.clear()
    recovery.fermer_sim_orphelin()
    assert fermes == []                     # appli de Quentin : jamais fermée


def test_place_de_l_appli_remise_plus_tard_par_un_gardien(monkeypatch):
    # « Sa position d'origine sera remise plus tard » : un gardien le fait vraiment à la fermeture.
    import iretro.fenetres_ui as fui
    gardiens = []
    monkeypatch.setattr(fui, "lancer_gardien", lambda module, args, say=print: gardiens.append((module, args)))
    monkeypatch.setattr(fui, "remettre_appli", lambda say=print: False)
    assert fui.remettre_appli_plus_tard(say=lambda m: None) is False
    assert gardiens == [("fenetres_ui", ["--gardien"])]
    monkeypatch.setattr(fui, "remettre_appli", lambda say=print: True)
    assert fui.remettre_appli_plus_tard(say=lambda m: None) is True and len(gardiens) == 1


def test_caractere_refuse_par_l_ecran_n_arrete_ni_le_journal_ni_l_etape(tmp_path, monkeypatch):
    """Lancé par l'appli, le lot a une sortie en cp1252 : « → » coupait le journal (23/12), et l'étape
    pouvait rester bloquée sur son tuyau plein."""
    monkeypatch.setattr(paths, "dossier_lot", lambda: tmp_path)
    ecran = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    journal = io.StringIO()
    monkeypatch.setattr(sys, "stdout", Double(journal, ecran))
    # bien plus que la taille d'un tuyau (64 Ko)
    code = process.lancer([sys.executable, "-c", "for i in range(3000): print('P5 → P4', 'x' * 50, i)"], 60)
    assert code == 0
    assert journal.getvalue().count("P5 → P4") == 3000


def test_ecran_ferme_n_arrete_pas_le_journal():
    ecran, journal = io.StringIO(), io.StringIO()
    ecran.close()
    double = Double(journal, ecran)
    double.write("suite")
    double.flush()
    assert journal.getvalue() == "suite"


@pytest.mark.windows
def test_lot_lance_par_l_appli_ecrit_en_utf8():
    """Sortie vers NUL, comme analyses_actions.spawn : isatty() y répond oui, l'encodage restait cp1252."""
    code = "import sys, iretro; sys.exit(0 if sys.stdout.encoding.lower() == 'utf-8' else 1)"
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    fini = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parent.parent, env=env,
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert fini.returncode == 0
