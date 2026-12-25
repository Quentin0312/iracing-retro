"""Tests du montage. Lancer : python -m unittest discover -s tests -v"""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from iretro import montage
from iretro.montage_demo import _clip

FFMPEG = shutil.which("ffmpeg")


def moment(**kw):
    base = dict(index=0, type="incident", titre="Contact", clip=Path("x.mp4"), clip_debut_session_s=100.0,
                debut_s=102.0, fin_s=112.0)
    base.update(kw)
    return montage.Moment(**base)


class TestTemps(unittest.TestCase):
    def test_sans_ralenti(self):
        m = moment()
        self.assertEqual(montage.morceaux(m, 102.0, 112.0), [(0.0, 10.0, 1.0)])

    def test_ralenti_au_milieu(self):
        m = moment(ralentis=[montage.Ralenti(105.0, 107.0, 0.5)])
        p = montage.morceaux(m, 102.0, 112.0)
        self.assertEqual(p, [(0.0, 3.0, 1.0), (3.0, 5.0, 0.5), (5.0, 10.0, 1.0)])
        self.assertAlmostEqual(sum((b - a) / f for a, b, f in p), 12.0)

    def test_ralenti_deborde_est_borne(self):
        m = moment(ralentis=[montage.Ralenti(110.0, 130.0, 0.25)])
        p = montage.morceaux(m, 102.0, 112.0)
        self.assertEqual(p, [(0.0, 8.0, 1.0), (8.0, 10.0, 0.25)])

    def test_bornes_au_clip(self):
        m = moment(debut_s=None, fin_s=200.0)
        self.assertEqual(montage.bornes_session(m, 15.0), (100.0, 115.0))

    def test_atempo(self):
        self.assertEqual(montage.atempo_chaine(0.5), "atempo=0.5000")
        self.assertEqual(montage.atempo_chaine(0.25), "atempo=0.5,atempo=0.5000")


def lignes(ass, couche=None):
    """(début, fin, texte sans balises) de chaque élément dessiné."""
    res = []
    for l in ass.splitlines():
        if l.startswith("Dialogue: ") and (couche is None or l.startswith(f"Dialogue: {couche},")):
            champs = l.split(",", 9)
            res.append((champs[1], champs[2], re.sub(r"\{[^}]*\}", "", champs[9])))
    return res


