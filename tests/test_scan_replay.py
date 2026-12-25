"""Lecture du replay : un faux simulateur dont le replay commence au départ ou en cours de course."""
import gzip
import json

import pytest

from iretro import scan_replay, trace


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
    est demandé trop tôt (`sauts_ignores`), comme juste après le chargement. En pause sur la première
    image, et un instant après le départ de la lecture, le temps affiché est `faux_temps` (iRacing, vu
    le 19/12 et le 22/12 : 491,08 s pour une course lue depuis 1,4 s)."""
    var_headers_names = ["SessionTime", "SessionNum"]

    def __init__(self, horloge, debut, fin, avant=0.0, sauts_ignores=0, bloque=False, faux_temps=None, latence=0.1):
        self.h, self.debut, self.fin = horloge, debut, fin
        self.ignores, self.bloque = sauts_ignores, bloque
        self.faux_temps, self.latence = faux_temps, latence
        self.base, self.depuis, self.vitesse = avant, horloge.t, 0

    def _pos(self):
        return min(self.fin, self.base + (0 if self.bloque else self.vitesse * (self.h.t - self.depuis)))

    def _affiche(self):
        fige = self.vitesse == 0 or self.h.t - self.depuis < self.latence
        return self.faux_temps if self.faux_temps and self.base == self.debut and fige else self._pos()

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
        return {"SessionTime": self._affiche(), "SessionNum": 0, "ReplayFrameNumEnd": 100}.get(nom)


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


@pytest.mark.parametrize("debut", [0.0, 300.0])      # course entière, ou seulement sa fin enregistrée
def test_lit_toute_la_course_enregistree(horloge, tmp_path, debut):
    lus = temps_lus(scan_replay.scan(FauxReplay(horloge, debut, 900.0), tmp_path / "t.gz", say=lambda *a: None))
    assert lus[0] == pytest.approx(debut, abs=1) and lus[-1] == 900.0


@pytest.mark.parametrize("latence", [0.0, 0.1, 0.5])
def test_le_faux_temps_affiche_en_pause_n_est_ni_le_debut_ni_une_image(horloge, tmp_path, latence):
    dit = []
    ir = FauxReplay(horloge, 1.4, 900.0, faux_temps=491.08, latence=latence)
    lus = temps_lus(scan_replay.scan(ir, tmp_path / "t.gz", say=dit.append))
    assert lus[0] < 12 and lus == sorted(lus) and 491.08 not in lus and lus[-1] == 900.0
    assert not any("ne commence qu'à" in d for d in dit)


def test_l_image_d_avant_le_saut_n_est_pas_prise_pour_le_debut(horloge, tmp_path):
    ir = FauxReplay(horloge, 0.0, 900.0, avant=700.0, sauts_ignores=1)
    lus = temps_lus(scan_replay.scan(ir, tmp_path / "t.gz", say=lambda *a: None))
    assert lus[0] < 1 and lus[-1] == 900.0


def test_un_replay_illisible_est_une_erreur_claire_pas_une_trace_vide(horloge, tmp_path, monkeypatch):
    ir = FauxReplay(horloge, 0.0, 900.0, avant=700.0, bloque=True)
    monkeypatch.setattr(scan_replay, "seek", lambda *a, **k: True)      # le saut est cru fait
    with pytest.raises(RuntimeError, match="aucune image"):
        scan_replay.scan(ir, tmp_path / "t.gz", say=lambda *a: None)
    assert not list(tmp_path.iterdir())


class ReplayAvecIncidents(FauxReplay):
    """`incidents` : (temps où iRacing pose le replay, 5 s avant l'incident ; voiture). Le saut met `retard` à se voir ; la caméra
    passe sur la voiture concernée. Après le dernier : rien ne bouge, ou retour au premier (`boucle`)."""

    def __init__(self, horloge, incidents, retard=0.6, boucle=False, **k):
        super().__init__(horloge, 1.4, 900.0, faux_temps=491.08, **k)
        self.incidents, self.retard, self.boucle, self.n = incidents, retard, boucle, -1
        self.vu, self.saut = None, None

    def replay_search(self, mode):
        n = self.n + 1
        if n >= len(self.incidents):
            if not self.boucle:
                return
            n = 0
        self.vu, self.n, self.saut = self.n, n, self.h.t

    def __getitem__(self, nom):
        n = self.vu if self.saut is not None and self.h.t - self.saut < self.retard else self.n
        t, car = (None, 7) if n is None or n < 0 else self.incidents[n]
        return {"SessionTime": self._affiche() if t is None else t, "SessionNum": 0, "CamCarIdx": car,
                "ReplayFrameNum": 100 if t is None else 100 + int(t * 60)}.get(nom)


INCIDENTS = [(60.0, 3), (120.5, 7), (120.5, 9), (300.0, 9), (640.2, 7)]     # un contact entre 7 et 9


@pytest.mark.parametrize("retard", [0.0, 0.6, 2.0])
@pytest.mark.parametrize("boucle", [False, True])
def test_tous_les_incidents_du_replay_sont_lus(monkeypatch, retard, boucle):
    """Le premier est avant le faux temps de la première image (491 s), et deux ont le même temps."""
    h = FauxTemps()
    monkeypatch.setattr(scan_replay, "time", h)
    ir = ReplayAvecIncidents(h, INCIDENTS, retard=retard, boucle=boucle)
    assert scan_replay.incident_markers(ir, 0, say=lambda *a: None) == [(t + 5, c) for t, c in INCIDENTS]


def test_un_replay_sans_incident_n_en_invente_pas(monkeypatch):
    h = FauxTemps()
    monkeypatch.setattr(scan_replay, "time", h)
    assert scan_replay.incident_markers(ReplayAvecIncidents(h, []), 0, say=lambda *a: None) == []


def _seance(*types):
    return {"SessionInfo": {"Sessions": [{"SessionNum": i, "SessionType": t} for i, t in enumerate(types)]}}


@pytest.mark.parametrize("session, sans_course", [
    (_seance("Practice"), True), (_seance("Offline Testing"), True), (_seance("Practice", "Open Qualify"), True),
    (_seance("Practice", "Lone Qualify", "Race"), False),
    (_seance("Practice", None), False), (_seance(), False), ({"SessionInfo": {"Sessions": "cassé"}}, False), (None, False)])
def test_seance_sans_course(session, sans_course):
    """Dit seulement quand toutes les sessions sont connues : des infos abîmées n'écartent jamais une course."""
    assert trace.without_race(session) is sans_course


def test_replay_d_essais_libres_refuse_avant_la_lecture(monkeypatch, tmp_path):
    monkeypatch.setattr(scan_replay, "_session", lambda ir: _seance("Practice"))
    monkeypatch.setattr(scan_replay, "recording_start", lambda *a: pytest.fail("rien à lire"))
    ir = type("IR", (), {"var_headers_names": [], "__getitem__": lambda self, k: None})()
    with pytest.raises(trace.NoRaceReplay):
        scan_replay.scan(ir, tmp_path / "trace.gz", say=lambda *a: None)
    assert not list(tmp_path.iterdir())
    with pytest.raises(trace.NoRaceReplay):                     # une trace lue avant cette règle
        trace.from_rows({"session": _seance("Practice")}, [{"SessionTime": 1.0, "SessionNum": 0}])
