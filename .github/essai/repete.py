"""Temporaire : répète les tests d'écriture, 4 à la fois (machine chargée), pendant 4 min."""
import subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
K = "simultanees or lectures_pendant"
fin = time.time() + 240
def boucle(i):
    r = []
    while time.time() < fin:
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_formats.py", "-k", K] + ["--count=10"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        r.append(p.stdout.strip().splitlines()[-1])
        if p.returncode: print("ECHEC", p.stdout[-1500:], flush=True)
    return r
with ThreadPoolExecutor(4) as pool: res = sum(pool.map(boucle, range(4)), [])
import re
def total(mot): return sum(int(m) for l in res for m in re.findall(rf"(\d+) {mot}", l))
print(f"MESURE {len(res)} series : {total('passed')} reussis, {total('failed')} echoues", flush=True)