class TestOverlay(unittest.TestCase):
    def test_classement_autour_de_moi(self):
        """Comme le lecteur de l'appli : la voiture devant, moi, la voiture derrière, avec leurs écarts."""
        m = moment(ralentis=[montage.Ralenti(105.0, 107.0, 0.5)], donnees=[
            {"t": 100.0, "position": 6, "tour": 4, "ecart_devant_s": 0.4, "devant": "A{b}"},
            {"t": 104.0, "position": 6, "tour": 4, "ecart_devant_s": 0.4, "devant": "A{b}"},
            {"t": 106.0, "position": 5, "tour": 4, "ecart_derriere_s": 0.123, "derriere": "A{b}"},
        ])
        textes = lignes(montage.generer_ass(m, 102.0, 112.0, 12), couche=2)
        debut, milieu, fin = "0:00:00.00", "0:00:04.00", "0:00:10.00"
        self.assertEqual(sorted(textes), sorted([
            (debut, fin, "Tour 4 / 12"),
            (debut, milieu, "P5"), (debut, milieu, "A(b)"), (debut, milieu, "0,40"),
            (debut, milieu, "P6"), (debut, milieu, "Moi"),
            (milieu, fin, "P5"), (milieu, fin, "Moi"),
            (milieu, fin, "P6"), (milieu, fin, "A(b)"), (milieu, fin, "0,12")]))
        self.assertIn(("0:00:03.00", "0:00:05.00", "×0,5"), lignes(montage.generer_ass(m, 102.0, 112.0, 12)))

    def test_en_tete_personne_devant(self):
        m = moment(donnees=[{"t": 102.0, "position": 1, "derriere": "B", "ecart_derriere_s": 1}])
        self.assertEqual([t for *_, t in lignes(montage.generer_ass(m, 102.0, 112.0, None), couche=2)],
                         ["P1", "Moi", "P2", "B", "1,00"])

    def test_vraie_place_apres_un_abandon(self):
        m = moment(donnees=[{"t": 102.0, "position": 5, "devant": "A", "place_devant": 3, "derriere": "B"}])
        self.assertEqual([t for *_, t in lignes(montage.generer_ass(m, 102.0, 112.0, None), couche=2)],
                         ["P3", "A", "P5", "Moi", "P6", "B"])

    def test_nom_trop_long_coupe(self):
        m = moment(donnees=[{"t": 102.0, "position": 2, "devant": "Maximiliano Fernandez de la Torre"}])
        self.assertIn("Maximiliano Fernandez…", [t for *_, t in lignes(montage.generer_ass(m, 102.0, 112.0, 5))])

    def test_rythme_de_l_adversaire(self):
        """Mon temps au tour face au sien : rouge quand il me rattrape, vert quand je le rattrape."""
        for pace, couleur, texte in ((0.54, "&H6B6BFF&", "+0,5 s/tour"), (-0.7, "&H8DD658&", "−0,7 s/tour")):
            ass = montage.generer_ass(moment(bandeaux=[
                {"t": 102.0, "titre": "Bataille", "note": "B", "rythme": {"s_par_tour": pace, "tours": 3}}]), 102.0, 112.0, 5)
            self.assertIn(r"{\c" + couleur + "}" + texte + r"{\c&HF1ECE8&}", ass)


class TestFlashPosition(unittest.TestCase):
    def test_deux_changements_rapproches_ne_s_empilent_pas(self):
        m = moment(donnees=[{"t": 102.0, "position": 3}, {"t": 105.0, "position": 2}, {"t": 105.5, "position": 3}])
        self.assertEqual([l[:2] for l in lignes(montage.generer_ass(m, 102.0, 112.0, 12), couche=1)],
                         [("0:00:03.00", "0:00:03.50"), ("0:00:03.50", "0:00:05.00")])


class TestNotes(unittest.TestCase):
    def test_place_inconnue_un_instant_puis_la_meme(self):
        m = moment(donnees=[{"t": 100, "position": 5}, {"t": 103, "tour": 2}, {"t": 104, "position": 5}])
        self.assertNotIn("&H6B6BFF&", montage.generer_ass(m, 100.0, 110.0, 12))

    def test_courtes_sans_redite(self):
        from iretro.plan_montage import construire
        d = Path(tempfile.mkdtemp())
        try:
            (d / "c01.mp4").write_bytes(b"")
            moments = [
                {"id": "a", "type": "depart", "label": "Départ", "start_s": 1},
                {"id": "b", "type": "incident", "label": "Incident", "start_s": 2,
                 "details": {"temps_perdu_s": 12.44, "points": 4}},
                {"id": "c", "type": "depassement_gagne", "label": "Dépassement", "start_s": 3,
                 "opponent": {"name": "Rémi Gros"}, "details": {}},
                {"id": "d", "type": "arrivee", "label": "Arrivée serrée", "start_s": 4,
                 "opponent": {"name": "Rémi Gros"}, "details": {"ecart_s": 0.123, "devant": True}},
            ]
            detection = {"moments": moments, "clips": [{"id": "c01", "start_s": 0, "end_s": 9,
                                                        "moments": ["a", "b", "c", "d"]}]}
            (m,) = construire(detection, d)[0]["moments"]
            self.assertEqual([b["note"] for b in m["bandeaux"]],
                             ["", "+12,4 s · +4x", "Rémi Gros", "Derrière Rémi Gros  0,123 s"])
        finally:
            shutil.rmtree(d)

    def test_temps_perdu_en_rouge(self):
        m = moment(note="+12,4 s · +4x")
        self.assertIn(r"{\c&H6B6BFF&}+12,4 s{\c&HF1ECE8&} · +4x", montage.generer_ass(m, 102.0, 112.0, 12))


