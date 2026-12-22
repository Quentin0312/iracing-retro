"""Temporaire : nature des lectures refusees."""
import collections, os, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, ".")
from iretro.formats import core
os.fsync = lambda fd: None
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    p = Path(d) / "state.json"; core.write_json(p, {}); fin = time.time() + 20
    err = collections.Counter(); suite = collections.Counter()
    def ecrire():
        while time.time() < fin: core.write_json(p, {"x": "y" * 20000})
    def lire():
        while time.time() < fin:
            k = 0
            while True:
                try: b = p.read_bytes(); err["ok" if b else "vide"] += 1; break
                except OSError as e:
                    k += 1; err[f"{type(e).__name__} errno={e.errno} winerror={e.winerror}"] += 1; time.sleep(0.001)
            suite[min(k, 20)] += 1; time.sleep(0.001)
    th = [threading.Thread(target=f) for f in [ecrire] * 8 + [lire]]; [t.start() for t in th]; [t.join() for t in th]
print("MESURE", dict(err), dict(sorted(suite.items())), flush=True)
