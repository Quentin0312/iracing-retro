"""Comparer deux passages dans un même virage (par défaut mon meilleur et mon pire).

Les deux passages sont rééchantillonnés sur les mêmes positions (tous les 5 m) :
on peut alors superposer vitesse, frein, accélérateur, volant et rapport, et
suivre l'écart de temps qui se creuse mètre après mètre. Les écarts sont
toujours « B moins A » : avec A = meilleur et B = pire, un écart de temps
positif est du temps perdu, un point de freinage négatif est un freinage plus tôt.
Clés en anglais (format iretro.pilotage) ; constats en français (affichés à Quentin).
"""
from __future__ import annotations

MIN_BRAKE_M = 5.0
MIN_SPEED_KMH = 2.0
MIN_THROTTLE_M = 10.0
MIN_PRESSURE_PCT = 5.0
MIN_COAST_S = 0.1


def _r(x, nd=3):
    return None if x is None else round(float(x), nd)


def _d(a, b, nd=1):
    return None if a is None or b is None else round(b - a, nd)


def _brk(p: dict, cle: str):
    return (p.get("braking") or {}).get(cle)


def comparer(a: dict, b: dict, trace_a: dict | None = None, trace_b: dict | None = None,
             apex_m: float | None = None) -> dict:
    """Écarts entre deux passages (dicts de pilotage.passages), et constats en clair."""
    deltas = {
        "time_s": _d(a.get("time_s"), b.get("time_s"), 3),
        "brake_start_m": _d(_brk(a, "start_m"), _brk(b, "start_m")),
        "brake_end_m": _d(_brk(a, "end_m"), _brk(b, "end_m")),
        "brake_duration_s": _d(_brk(a, "duration_s"), _brk(b, "duration_s"), 3),
        "brake_peak_pct": _d(_brk(a, "peak_pct"), _brk(b, "peak_pct")),
        "entry_speed_kmh": _d(a.get("entry_speed_kmh"), b.get("entry_speed_kmh")),
        "min_speed_kmh": _d(a.get("min_speed_kmh"), b.get("min_speed_kmh")),
        "min_speed_m": _d(a.get("min_speed_m"), b.get("min_speed_m")),
        "full_throttle_m": _d(a.get("full_throttle_m"), b.get("full_throttle_m")),
        "coast_s": _d(a.get("coast_s"), b.get("coast_s"), 3),
        "exit_speed_kmh": _d(a.get("exit_speed_kmh"), b.get("exit_speed_kmh")),
        "min_gear": _d(a.get("min_gear"), b.get("min_gear"), 0),
    }
    out = {"a": a["id"], "b": b["id"], "deltas": deltas}
    if trace_a and trace_b:
        n = min(len(trace_a["t_s"]), len(trace_b["t_s"]))
        courbe = [_r(trace_b["t_s"][i] - trace_a["t_s"][i]) for i in range(n)]
        out["time_delta_s"] = courbe
        if apex_m is not None and courbe:
            xs = trace_a["x_m"][:n]
            k = min(range(n), key=lambda i: abs(xs[i] - apex_m))
            out["loss_before_apex_s"] = courbe[k]
            out["loss_after_apex_s"] = _r((deltas["time_s"] or courbe[-1]) - courbe[k])
        out["traces"] = {"a": trace_a, "b": trace_b}
    out["findings"] = constats(a, b, deltas, out)
    return out


def constats(a: dict, b: dict, e: dict, cmp_: dict) -> list[str]:
    """Ce qui distingue B de A, en clair, du plus marquant au moins marquant."""
    phr: list[tuple[float, str]] = []
    if e["time_s"] is not None:
        phr.append((1e9, f"{b['id']} est {abs(e['time_s']):.2f} s plus {'lent' if e['time_s'] > 0 else 'rapide'} "
                         f"que {a['id']}."))
    if cmp_.get("loss_before_apex_s") is not None:
        phr.append((1e8, f"Écart avant le point le plus lent : {cmp_['loss_before_apex_s']:+.2f} s ; "
                         f"après : {cmp_['loss_after_apex_s']:+.2f} s."))
    fa, fb = a.get("braking"), b.get("braking")
    if fa and not fb:
        phr.append((50, f"Pas de freinage dans {b['id']}, freinage dans {a['id']}."))
    elif fb and not fa:
        phr.append((50, f"Freinage dans {b['id']}, pas dans {a['id']}."))
    if e["brake_start_m"] is not None and abs(e["brake_start_m"]) >= MIN_BRAKE_M:
        x = e["brake_start_m"]
        phr.append((abs(x), f"Freinage {abs(x):.0f} m plus {'tôt' if x < 0 else 'tard'}."))
    if e["brake_peak_pct"] is not None and abs(e["brake_peak_pct"]) >= MIN_PRESSURE_PCT:
        x = e["brake_peak_pct"]
        phr.append((abs(x), f"Pression de frein maximale {abs(x):.0f} points plus {'forte' if x > 0 else 'faible'}."))
    if e["min_speed_kmh"] is not None and abs(e["min_speed_kmh"]) >= MIN_SPEED_KMH:
        x = e["min_speed_kmh"]
        phr.append((abs(x) * 3, f"Vitesse mini {abs(x):.0f} km/h plus {'haute' if x > 0 else 'basse'}."))
    if e["full_throttle_m"] is not None and abs(e["full_throttle_m"]) >= MIN_THROTTLE_M:
        x = e["full_throttle_m"]
        phr.append((abs(x), f"Pleine charge reprise {abs(x):.0f} m plus {'tard' if x > 0 else 'tôt'}."))
    if e["coast_s"] is not None and abs(e["coast_s"]) >= MIN_COAST_S:
        x = e["coast_s"]
        phr.append((abs(x) * 100, f"{abs(x):.1f} s de roue libre en {'plus' if x > 0 else 'moins'}."))
    if e["exit_speed_kmh"] is not None and abs(e["exit_speed_kmh"]) >= MIN_SPEED_KMH:
        x = e["exit_speed_kmh"]
        phr.append((abs(x) * 2, f"Vitesse en sortie {abs(x):.0f} km/h plus {'haute' if x > 0 else 'basse'}."))
    if e["min_gear"]:
        x = int(e["min_gear"])
        phr.append((5, f"Rapport le plus bas : {abs(x)} {'au-dessus' if x > 0 else 'en dessous'}."))
    return [p for _, p in sorted(phr, key=lambda z: -z[0])]