class TestPlan(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "a.mp4").write_bytes(b"")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def ecrire(self, plan):
        p = self.dir / "plan.json"
        p.write_text(json.dumps(plan), encoding="utf-8")
        return p

    def test_titre_par_defaut_et_chemin_relatif(self):
        p = montage.charger_plan(self.ecrire({"moments": [{"type": "incident_evite", "clip": "a.mp4"}]}))
        self.assertEqual(p.moments[0].titre, "Incident évité")
        self.assertEqual(p.moments[0].clip, (self.dir / "a.mp4").resolve())

    def test_erreurs(self):
        cas = [
            {"moments": []},
            {"moments": [{"clip": "absent.mp4"}]},
            {"moments": [{"clip": "a.mp4", "debut_s": 10, "fin_s": 5}]},
            {"moments": [{"clip": "a.mp4", "ralentis": [{"debut_s": 1, "fin_s": 2, "facteur": 3}]}]},
            {"moments": [{"clip": "a.mp4", "ralentis": [{"debut_s": 1, "fin_s": 3}, {"debut_s": 2, "fin_s": 4}]}]},
            {"moments": [{"clip": "a.mp4", "clip_debut_session_s": 50, "debut_s": 40}]},
        ]
        for plan in cas:
            with self.subTest(plan=plan), self.assertRaises(montage.ErreurPlan):
                montage.charger_plan(self.ecrire(plan))


@unittest.skipUnless(FFMPEG, "ffmpeg absent")
class TestRendu(unittest.TestCase):
    def test_montage_complet(self):
        d = Path(tempfile.mkdtemp())
        try:
            _clip(FFMPEG, d / "a.mp4", 6.0, "640x360", True, "A")
            _clip(FFMPEG, d / "b.mp4", 5.0, "480x360", False, "B")  # 4:3 et sans son
            plan = {"course": {"tours_total": 3}, "moments": [
                {"type": "depart", "clip": "a.mp4", "clip_debut_session_s": 10, "debut_s": 11, "fin_s": 15,
                 "donnees": [{"t": 10, "position": 3, "tour": 1}, {"t": 13, "position": 2, "tour": 1}]},
                {"type": "incident", "clip": "b.mp4", "clip_debut_session_s": 50,
                 "ralentis": [{"debut_s": 52, "fin_s": 53, "facteur": 0.5}]},
            ]}
            (d / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
            res = montage.monter(d / "plan.json", d / "out.mp4", resolution="540p", fps=30, fondu=0.5,
                                 encodeur="x264")
            # 4 s + (5 s + 1 s de ralenti) - 0,5 s de fondu
            self.assertAlmostEqual(res["duree_s"], 9.5, delta=0.15)
            self.assertEqual([c["debut_s"] for c in res["chapitres"]], [0.0, 3.5])
            info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                                   "stream=width,height", "-of", "csv=p=0", str(d / "out.mp4")],
                                  capture_output=True, text=True).stdout.strip()
            self.assertEqual(info, "960,540")
            self.assertEqual(list(d.glob(".out_travail_*")), [])
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()


