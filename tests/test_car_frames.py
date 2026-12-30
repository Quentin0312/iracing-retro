"""Relevé de toutes les voitures pendant un filmage : le fichier (`iretro.formats.car_frames`) et sa lecture dans le
simulateur (`iretro.iracing.car_recorder`), par le vrai pyirsdk sur la mémoire d'un faux simulateur. Le filmage avec un
relevé qui rate : tests/test_calage_course.py."""
import gzip
import json
import math
import mmap
import struct
import threading

import irsdk
import pytest
from jsonschema import Draft202012Validator

from iretro.formats import CAR_FRAMES, CarFramesWriter, read_car_frames
from iretro.iracing import car_recorder
from iretro.other_driver import seen
from iretro.telemetrie.synthetique import ecrire_ibt

IRACING = {"version": "2026.12.16.02", "source": "WeekendInfo", "build": "Release", "sdk": 2}


# ---------------------------------------------------------------- le fichier

def car(n, pct=0.5, steer=0.0, gear=3, surface=3, lap=1):
    return {"lap_pct": [pct] * n, "steering_deg": [steer] * n, "gear": [gear] * n, "track_surface": [surface] * n, "lap": [lap] * n}


def test_fichier_ecrit_puis_relu(tmp_path):
    w = CarFramesWriter(2, IRACING)
    w.add([100, 101], [1.0, 1.0167], {7: car(2), 64: car(2, surface=2)})
    w.add([102, 104], [1.0333, 1.0667], {7: car(2, pct=0.6), 3: car(2, pct=0.1)})
    path = w.save(tmp_path)
    assert (w.frames, w.cars, path.name) == (4, {3, 7, 64}, "car_frames.jsonl.gz")
    r = read_car_frames(tmp_path)
    assert (r.header["version"], r.header["session_num"], r.header["iracing"]) == (CAR_FRAMES.version, 2, IRACING)
    assert r.frame == [100, 101, 102, 104] and r.t == [1.0, 1.0167, 1.0333, 1.0667]
    assert r.cars[7]["lap_pct"] == [0.5, 0.5, 0.6, 0.6]
    # hors du décor avant ou après : comme iRacing la donne
    assert r.cars[3] == {"lap_pct": [-1, -1, 0.1, 0.1], "steering_deg": [0, 0, 0, 0], "gear": [-1, -1, 3, 3],
                         "track_surface": [-1, -1, 3, 3], "lap": [-1, -1, 1, 1]}
    assert r.cars[64]["track_surface"] == [2, 2, -1, -1]
    assert read_car_frames(tmp_path, cars=[3, 12]).cars == {3: r.cars[3]}
    assert read_car_frames(path, cars=()).frame == r.frame


def test_images_dans_l_ordre_meme_si_le_replay_est_revenu_en_arriere(tmp_path):
    w = CarFramesWriter(2, IRACING)
    w.add([12, 13], [0.2, 0.21], {7: {**car(2), "gear": [4, 5]}})
    w.add([11, 12, 14], [0.19, 0.2, 0.22], {7: {**car(3), "gear": [3, 9, 6]}})
    w.save(tmp_path)
    r = read_car_frames(tmp_path)
    assert (r.frame, r.t, r.cars[7]["gear"]) == ([11, 12, 13, 14], [0.19, 0.2, 0.21, 0.22], [3, 4, 5, 6])


def test_chaque_ligne_est_conforme_au_schema(tmp_path):
    w = CarFramesWriter(2, IRACING)
    w.add([100], [1.0], {7: car(1), 3: {"lap_pct": [math.nan]}})        # NaN : null, le JSON de l'appli n'en veut pas
    w.save(tmp_path)
    lines = [json.loads(line, parse_constant=pytest.fail) for line in
             gzip.decompress((tmp_path / CAR_FRAMES.filename).read_bytes()).splitlines()]
    v = Draft202012Validator(json.loads(CAR_FRAMES.schema.read_text(encoding="utf-8")))
    assert [line["type"] for line in lines] == ["header", "frames"]
    for line in lines:
        assert not list(v.iter_errors(line)), line["type"]
    assert not v.is_valid({**lines[1], "cars": {"7": {"gear": [3]}}})
    assert read_car_frames(tmp_path).cars[3] == {"lap_pct": [None], "steering_deg": [None], "gear": [None], "track_surface": [None], "lap": [None]}


