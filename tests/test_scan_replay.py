"""Lecture du replay : un faux simulateur dont le replay commence au départ ou en cours de course."""
import gzip
import json

import pytest

from iretro import scan_replay


class FauxTemps:
    """Horloge des attentes du code : chaque attente avance le replay, sans vraiment attendre."""

    def __init__(self):
        self.t = 1000.0

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += s
        assert self.t < 1600, "la lecture ne se termine jamais"

    def strftime(self, *a):
        return ""


class FauxReplay:
    """Un replay qui n'a que les temps de session de `debut` à `fin` ; le premier saut est ignoré s'il
    est demandé trop tôt (`sauts_ignores`), comme juste après le chargement."""
    var_headers_names = ["SessionTime", "SessionNum"]

    def __init__(self, horloge, debut, fin, avant=0.0, sauts_ignores=0, bloque=False):
        self.h, self.debut, self.fin = horloge, debut, fin
        self.ignores, self.bloque = sauts_ignores, bloque
        self.base, self.depuis, self.vitesse = avant, horloge.t, 0

    def _pos(self):
        return min(self.fin, self.base + (0 if self.bloque else self.vitesse * (self.h.t - self.depuis)))

    def replay_set_play_speed(self, v):
        self.base, self.depuis, self.vitesse = self._pos(), self.h.t, v

    def replay_search_session_time(self, num, ms):
        if self.ignores:
            self.ignores -= 1
            return
        self.base, self.depuis = max(self.debut, ms / 1000), self.h.t

    def freeze_var_buffer_latest(self):
        pass

    def unfreeze_var_buffer_latest(self):
        pass

    def __getitem__(self, nom):
        return {"SessionTime": self._pos(), "SessionNum": 0, "ReplayFrameNumEnd": 100}.get(nom)


@pytest.fixture()
def horloge(monkeypatch):
    h = FauxTemps()
    monkeypatch.setattr(scan_replay, "time", h)
    monkeypatch.setattr(scan_replay, "race_session_num", lambda ir: 0)
    monkeypatch.setattr(scan_replay, "player_car", lambda ir: {})
    monkeypatch.setattr(scan_replay, "camera_groups", lambda ir: [])
    monkeypatch.setattr(scan_replay, "incident_markers", lambda *a: [])
    monkeypatch.setattr(scan_replay.compat, "iracing_info", lambda *a: {})
    monkeypatch.setattr(scan_replay, "_installed_version", lambda: None)
    return h


def temps_lus(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return [d["SessionTime"] for d in map(json.loads, f) if d["type"] == "s"]


@pytest.mark.parametrize("debut", [0.0, 491.0])
def test_lit_toute_la_course_enregistree(horloge, tmp_path, debut):
    lus = temps_lus(scan_replay.scan(FauxReplay(horloge, debut, 900.0), tmp_path / "t.gz", say=lambda *a: None))
    assert lus[0] == pytest.approx(debut, abs=1) and lus[-1] == 900.0


def test_l_image_d_avant_le_saut_n_est_pas_prise_pour_le_debut(horloge, tmp_path):
    ir = FauxReplay(horloge, 0.0, 900.0, avant=700.0, sauts_ignores=1)
    lus = temps_lus(scan_replay.scan(ir, tmp_path / "t.gz", say=lambda *a: None))
    assert lus[0] < 1 and lus[-1] == 900.0


def test_un_replay_illisible_est_une_erreur_claire_pas_une_trace_vide(horloge, tmp_path, monkeypatch):
    ir = FauxReplay(horloge, 0.0, 900.0, avant=700.0, bloque=True)
    monkeypatch.setattr(scan_replay, "seek", lambda *a, **k: True)      # le saut est cru fait
    monkeypatch.setattr(scan_replay, "recording_start", lambda *a: 0.0)
    with pytest.raises(RuntimeError, match="aucune image"):
        scan_replay.scan(ir, tmp_path / "t.gz", say=lambda *a: None)
    assert not list(tmp_path.iterdir())