class TestPlanDepuisDetection(unittest.TestCase):
    def test_conversion(self):
        from iretro.plan_montage import construire
        d = Path(tempfile.mkdtemp())
        try:
            (d / "c01.mp4").write_bytes(b"")
            (d / "c02.mp4").write_bytes(b"")
            (d / "captures.json").write_text(json.dumps({"c02": {"fichier": "c02.mp4", "debut_s": 99.7}}))
            detection = {
                "race": {"laps": 10}, "player": {"name": "Moi"},
                "moments": [
                    {"id": "m1", "type": "bataille", "label": "Bataille", "start_s": 100, "end_s": 130,
                     "score": 60, "description": "Bataille avec B", "position_before": 5, "position_after": 5},
                    {"id": "m2", "type": "depassement_gagne", "label": "Dépassement", "start_s": 120,
                     "end_s": 128, "peak_s": 125, "score": 80, "description": "Je dépasse B"},
                    {"id": "m3", "type": "arrivee", "label": "Arrivée", "start_s": 900, "end_s": 910},
                ],
                "clips": [
                    {"id": "c03", "start_s": 895, "end_s": 912, "moments": ["m3"]},
                    {"id": "c02", "start_s": 99.5, "end_s": 131, "moments": ["m2", "m1"],
                     "slow_motion": [{"from_s": 124, "to_s": 126}, {"from_s": 125.5, "to_s": 127}],
                     "overlay": [{"t": 99.4, "position": 5, "lap": 3, "gap_ahead_s": 0.4, "ahead": "B",
                                  "gap_behind_s": None, "behind": None}]},
                ],
            }
            plan, avert = construire(detection, d)
            self.assertEqual(len(avert), 1)  # c03 absent
            self.assertEqual(plan["course"]["tours_total"], 10)
            (m,) = plan["moments"]
            self.assertEqual(m["type"], "depassement_fait")
            self.assertEqual(m["titre"], "Bataille · Dépassement")
            self.assertEqual(m["clip_debut_session_s"], 99.7)
            self.assertEqual(m["debut_s"], 99.7)
            self.assertEqual(m["ralentis"], [{"debut_s": 124, "fin_s": 127, "facteur": 0.5}])
            self.assertEqual([b["t"] for b in m["bandeaux"]], [100, 120])
            self.assertEqual(m["donnees"], [{"t": 99.4, "position": 5, "tour": 3, "ecart_devant_s": 0.4,
                                             "devant": "B"}])
            # Le plan produit est accepté par le montage.
            (d / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
            self.assertEqual(len(montage.charger_plan(d / "plan.json").moments[0].bandeaux), 2)
        finally:
            shutil.rmtree(d)


@unittest.skipUnless(FFMPEG, "ffmpeg absent")
class TestSonCale(unittest.TestCase):
    def test_le_son_ne_prend_pas_d_avance(self):
        """Des passages de durées quelconques : le son de la vidéo finale reste aussi long que
        l'image (avant, chaque fondu l'avançait un peu plus)."""
        d = Path(tempfile.mkdtemp())
        try:
            _clip(FFMPEG, d / "a.mp4", 12.0, "320x180", True, "A")
            moments = [{"clip": "a.mp4", "clip_debut_session_s": 0, "debut_s": i + 0.013, "fin_s": i + 6.3467}
                       for i in range(6)]
            (d / "plan.json").write_text(json.dumps({"moments": moments}), encoding="utf-8")
            montage.monter(d / "plan.json", d / "out.mp4", fps=60, encodeur="x264")
            durees = {}
            for piste in ("v", "a"):
                durees[piste] = float(subprocess.run(
                    ["ffprobe", "-v", "error", "-select_streams", piste, "-show_entries", "stream=duration",
                     "-of", "csv=p=0", str(d / "out.mp4")], capture_output=True, text=True).stdout.strip())
            self.assertAlmostEqual(durees["a"], durees["v"], delta=0.03)
        finally:
            shutil.rmtree(d)


@unittest.skipUnless(FFMPEG, "ffmpeg absent")
class TestTailleSource(unittest.TestCase):
    def test_garde_le_5_4(self):
        d = Path(tempfile.mkdtemp())
        try:
            _clip(FFMPEG, d / "a.mp4", 3.0, "640x512", True, "A")
            (d / "plan.json").write_text(json.dumps({"moments": [{"clip": "a.mp4"}]}), encoding="utf-8")
            montage.monter(d / "plan.json", d / "out.mp4", fps=30, encodeur="x264")
            info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                                   "stream=width,height", "-of", "csv=p=0", str(d / "out.mp4")],
                                  capture_output=True, text=True).stdout.strip()
            self.assertEqual(info, "640,512")
        finally:
            shutil.rmtree(d)


