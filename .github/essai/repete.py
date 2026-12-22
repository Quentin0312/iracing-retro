"""Temporaire."""
import os, subprocess, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, ".")
from iretro.formats import core
if sys.argv[1] == "tests":
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "--count", "40", "tests/test_formats.py", "-k", "simultanees or lectures_pendant or absent"], capture_output=True, text=True)
    print("MESURE", r.stdout[-300:].splitlines()[-1:], flush=True); print(r.stdout[-2500:]); sys.exit(r.returncode)
if sys.argv[1] == "sans-fsync": os.fsync = lambda fd: None
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    p = Path(d) / "state.json"; core.write_json(p, {}); fin = time.time() + 45
    W, K, N, pire = [], [], [], [0.0]
    def ecrire():
        while time.time() < fin:
            try: core.write_json(p, {"x": "y" * 20000}); W.append(1)
            except OSError: K.append(1)
    def lire():
        while time.time() < fin:
            t = time.time(); N.append(core.read_json(p) is None); pire[0] = max(pire[0], time.time() - t); time.sleep(0.001)
    th = [threading.Thread(target=f) for f in [ecrire] * 8 + [lire]]; [t.start() for t in th]; [t.join() for t in th]
print("MESURE", sys.argv[1], "ecritures", len(W), "ratees", len(K), "lectures", len(N), "vides", sum(N), "pire lecture", round(pire[0], 2), flush=True)
sys.exit(bool(K or sum(N)))
