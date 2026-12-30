"""La course d'un autre pilote, à partir de la vraie trace d'Oulton Park : dans ma course, puis comme si le
replay avait été enregistré par un spectateur (aucun vrai replay de spectateur n'existe encore)."""
import copy
import gzip
import json
from pathlib import Path

import pytest

from iretro import spectator, trace as tr
from iretro.formats import ANALYSE, COURSE, EVENTS, TRACE, read_json

DONNEES = Path(__file__).resolve().parent / "donnees" / "oulton_park"
SOURCE = DONNEES / "trace.jsonl.gz"
WINNER = 2


@pytest.fixture(scope="module")
def raw():
    return tr.read_raw(SOURCE)


def spectated(raw, how):
    """L'en-tête d'un spectateur, sous les trois formes possibles : une entrée à lui, une voiture inconnue, rien."""
    header = copy.deepcopy(raw[0])
    info = header["session"]["DriverInfo"]
    car = {"entry": 40, "unknown": 40, "none": None}[how]
    header["player"], info["DriverCarIdx"] = {"car_idx": car}, car
    if how == "entry":
        info["Drivers"].append({"CarIdx": 40, "UserName": "Carlos Vidal", "CarNumber": "0", "IsSpectator": 1})
    return header


@pytest.mark.parametrize("how", ["entry", "unknown", "none"])
def test_un_replay_de_spectateur_demande_quel_pilote_suivre(raw, how):
    with pytest.raises(tr.SpectatorReplay, match="spectateur"):
        tr.from_rows(spectated(raw, how), raw[1])


def without_me(raw, cars, **values):
    """La même course sans que ces voitures roulent : `values` à la place de ce que le replay dit d'elles."""
    return [{**r, **{key: [value if car in cars else v for car, v in enumerate(r[key])] for key, value in values.items()}}
            for r in raw[1]]


@pytest.mark.parametrize("values", [
    {"CarIdxTrackSurface": tr.NOT_IN_WORLD, "CarIdxLapDistPct": -1.0},       # revenu sans ma voiture
    {"CarIdxTrackSurface": tr.IN_PIT_STALL, "CarIdxLapDistPct": 0.98}])      # dans ma voiture, jamais sortie de son stand
def test_ma_course_rejointe_seulement_pour_la_regarder(raw, values):
    me = raw[0]["player"]["car_idx"]
    assert me in tr.race_drivers(raw[0]["session"])
    with pytest.raises(tr.SpectatorReplay):
        tr.from_rows(raw[0], without_me(raw, {me}, **values))


def test_un_replay_sans_aucune_voiture_est_une_erreur(raw):
    """Des données illisibles ne passent pas pour une course regardée : l'analyse échoue, et le dit."""
    with pytest.raises(ValueError, match="aucune donnée") as error:
        tr.from_rows(raw[0], without_me(raw, set(range(64)), CarIdxTrackSurface=tr.NOT_IN_WORLD))
    assert not isinstance(error.value, tr.SpectatorReplay)


def test_la_course_du_vainqueur_vue_par_un_spectateur(raw, tmp_path):
    source = tmp_path / "top-split.jsonl.gz"
    with gzip.open(source, "wt", encoding="utf-8") as f:
        for line in [spectated(raw, "entry"), *raw[1]]:
            f.write(json.dumps(line) + "\n")
    folder = tmp_path / "spectateur" / "vainqueur"
    spectator.analyse(source, WINNER, folder, say=lambda *_: None)
    course, expected = COURSE.load(folder), read_json(DONNEES / "attendu.json")
    assert course["pilote"]["car_idx"] == WINNER and course["resultat"]["arrivee"] == 1
    # les voitures sont les mêmes que dans ma course, seul le point de vue change
    assert {str(v["car_idx"]): v["arrivee"] for v in course["voitures"]} == expected["arrivees"]
    assert course["fichiers"]["circuit"] is None
    assert EVENTS.load(folder)["player"]["car_idx"] == WINNER
    assert ANALYSE.load(folder)["resume"]["tours_propres"] > 0


def test_le_compteur_d_incidents_reste_celui_de_qui_a_enregistre(raw):
    header, rows = copy.deepcopy(raw[0]), [dict(r, PlayerCarMyIncidentCount=4) for r in raw[1]]
    assert tr.from_rows(header, rows).incident_count[0] == 4
    header["player"] = {"car_idx": WINNER}
    assert set(tr.from_rows(header, rows).incident_count) == {None}


def test_trouver_un_pilote(raw):
    drivers = tr.race_drivers(raw[0]["session"])
    assert spectator.find_driver(drivers, "#3") == spectator.find_driver(drivers, "luka") == WINNER
    for unclear in ("a", "personne", ""):
        with pytest.raises(ValueError):
            spectator.find_driver(drivers, unclear)


def test_la_trace_d_origine_reste_intacte(tmp_path):
    before = SOURCE.read_bytes()
    with pytest.raises(ValueError):
        spectator.follow(SOURCE, SOURCE.parent, WINNER)
    out = spectator.follow(SOURCE, tmp_path / "x", WINNER)
    assert SOURCE.read_bytes() == before and out == TRACE.path(tmp_path / "x")
    assert tr.load(out).player == WINNER and int(out.stat().st_mtime) == int(SOURCE.stat().st_mtime)