def test_versions_et_fichier_abime(tmp_path):
    path = tmp_path / CAR_FRAMES.filename

    def read(version="1.0", extra=""):
        head = json.dumps({"type": "header", "format": "iretro.car-frames", "version": version})
        path.write_bytes(gzip.compress(f'{head}\n{{"type":"frames","frame":[5],"t":[1.0],"cars":{{}}}}\n{extra}'.encode()))
        return read_car_frames(tmp_path)

    assert read_car_frames(tmp_path) is None
    assert read("1.4", '{"type":"nouveau"}\n').frame == [5]         # mineure plus récente : ce qu'on ne connaît pas est ignoré
    assert read("2.0") is None
    read()
    path.write_bytes(path.read_bytes()[:-12])
    assert read_car_frames(tmp_path) is None
    path.write_bytes(b"")
    assert read_car_frames(tmp_path) is None


# ---------------------------------------------------------------- le relevé

SLOTS = 72                    # emplacements d'un vrai replay, le 28/12/2026
ABSENT = (-1.0, 0.0, -1, -1, -1)
CAR_VARS = [("CarIdxLapDistPct", 4), ("CarIdxSteer", 4), ("CarIdxGear", 2), ("CarIdxTrackSurface", 2), ("CarIdxLap", 2)]
YAML = "---\nWeekendInfo:\n BuildVersion: 2026.12.16.02\n BuildType: Release\n\n"


class Sim(irsdk.IRSDK):
    """Le vrai pyirsdk, qui prend un .ibt pour la mémoire du simulateur : chaque attente passe à l'image suivante.
    `done` : tout est lu, ou la connexion est refermée. fail_at : le rang de l'image où la lecture casse."""

    def __init__(self, path, images, fail_at=None, without=None):
        super().__init__()
        values = [("ReplayFrameNum", 2, [f for f, *_ in images]), ("SessionNum", 2, [s for _, s, _ in images]),
                  ("SessionTime", 5, [f / 60 for f, *_ in images])]
        values += [(name, typ, [[cars.get(i, ABSENT)[k] for i in range(SLOTS)] for *_, cars in images])
                   for k, (name, typ) in enumerate(CAR_VARS)]
        ecrire_ibt(path, [(name, typ, "", v) for name, typ, v in values if name != without], YAML)
        self.done, self.fail_at, self.rank, self.count = threading.Event(), fail_at, 0, len(images)
        self.file = open(path, "r+b")
        self.memory = mmap.mmap(self.file.fileno(), 0)
        (self.size,), (self.first,) = struct.unpack_from("<i", self.memory, 36), struct.unpack_from("<i", self.memory, 52)
        assert self.startup(test_file=str(path)) and self.is_connected

    def _wait_valid_data_event(self):
        if self._header is None:                      # connexion : pas encore de lecture
            return True
        if self.rank == self.fail_at:
            raise OSError("lecture impossible")
        if self.rank < self.count:
            struct.pack_into("<2i", self.memory, 48, self.rank + 1, self.first + self.rank * self.size)
            self.rank += 1
        else:
            self.done.set()
        return True

    def shutdown(self):
        super().shutdown()
        self.memory.close()
        self.file.close()
        self.done.set()


def lap(start, stop, session=2, skip=(), **cars):
    """Une image par numéro, de start à stop ; chaque voiture avance d'un millième de tour par image."""
    return [(f, session, {int(k[1:]): (v[0] + (f - start) / 1000, *v[1:]) for k, v in cars.items()})
            for f in range(start, stop) if f not in skip]


@pytest.fixture()
def record(tmp_path, monkeypatch):
    """Relève les images données et rend ce que dit le journal."""
    monkeypatch.setattr(car_recorder, "PAUSE_S", 0)
    monkeypatch.setattr(car_recorder, "installed_version", lambda: "autre")

    def run(images=(), connect=None, **options):
        sim = None if connect else Sim(tmp_path / "memoire.bin", images, **options)
        monkeypatch.setattr(car_recorder, "connect", connect or (lambda _: sim))
        recorder, journal = car_recorder.CarRecorder(2), []
        recorder.start()
        assert sim is None or sim.done.wait(20)
        recorder.stop()
        recorder.save(tmp_path / "course", journal.append)
        (said,) = journal
        return said
    return run


def silent(_):
    threading.Event().wait(1)


def refused(_):
    raise OSError("connexion refusée")