class TestActualiser(unittest.TestCase):
    """Textes et places recalculés au montage, sur la vraie course d'Oulton Park."""

    def test_textes_recalcules_clips_gardes(self):
        from iretro.highlights import detect, filter_score
        from iretro.plan_montage import actualiser
        from iretro.trace import load
        d = Path(tempfile.mkdtemp())
        try:
            for f in ("trace.jsonl.gz", "iracing_laps.json"):
                shutil.copy(Path(__file__).parent / "donnees" / "oulton_park" / f, d / f)
            capture = json.loads(json.dumps(filter_score(detect(load(d / "trace.jsonl.gz")), 25)))
            for m in capture["moments"]:
                m["description"] = "texte de la capture"
            capture["race"]["finish_position"] = 99
            for c in capture["clips"]:   # ralentis d'une ancienne règle : recalculés eux aussi
                c["slow_motion"] = [{"from_s": c["start_s"], "to_s": c["start_s"] + 4}]
            # un moment que la détection ne trouve plus : son clip reste, sans lui
            capture["moments"].append({"id": "m99", "type": "depassement_perdu", "start_s": 5000, "end_s": 5010})
            capture["clips"].append({"id": "c99", "start_s": 5000, "end_s": 5010, "moments": ["m99"],
                                     "camera_plan": []})
            avant = json.dumps(capture)
            nouveau, avertissements = actualiser(capture, d)
            self.assertEqual(avertissements, [])
            self.assertEqual(json.dumps(capture), avant)
            self.assertNotEqual(nouveau["race"]["finish_position"], 99)
            self.assertNotIn("texte de la capture", [m["description"] for m in nouveau["moments"]])
            self.assertNotIn("m99", [m["id"] for m in nouveau["moments"]])
            for a, b in zip(capture["clips"], nouveau["clips"], strict=True):
                self.assertEqual([a[k] for k in ("id", "start_s", "end_s", "camera_plan")],
                                 [b[k] for k in ("id", "start_s", "end_s", "camera_plan")])
            self.assertEqual(nouveau["clips"][-1]["moments"], [])
            choc = [m["peak_s"] for m in nouveau["moments"] if "choc_avec_degats" in m["tags"]]
            self.assertEqual([r["from_s"] for c in nouveau["clips"] for r in c["slow_motion"]],
                             [round(t - 2, 2) for t in choc])
            # sur la grille, la place est celle du départ
            self.assertEqual({e["position"] for e in nouveau["clips"][0]["overlay"]
                              if e["t"] < nouveau["race"]["start_s"]}, {nouveau["race"]["grid_position"]})
        finally:
            shutil.rmtree(d)

    def test_sans_trace(self):
        from iretro.plan_montage import actualiser
        detection = {"moments": []}
        nouveau, avertissements = actualiser(detection, Path(tempfile.gettempdir()) / "pas_de_course")
        self.assertIs(nouveau, detection)
        self.assertEqual(len(avertissements), 1)


class TestPlaceSurLaGrille(unittest.TestCase):
    def test_voiture_de_devant_pas_encore_posee(self):
        """La pole posée tard sur la grille : je ne suis pas P2 en l'attendant."""
        from iretro.events import find_race
        from iretro.highlights import overlay
        from iretro.trace import load
        trace = load(Path(__file__).parent / "donnees" / "oulton_park" / "trace.jsonl.gz")
        race = find_race(trace)
        grille = race.standing.position(trace.player, trace.index_at(race.start_s))
        self.assertNotEqual(race.standing.position(trace.player, trace.index_at(race.start_s - 20)), grille)
        places = {e["position"] for e in overlay(trace, race, race.start_s - 20, race.start_s - 1)}
        self.assertEqual(places, {grille})
