"""Temporaire : qui refuse os.replace sous Windows, et combien de fois de suite."""
import collections, multiprocessing as mp, os, random, sys, tempfile, threading, time, uuid
from pathlib import Path

OLD = (0.02, 0.05, 0.1, 0.2, 0.4, 0.8)
LOCK = threading.Lock()

def one(target, strat, data=b"y" * 20000):
    """(essais refusés, durée du remplacement, codes d'erreur, réussi)"""
    tmp = target.with_name(f"{target.name}.{uuid.uuid4().hex[:12]}.part")
    with open(tmp, "wb") as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    t = time.perf_counter(); n = 0; codes = []
    def tries():
        nonlocal n
        while True:
            try:
                os.replace(tmp, target); return True
            except PermissionError as e:
                codes.append(e.winerror); n += 1
                el = time.perf_counter() - t
                if strat == "old":
                    if n > len(OLD): return False
                    time.sleep(OLD[n - 1])
                else:
                    if el > 10: return False
                    time.sleep(random.uniform(0.001, min(0.05, 0.002 * 2 ** n)))
    if strat == "lock":
        with LOCK: ok = tries()
    else: ok = tries()
    d = time.perf_counter() - t
    tmp.unlink(missing_ok=True)
    return n, d, codes, ok

def worker(target, strat, count, q=None):
    r = [one(target, strat) for _ in range(count)]
    if q: q.put(r)
    return r

def reader(target, stop):
    while not stop.is_set():
        try: target.read_bytes()
        except OSError: pass
        time.sleep(0.001)

def run(mode, n, strat, count, read=False):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        target = Path(d) / "state.json"; target.write_bytes(b"x")
        stop = threading.Event()
        if read: threading.Thread(target=reader, args=(target, stop), daemon=True).start()
        res = []; t = time.perf_counter()
        if mode == "fils":
            out = [None] * n
            def go(i): out[i] = worker(target, strat, count)
            th = [threading.Thread(target=go, args=(i,)) for i in range(n)]
            [x.start() for x in th]; [x.join() for x in th]
            res = sum(out, [])
        else:
            q = mp.Queue(); ps = [mp.Process(target=worker, args=(target, strat, count, q)) for _ in range(n)]
            [p.start() for p in ps]; res = sum((q.get() for _ in ps), []); [p.join() for p in ps]
        wall = time.perf_counter() - t; stop.set()
    tot = len(res); codes = collections.Counter(c for r in res for c in r[2])
    hist = collections.Counter(min(r[0], 12) for r in res)
    att = tot + sum(r[0] for r in res)
    print(f"{mode:9} x{n} {strat:7} lecteur={read!s:5} ecritures={tot} echecs={sum(not r[3] for r in res)} "
          f"refus/essai={sum(codes.values()) / att:.1%} codes={dict(codes)} attente max={max(r[1] for r in res):.2f}s "
          f"total={wall:.1f}s refus par ecriture={dict(sorted(hist.items()))}", flush=True)

if __name__ == "__main__":
    print(sys.version, os.cpu_count(), flush=True)
    run("fils", 1, "old", 300)
    run("fils", 1, "old", 300, True)
    for strat in ("old", "deadline", "lock"):
        run("fils", 8, strat, 250)
        run("fils", 8, strat, 250, True)
    for strat in ("old", "deadline"):
        run("processus", 8, strat, 250)
        run("processus", 8, strat, 250, True)