def test_chaque_image_de_la_course_est_relevee(record, tmp_path):
    me, other, pace = (0.10, 0.5, 4, 3, 1), (0.95, -math.radians(3), 5, 3, 1), (0.02, 0.0, 0, 2, 0)
    race = lap(1000, 1075, skip=(1030, 1031), _7=me, _3=other, _64=pace)
    race = [(f, s, {i: c for i, c in cars.items() if i != 3 or f < 1040}) for f, s, cars in race]     # la 3 rentre au garage
    images = [*lap(900, 903, session=1, _7=me), *race[:50], race[49], race[49], *race[50:], *lap(1075, 1078, session=3, _7=me)]
    assert record(images) == "Course entière : 3 voitures relevées sur 73 images, 2 manquées."
    r = read_car_frames(tmp_path / "course")
    assert r.header["iracing"] == IRACING and r.header["session_num"] == 2
    assert r.frame == [f for f, *_ in race] and r.t == [pytest.approx(f / 60, abs=1e-4) for f in r.frame]
    assert sorted(r.cars) == [3, 7, 64]
    assert r.cars[7]["lap_pct"] == [pytest.approx(0.10 + (f - 1000) / 1000, abs=1e-7) for f in r.frame]
    assert (set(r.cars[7]["steering_deg"]), set(r.cars[7]["gear"])) == ({28.65}, {4})
    assert (r.cars[3]["steering_deg"][0], r.cars[3]["lap"][0], r.cars[3]["lap_pct"][-1]) == (-3.0, 1, -1)
    # ce qu'attend la lecture du pilotage d'un autre pilote, l'image manquée comprise
    drive = seen(r.frame, r.t, **r.cars[7], length_m=4000)
    assert len(drive.x) == 75 and drive.x[31] - drive.x[29] == pytest.approx(8.0, abs=0.01)


@pytest.mark.parametrize("why, options", [
    ("le simulateur ne répond pas", {"connect": lambda _: None}),
    ("connexion refusée", {"connect": refused}),
    ("la lecture ne s'est pas arrêtée", {"connect": silent}),
    ("absent de cette version d'iRacing : CarIdxLapDistPct", {"images": lap(1000, 1010, _7=(0.1, 0, 3, 3, 1)), "without": "CarIdxLapDistPct"}),
    ("aucune image de la course", {"images": lap(1000, 1010, session=1, _7=(0.1, 0, 3, 3, 1))}),
    ("lecture impossible", {"images": lap(1000, 1010, _7=(0.1, 0, 3, 3, 1)), "fail_at": 5}),
])
def test_un_releve_rate_le_dit_et_ne_leve_jamais(record, tmp_path, monkeypatch, why, options):
    monkeypatch.setattr(car_recorder, "STOP_S", 0.1)
    assert record(**options) == f"Course entière : voitures non relevées ({why}), la vidéo n'en dépend pas."
    assert not (tmp_path / "course").exists()


def test_disque_plein(record, tmp_path, monkeypatch):
    def full(*_):
        raise OSError("disque plein")
    monkeypatch.setattr("iretro.formats.car_frames.write_bytes_atomic", full)
    assert "(disque plein)" in record(lap(1000, 1010, _7=(0.1, 0, 3, 3, 1)))


def test_lecture_coupee_en_route_garde_ce_qui_est_lu(record, tmp_path):
    said = record(lap(1000, 1100, _7=(0.1, 0, 3, 3, 1)), fail_at=70)
    assert said == "Course entière : 1 voitures relevées sur 60 images, 0 manquées ; lecture arrêtée en route (lecture impossible)."
    assert len(read_car_frames(tmp_path / "course").frame) == 60


def test_volant_absent_de_cet_iracing(record, tmp_path):
    record(lap(1000, 1010, _7=(0.1, 0, 3, 3, 1)), without="CarIdxSteer")
    r = read_car_frames(tmp_path / "course")
    assert r.cars[7]["steering_deg"] == [None] * 10 and r.cars[7]["gear"] == [3] * 10


def test_une_course_refilmee_remplace_son_releve(record, tmp_path):
    """Le dossier peut avoir servi à une autre course (`--deja-ouvert`) : c'est toujours la dernière filmée qui compte."""
    record(lap(1000, 1090, _7=(0.1, 0, 3, 3, 1)))
    record(lap(5000, 5020, _7=(0.1, 0, 3, 3, 1)))
    assert read_car_frames(tmp_path / "course").frame == list(range(5000, 5020))
