"""Temporaire : lectures refusées ou « absentes » pendant qu'un autre écrit (code de la branche)."""
import collections, multiprocessing as mp, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, ".")
from iretro.formats import read_json, write_json

def ecrire(p, stop):
    i = 0
    while not stop.is_set(): write_json(p, {"i": i, "x": "y" * 20000}); i += 1

if __name__ == "__main__":
    for ecrivains in (1, 4):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            p = Path(d) / "state.json"; write_json(p, {}); stop = mp.Event()
            ps = [mp.Process(target=ecrire, args=(p, stop)) for _ in range(ecrivains)]; [x.start() for x in ps]
            time.sleep(1); err = collections.Counter(); n = 0; none = 0; t = time.time()
            while time.time() - t < 15:
                n += 1
                try: p.read_bytes()
                except OSError as e: err[(type(e).__name__, e.winerror)] += 1
                none += read_json(p) is None
            stop.set(); [x.join() for x in ps]
            print(f"MESURE {ecrivains} ecrivain(s) : {n} lectures, erreurs brutes {dict(err)}, read_json None {none}", flush=True)
