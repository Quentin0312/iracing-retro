"""Tests du montage. Lancer : python -m unittest discover -s tests -v"""
import json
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
        self.assertAlmostEqual(montage.duree_sortie(p), 12.0)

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


class TestOverlay(unittest.TestCase):
    def test_evenements(self):
        m = moment(note="Il reprenait 0,5 s/tour", ralentis=[montage.Ralenti(105.0, 107.0, 0.5)], donnees=[
            {"t": 100.0, "position": 6, "tour": 4, "ecart_devant_s": 0.4, "devant": "A{b}"},
            {"t": 104.0, "position": 6, "tour": 4, "ecart_devant_s": 0.4, "devant": "A{b}"},
            {"t": 106.0, "position": 5, "tour": 4},
        ])
        ass = montage.generer_ass(m, 102.0, 112.0, 12)
        lignes = [l for l in ass.splitlines() if l.startswith("Dialogue")]
        pos = [l for l in lignes if ",Position," in l]
        # P6 de 0 à 4 s, P5 de 4 à 10 s, plus le flash vert
        self.assertEqual(len(pos), 3)
        self.assertIn("0:00:00.00,0:00:04.00", pos[0])
        self.assertIn("P5", pos[1])
        self.assertIn(r"\3c&H0000B050&", pos[2])
        self.assertIn("Tour 4/12", pos[0])
        ecarts = [l for l in lignes if ",Ecarts," in l]
        self.assertEqual(len(ecarts), 1)  # le texte ne change qu'une fois (disparaît à 4 s)
        self.assertIn("Devant A(b)  0,4 s", ecarts[0])
        self.assertTrue(any("RALENTI ×0,5" in l for l in lignes))
        self.assertTrue(any(",Note," in l for l in lignes))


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
