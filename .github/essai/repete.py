"""Temporaire. contention : ancien et nouveau code, 8 ecrivains et un lecteur, sans fsync (contention maximale).
tests : les tests d'ecriture repetes, 4 a la fois."""
import os, re, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, ".")
if sys.argv[1] == "tests":
    fin = time.time() + 150
    def boucle(i):
        r = []
        while time.time() < fin:
            p = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "tests/test_formats.py", "-k", "simultanees or lectures_pendant", "--count=5"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            r.append(p.stdout)
            if p.returncode: print("ECHEC", p.stdout[-1500:], flush=True)
        return r
    with ThreadPoolExecutor(4) as pool: res = "\n".join(sum(pool.map(boucle, range(4)), []))
    print("MESURE tests :", {m: sum(map(int, re.findall(rf"(\d+) {m}", res))) for m in ("passed", "failed")}, flush=True)
else:
    from iretro.formats import core
    os.fsync = lambda fd: None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        p = Path(d) / "state.json"; core.write_json(p, {}); fin = time.time() + float(os.environ.get("DUREE", 60))
        n = {"ecritures": 0, "echecs ecriture": 0, "lectures": 0, "lectures None": 0, "attente max": 0.0}; v = threading.Lock()
        def ecrire():
            while time.time() < fin:
                t = time.time(); rate = 0
                try: core.write_json(p, {"x": "y" * 20000})
                except PermissionError: rate = 1
                with v: n["ecritures"] += 1; n["echecs ecriture"] += rate; n["attente max"] = max(n["attente max"], round(time.time() - t, 2))
        def lire():
            while time.time() < fin:
                r = core.read_json(p) is None; n["lectures"] += 1; n["lectures None"] += r; time.sleep(0.001)
        th = [threading.Thread(target=f) for f in [ecrire] * 8 + [lire]]; [t.start() for t in th]; [t.join() for t in th]
    print("MESURE", sys.argv[2], n, flush=True)
