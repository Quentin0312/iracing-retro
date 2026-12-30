"""Relève toutes les voitures pendant un filmage : avancement, volant, rapport, surface et tour, à chaque image du
replay (60 par seconde).

D'un adversaire, un replay ne montre rien de plus, et seulement lu en vitesse normale : le filmage de la course est la
seule lecture de ce genre. Le relevé se range à côté de la vidéo (`car_frames.jsonl.gz`, docs/format-car-frames.md).

Le filmage passe avant tout. Le relevé a son propre fil et sa propre connexion au simulateur, qu'il ne commande jamais.
Aucune de ses méthodes ne lève : s'il rate, le journal dit pourquoi et la vidéo se fait quand même. Il travaille par
petits morceaux : occuper Python une dizaine de ms d'affilée ferait perdre des échantillons à l'enregistreur du son,
qui tourne dans le même programme. Rien ne va sur le disque avant la fin de la capture.
"""
from __future__ import annotations

import math
import threading
import time
from pathlib import Path

from .. import compat
from ..common import connect
from ..formats import CarFramesWriter
from ..scan_replay import installed_version

CAR_VARS = {"lap_pct": "CarIdxLapDistPct", "steering_deg": "CarIdxSteer", "gear": "CarIdxGear",
            "track_surface": "CarIdxTrackSurface", "lap": "CarIdxLap"}
NEEDED = ("ReplayFrameNum", "SessionNum", "SessionTime", "CarIdxLapDistPct")
# Un dix-millionième de tour, soit 0,5 mm ; un centième de degré, positif à gauche comme iRacing.
CONVERT = {"lap_pct": lambda v: round(v, 7), "steering_deg": lambda v: round(math.degrees(v), 2)}
FRAMES_PER_LINE = 30         # 1,5 ms de calcul pour 20 voitures : le son attend 0,5 ms au pire (essai du 28/12)
PAUSE_S = 0.002              # par time.sleep : sous Windows, l'attente d'un Event peut durer 16 ms et rater une image
CONNECT_S = 5.0
STOP_S = 2.0


class CarRecorder:
    """`start()` avant la capture, `stop()` après, puis `save(dossier)`."""

    def __init__(self, session_num: int):
        self._session_num = session_num
        self._writer: CarFramesWriter | None = None
        self._missed = 0
        self._error: str | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="car-recorder", daemon=True)

    def start(self) -> None:
        try:
            self._thread.start()
        except RuntimeError as e:          # le système ne peut plus ouvrir de fil
            self._error = str(e)

    def stop(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(STOP_S)

    def save(self, folder: Path, say=print, filmed: str = "Course entière") -> None:
        """Écrit le relevé et dit au journal ce qu'il vaut. `filmed` : ce qui vient d'être filmé."""
        try:
            said = self._save(folder)
        except Exception as e:  # noqa: BLE001
            said = f"voitures non relevées ({e}), la vidéo n'en dépend pas."
        say(f"{filmed} : {said}")

    def _save(self, folder: Path) -> str:
        if self._thread.is_alive():
            raise RuntimeError("la lecture ne s'est pas arrêtée")
        if self._writer is None or not self._writer.frames:
            raise RuntimeError(self._error or "aucune image de la course")
        self._writer.save(folder)
        cut = f" ; lecture arrêtée en route ({self._error})" if self._error else ""
        return f"{len(self._writer.cars)} voitures relevées sur {self._writer.frames} images, {self._missed} manquées{cut}."

    # ---------- dans son fil ----------
    def _run(self) -> None:
        try:
            ir = connect(CONNECT_S)
            if ir is None:
                raise RuntimeError("le simulateur ne répond pas")
            try:
                self._read(ir)
            finally:
                ir.shutdown()
        except Exception as e:  # noqa: BLE001
            self._error = str(e) or type(e).__name__

    def _read(self, ir) -> None:
        names = compat.resolve_vars([*NEEDED, *CAR_VARS.values()], ir.var_headers_names or [])
        if missing := [v for v in NEEDED if v not in names]:
            raise RuntimeError(f"absent de cette version d'iRacing : {', '.join(missing)}")
        columns = {column: names[v] for column, v in CAR_VARS.items() if v in names}
        self._writer = CarFramesWriter(self._session_num, compat.iracing_info(
            {"WeekendInfo": ir["WeekendInfo"]}, compat.sdk_version(ir), installed_version()))
        rows, last = [], None
        while not self._stop.is_set():
            ir.freeze_var_buffer_latest()              # attend l'image suivante, 32 ms au plus
            try:
                frame = ir[names["ReplayFrameNum"]]
                if frame != last and ir[names["SessionNum"]] == self._session_num:
                    rows.append((frame, ir[names["SessionTime"]], {column: ir[v] for column, v in columns.items()}))
                    self._missed += max(0, frame - last - 1) if last is not None else 0
                    last = frame
            finally:
                ir.unfreeze_var_buffer_latest()
            if len(rows) == FRAMES_PER_LINE:
                self._keep(rows)
                rows = []
            time.sleep(PAUSE_S)
        if rows:
            self._keep(rows)

    def _keep(self, rows: list[tuple[int, float, dict[str, list]]]) -> None:
        """Range des images qui se suivent par voiture, puis par mesure. Une voiture hors du décor du début à la fin
        n'y est pas."""
        frame, t, values = zip(*rows)
        by_car = {column: list(zip(*(v[column] for v in values))) for column in values[0]}
        here = [idx for idx, progress in enumerate(by_car["lap_pct"]) if max(progress) >= 0]
        self._writer.add(list(frame), [round(s, 4) for s in t], {
            idx: {column: list(map(CONVERT.get(column, int), cars[idx])) for column, cars in by_car.items()} for idx in here})
