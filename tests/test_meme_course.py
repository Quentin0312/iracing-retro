"""La même course écrite autrement donne les mêmes événements et les mêmes moments forts.

Une vraie course (Oulton Park, tests/donnees/oulton_park) est relue à une autre heure de la session, puis avec
d'autres numéros de voiture dans le replay. Un seuil posé sur l'heure, ou un choix qui tient à l'ordre des voitures,
donnerait un résultat différent sans que rien d'autre ne le dise. Le côté des virages est vérifié de la même façon
dans test_techniques.py (`_detecter`).
"""
import gzip
import json
import random
from pathlib import Path

import pytest

from iretro import events, highlights
from iretro.trace import from_rows

TRACE = Path(__file__).resolve().parent / "donnees" / "oulton_park" / "trace.jsonl.gz"
LATER_S = 1024.0
ROUNDING_S = 0.011


def _read() -> tuple[dict, list[dict]]:
    with gzip.open(TRACE, "rt", encoding="utf-8") as f:
        lines = [json.loads(line) for line in f]
    return lines[0], [x for x in lines[1:] if x["type"] == "s"]


def _found(header: dict, rows: list[dict]) -> dict:
    trace = from_rows(header, rows)
    return json.loads(json.dumps({"events": events.document(trace), "moments": highlights.detect(trace)}))


def _later(header: dict, rows: list[dict]) -> None:
    for r in rows:
        r["SessionTime"] += LATER_S


def _renumber(header: dict, rows: list[dict], new: dict[int, int]) -> None:
    old = {b: a for a, b in new.items()}
    for x in [header, *rows]:
        for k, v in x.items():
            if k.startswith("CarIdx") and isinstance(v, list):
                x[k] = [v[old.get(i, i)] for i in range(len(v))]
        _renumber_ids(x, new)


def _renumber_ids(x, new: dict[int, int]) -> None:
    """Remplace partout les numéros de voiture : `CarIdx` et `DriverCarIdx` d'iRacing, `car_idx` des nôtres."""
    if isinstance(x, dict):
        for k, v in x.items():
            if k in ("CarIdx", "DriverCarIdx", "CamCarIdx", "car_idx") and isinstance(v, int):
                x[k] = new.get(v, v)
            else:
                _renumber_ids(v, new)
    elif isinstance(x, list):
        for v in x:
            _renumber_ids(v, new)


def _differences(a, b, later_s: float = 0.0, where: str = "") -> list[str]:
    """Ce qui change de a à b ; un instant peut avancer de `later_s`, une durée non."""
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        return [d for k in a for d in _differences(a[k], b[k], later_s, f"{where}.{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in _differences(x, y, later_s, f"{where}[{i}]")]
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        same = min(abs(b - a), abs(b - a - later_s)) <= ROUNDING_S
    else:
        same = a == b
    return [] if same else [f"{where} : {a} -> {b}"]


@pytest.fixture(scope="module")
def found() -> dict:
    return _found(*_read())


def test_a_une_autre_heure(found):
    header, rows = _read()
    _later(header, rows)
    assert found["events"]["events"] and found["moments"]["moments"]
    assert _differences(found, _found(header, rows), LATER_S) == []


def test_avec_d_autres_numeros_de_voiture(found):
    header, rows = _read()
    me = found["events"]["player"]["car_idx"]
    cars = list(range(len(rows[0]["CarIdxLapDistPct"])))
    new = dict(zip(cars, random.Random(1).sample(cars, len(cars))))
    # moi en voiture 0, un numéro comme un autre que rien ne doit prendre pour « aucune voiture »
    new[next(c for c in cars if new[c] == 0)], new[me] = new[me], 0
    _renumber(header, rows, new)
    again = _found(header, rows)
    assert again["events"]["player"]["car_idx"] == 0 != me
    _renumber_ids(again, {b: a for a, b in new.items()})
    assert _differences(found, again) == []
