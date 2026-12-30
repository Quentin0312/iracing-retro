"""L'essai réel de la capture, en une commande : une douzaine de minutes sur le PC, sans y toucher.

    python -m tests.essai_capture [COURSE]          rend la main tout de suite, l'essai continue sans fenêtre
    python -m tests.essai_capture [COURSE] --ici    dans cette console

Avant : simulateur fermé, session Windows ouverte. COURSE : une course déjà filmée dont iRacing a encore le
replay ; sans elle, la plus courte.

1. Le choix écran ou casque de l'application passe sur l'écran puis revient, même quand le programme est tué entre les deux.
2. Trois minutes filmées comme la nuit, application fermée et écrans éteints : l'image, le son, les voitures relevées.
3. Un filmage tué net.
4. La même course sous un autre nom : reconnue, pas refilmée.

Après chaque filmage, les réglages d'iRacing et de Windows doivent être ceux du début. Le rapport, qui finit par « FINI », et les
journaux restent dans `iRacingRetro/diagnostics/essai-capture/` ; le reste est effacé.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

from iretro import awake, batch_state, controle_son, ecran_capture, fenetres_ui, fermeture, launch_replay, routage_audio, son_capture
from iretro.common import DATA_DIR, IRACING_VIDEOS
from iretro.ffmpeg import trouver_outils
from iretro.filet import demarrer_detache
from iretro.formats import CAR_FRAMES, COURSE, FULL_RACE, TELEMETRY, TRACE, is_filmed, read_car_frames
from iretro.iracing import display_mode, running, videos
from iretro.iracing.app_ui import MIN_NODES, App, windows_of
from iretro.iracing.mode_selector import MONITOR, Selector, wait
from iretro.lot import process
from iretro.retro import CODE_DEJA_FILMEE
from iretro.version import code_version

ROOT = Path(__file__).resolve().parent.parent
OUT = DATA_DIR / "diagnostics" / "essai-capture"
FILMED, TWIN = "essai-capture", "essai-doublon"      # les dossiers de course que l'essai crée, puis efface
HEADSET = "openxr"           # l'application est mise dessus si elle était sur l'écran : l'essai ne prouverait rien
MINUTES = 3
CHAIN_S = 20 * 60.0          # un filmage qui dure plus est figé
SOUND_S, SETTLE_S = 60.0, 150.0      # les gardiens passent toutes les 2 à 5 s, et refont ce que Windows a refusé
QUIET_DB = -40.0             # au-dessous, la vidéo est muette
LAST_LINES = 8               # du journal d'un filmage raté, recopiées dans le rapport
MOST_LOST = 8                # images d'affilée : au-delà, le freinage d'un adversaire ne se lit plus bien

RETRO = [sys.executable, "-m", "iretro.retro"]
# Ce que le journal d'un bon filmage dit (True) ou ne dit jamais : les mots cherchés, et ce qu'ils prouvent.
JOURNAL = ((True, "Le jeu s'ouvre à l'écran", "jeu ouvert à l'écran"),
           (True, " retrouvé.", "choix écran ou casque rendu"),
           (True, "simulateur envoyé sur", "son du jeu sur la sortie virtuelle"),
           (False, "s'entend encore sur", "son du jeu entendu nulle part ailleurs"),
           (True, "rendu à sa sortie d'avant", "sortie audio du jeu rendue avant de le fermer"),
           (False, "Attention", "rien d'anormal au journal"))


# ---------- fonctions pures (testées sans Windows) ----------
def differences(before: dict[str, list[str]], after: dict[str, list[str]]) -> list[str]:
    """Ce qui a changé d'un `snapshot` à l'autre, en toutes lettres."""
    out = []
    for key in {**before, **after}:
        gone, new = ([x for x in a.get(key, []) if x not in b.get(key, [])] for a, b in ((before, after), (after, before)))
        if gone or new:
            out.append(f"{key} : {', '.join(gone) or 'rien'} avant, {', '.join(new) or 'rien'} après")
    return out


def journal_checks(journal: str) -> list[tuple[bool, str]]:
    out = []
    for wanted, words, what in JOURNAL:
        said = [line.split("] ", 1)[-1].strip() for line in journal.splitlines() if words in line]
        out.append((bool(said) == wanted, " ; ".join([what, *said])))
    return out


def recording_check(folder: Path) -> tuple[bool, str]:
    """Toutes les voitures relevées pendant le filmage. Les images manquées au départ ne comptent pas : tout se met en route."""
    seen = read_car_frames(folder)
    if seen is None or len(seen.frame) < 2:
        return False, "voitures : aucun relevé"
    lost = [(t - seen.t[0], b - a - 1) for t, a, b in zip(seen.t, seen.frame, seen.frame[1:])]
    worst = max((n for at, n in lost if at > 3), default=0)
    return worst <= MOST_LOST, (f"{len(seen.cars)} voitures relevées sur {len(seen.frame)} images en {seen.t[-1] - seen.t[0]:.0f} s, "
                                f"{sum(n for _, n in lost)} manquées, {worst} d'affilée au plus")


# ---------- le PC ----------
def command(*words) -> str:
    done = subprocess.run([str(w) for w in words], capture_output=True, encoding="utf-8", errors="replace", cwd=ROOT,
                          creationflags=fermeture.NO_WINDOW)
    return done.stdout + done.stderr


def settings_files() -> list[Path]:
    docs = ecran_capture.IRACING_DOCS
    return [p for p in (docs / ecran_capture.APP_INI, *sorted(docs.glob(ecran_capture.AUTRES_MODES))) if p.is_file()]


def snapshot() -> dict[str, list[str]]:
    """Ce que la capture doit laisser comme elle l'a trouvé."""
    ecran_capture.rallumer()             # éteint, un écran peut quitter le bureau de Windows
    outputs, default = routage_audio.lister_sorties()
    return {"écrans": [f"{e.largeur}x{e.hauteur} en {e.x},{e.y}" for e in ecran_capture.lister_ecrans()],
            "sortie audio par défaut": [o.nom for o in outputs if o.id == default],
            "réglages à remettre": sorted(p.name for p in (DATA_DIR / "etat").rglob("*") if p.is_file()),
            "simulateur": ["ouvert" if fermeture.sim_ouvert() else "fermé"],
            **{p.name: p.read_text(encoding="utf-8", errors="replace").splitlines() for p in settings_files()}}


def silent_programs() -> list[str]:
    """Les programmes dont une fenêtre ne répond plus : le 30/12, il fallait plus de 3 s pour trouver celle d'iRacing parmi
    toutes. Une seconde au plus pour chacun. Ne lève jamais : ce n'est qu'un renseignement."""
    import ctypes
    from ctypes import wintypes as w
    try:
        send = ctypes.WinDLL("user32").SendMessageTimeoutW
        send.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT, ctypes.c_void_p]
        return [exe for exe in sorted(running.process_names())
                if not all(send(hwnd, 0, 0, 0, 2, 1000, None) for hwnd in windows_of({exe}))]  # WM_NULL, SMTO_ABORTIFHUNG
    except Exception as e:  # noqa: BLE001
        return [f"illisible ({e})"]


def night() -> str:
    """Application fermée par sa croix, écrans éteints, personne depuis plus d'une minute."""
    import ctypes
    for pid in fermeture.processus().get(fermeture.UI_EXE.lower(), []):
        command("taskkill", "/PID", pid)
    time.sleep(5)
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x0112, 0xF170, 2, 2, 1000, None)      # WM_SYSCOMMAND, SC_MONITORPOWER
    time.sleep(awake.HERE_S + 5)
    return (f"Comme la nuit : application {'sans fenêtre' if fermeture.processus() else 'fermée'}, écrans éteints, "
            f"personne depuis {awake.idle_s():.0f} s.")


def selector() -> Selector:
    return Selector(App(), fenetres_ui.montrer)


def sound_given_back() -> bool:
    """Le gardien d'une chaîne tuée a rendu au jeu, encore ouvert, sa sortie audio."""
    return wait(lambda: son_capture.lire_etat() is None, SOUND_S)


class Chain:
    """`iretro.retro` lancé comme par l'analyse, son journal à côté du rapport."""

    def __init__(self, replay: str, journal: str, *options: str):
        self.opened = fermeture.instantane()
        self.path = OUT / f"{journal}.log"
        with self.path.open("w", encoding="utf-8") as out:
            self.process = subprocess.Popen([*RETRO, replay, "--sans-montage", *options], cwd=ROOT, env=process.environnement_etape(),
                                            stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                            creationflags=fermeture.NO_WINDOW)

    @property
    def journal(self) -> str:
        return self.path.read_text(encoding="utf-8", errors="replace")

    @property
    def running(self) -> bool:
        return self.process.poll() is None

    def code(self) -> int | str:
        try:
            return self.process.wait(CHAIN_S)
        except subprocess.TimeoutExpired:
            self.kill()
            sound_given_back()
            self.close_iracing()
            return "aucun, figé"

    def kill(self) -> None:
        """Elle seule, comme un plantage : ses gardiens lui survivent. Dans un environnement virtuel, python.exe n'est qu'un
        lanceur : le vrai numéro de la chaîne est dans la note du son."""
        for pid in {self.process.pid, (son_capture.lire_etat() or {}).get("chaine_pid")} - {None}:
            command("taskkill", "/PID", pid, "/F")

    def close_iracing(self, say=lambda _m: None) -> None:
        """Ce qu'une chaîne tuée a laissé ouvert."""
        fermeture.fermer_iracing(self.opened, say=say)


# ---------- l'essai ----------
class Trial:
    def __init__(self, race: Path, replay: str):
        self.race, self.replay = race, replay
        self.begun = time.time()  # noqa: TID251  (comparé à l'âge des fichiers)
        self.choice = HEADSET
        self.opened = fermeture.instantane()
        self.before: dict[str, list[str]] = {}
        self.inis: list[Path] = []
        self.failed = 0

    def say(self, text: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {text}"
        with (OUT / "rapport.txt").open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        print(line, flush=True)

    def quote(self, lines: list[str]) -> None:
        for line in lines:
            self.say(f"     {line}")

    def check(self, *checks: tuple[bool, str]) -> bool:
        for ok, what in checks:
            self.say(f"{'OK  ' if ok else 'RATÉ'} {what}")
            self.failed += not ok
        return all(ok for ok, _ in checks)

    def current_choice(self) -> str | None:
        """Le choix que montre l'application. Sans fenêtre, elle est démarrée de nouveau : sa croix la laisse parfois tourner."""
        app = App()
        if app.read() is None:
            launch_replay.start_app(say=self.say)
            wait(lambda: len(app.read() or []) > MIN_NODES, launch_replay.COLD_START_S)
        return selector().read()

    def settled(self) -> None:
        wait(lambda: snapshot() == self.before, SETTLE_S)
        changed = differences(self.before, snapshot())
        self.check((not changed, " ; ".join(["réglages d'iRacing et de Windows comme au début", *changed])))

    def run(self) -> None:
        self.say(f"Code {code_version()}, course {self.race.name}, replay {self.replay}.")
        self.inis = settings_files()
        for ini in self.inis:
            shutil.copy2(ini, OUT)
        self.before = snapshot()
        for key, values in self.before.items():
            if not key.endswith(".ini"):
                self.say(f"     {key} : {', '.join(values) or 'rien'}")
        self.say(f"     programmes qui ne répondent plus : {', '.join(silent_programs()) or 'aucun'}")
        chosen = self.current_choice()
        self.say(f"     choix de l'application : {chosen}")
        if chosen == MONITOR:
            selector().choose(self.choice)
        self.choice = self.choice if chosen in (None, MONITOR) else chosen
        try:
            self.choice_goes_and_returns()
            if self.current_choice() is None:
                self.check((False, "choix de l'application pas reconnu : aucun filmage ne serait accepté, essai arrêté là"))
            elif self.filmed("filmage-de-nuit") or self.filmed("filmage", at_night=False):
                self.killed()
                self.same_race()
        finally:
            for name in (FILMED, TWIN):
                shutil.rmtree(DATA_DIR / "courses" / name, ignore_errors=True)
            for tree in (DATA_DIR / "diagnostics").glob("arbre-*.json"):       # ce que l'application montrait, si elle a surpris
                if tree.stat().st_mtime >= self.begun:
                    shutil.copy2(tree, OUT)
            self.left_as_it_was(chosen)

    def choice_goes_and_returns(self) -> None:
        done = subprocess.run([sys.executable, "-m", "iretro.iracing.display_mode", "--essai"], cwd=ROOT, capture_output=True,
                              encoding="utf-8", errors="replace", creationflags=fermeture.NO_WINDOW)
        self.quote((done.stdout + done.stderr).splitlines())
        self.check((done.returncode == 0, "choix écran ou casque changé puis rendu, même par un programme tué"))

    def film(self, journal: str) -> Chain:
        """Le relevé du replay est repris de la vraie course : le refaire prendrait deux minutes à chaque filmage."""
        folder = DATA_DIR / "courses" / FILMED
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        shutil.copy2(TRACE.path(self.race), TRACE.path(folder))
        return Chain(self.replay, journal, "--course", FILMED, "--sans-scan", "--course-max-min", str(MINUTES))

    def filmed(self, journal: str, at_night: bool = True) -> bool:
        """Vrai si une vidéo en est sortie, bonne ou non."""
        if at_night:
            self.say(night())
        chain, folder = self.film(journal), DATA_DIR / "courses" / FILMED
        code = chain.code()
        if not self.check((code == 0, f"{journal} : code {code}"), *journal_checks(chain.journal)):
            self.quote(chain.journal.splitlines()[-LAST_LINES:])
        video = next(iter((FULL_RACE.read(folder) or {}).get("segments") or []), None)
        if video:
            self.check(*self.video_checks(folder / Path(video["fichier"]).name), recording_check(folder))
            if TELEMETRY.path(self.race).exists():
                shutil.copy2(TELEMETRY.path(self.race), TELEMETRY.path(folder))
                late = controle_son.controler(folder)
                self.check((late is None or abs(late["offset_s"]) <= controle_son.ACCORD_S,
                            f"son calé sur l'image : {late or f'pas mesurable sur {MINUTES} minutes'}"))
            if CAR_FRAMES.path(folder).exists():
                shutil.copy2(CAR_FRAMES.path(folder), OUT)
        self.settled()
        return video is not None

    def video_checks(self, video: Path) -> list[tuple[bool, str]]:
        tools = trouver_outils(None, "x264", False)
        seen = tools.sonder(video)
        (width, height), rate, length = seen["taille"], seen["images_par_s"] or 0, seen["duree_image"]
        sound = command(tools.ffmpeg, "-hide_banner", "-i", video, "-vn", "-af", "volumedetect", "-f", "null", "-")
        loudest = float((re.search(r"max_volume: (-?[\d.]+) dB", sound) or ["", "-inf"])[1])
        return [((width, height) == (1920, 1080) and 59 < rate < 61, f"image en {width}x{height} à {rate:.1f} i/s"),
                (length > 60 * MINUTES - 10, f"{length:.0f} s filmées"), (loudest > QUIET_DB, f"son : {loudest} dB au plus fort")]

    def killed(self) -> None:
        already = videos.snapshot(IRACING_VIDEOS)
        chain = self.film("filmage-tue")
        try:
            seen = wait(lambda: videos.new_files(IRACING_VIDEOS, already) or not chain.running, CHAIN_S)
            if self.check((isinstance(seen, list) and chain.running, "deuxième filmage commencé")):
                time.sleep(10)
                sim, his = son_capture.sim_pid(), (son_capture.lire_etat() or {}).get("origine")
                chain.kill()
                self.check((sound_given_back() and routage_audio.lire(sim) == his, "filmage tué : le jeu retrouve sa sortie audio"))
        finally:
            if chain.running:
                chain.kill()
            chain.close_iracing(self.say)
            videos.discard_interrupted_capture(IRACING_VIDEOS, already, [], say=self.say, reason="Filmage tué")
        self.settled()

    def same_race(self) -> None:
        """La vraie course n'en change pas : ce replay est le sien, il n'en montre rien de plus."""
        def files() -> dict[str, tuple[int, int]]:
            return {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in self.race.iterdir() if p.is_file()}
        known = files()
        code = Chain(self.replay, "doublon", "--course", TWIN, "--reprendre", "--course-max-min", "1").code()
        self.check((code == CODE_DEJA_FILMEE, f"même course sous un autre nom, pas refilmée : code {code}"),
                   (files() == known, f"{self.race.name} inchangée"))
        self.settled()

    def left_as_it_was(self, chosen: str | None) -> None:
        """Les fichiers de réglage d'iRacing remis si un filmage ne l'a pas fait ; l'application sur son choix, ouverte ou fermée
        comme au début."""
        for ini in self.inis:
            if ini.read_bytes() != (OUT / ini.name).read_bytes():
                shutil.copy2(OUT / ini.name, ini)
                self.say(f"     {ini.name} : remis par l'essai")
        now = self.current_choice()
        if chosen:
            self.check((now == self.choice and not display_mode.pending(), f"application restée sur {now}"))
        if chosen == MONITOR:
            self.check((selector().choose(MONITOR), "application remise sur l'écran, comme au début"))
        fermeture.fermer_iracing(self.opened, say=self.say)


def pick(name: str | None) -> tuple[Path, str]:
    """(dossier de la course, fichier du replay) : la course demandée, sinon la plus courte."""
    found = []
    for race, replay in batch_state.identify(launch_replay.list_replays(), batch_state.load_state(DATA_DIR / "lot"), DATA_DIR).items():
        folder = DATA_DIR / "courses" / Path(race).stem
        if name in (None, folder.name) and is_filmed(folder) and TRACE.path(folder).exists():
            end_s = ((COURSE.read(folder) or {}).get("chrono") or {}).get("fin_trace_s")
            found.append((end_s or float("inf"), folder, replay.name))
    if not found:
        raise SystemExit(f"{name or 'Aucune course'} : pas de course filmée dont iRacing a encore le replay.")
    return min(found)[1:]


def attempt(race: Path, replay: str) -> int:
    """L'essai, dans ce programme ; renvoie le nombre de contrôles ratés."""
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    awake.keep_awake()
    trial = Trial(race, replay)
    try:
        with batch_state.Lock(DATA_DIR / "lot"):       # aucune analyse ne démarre pendant l'essai
            trial.run()
    except (Exception, SystemExit):  # noqa: BLE001  (le rapport doit dire pourquoi l'essai s'est arrêté)
        trial.check((False, traceback.format_exc()))
    trial.say(f"FINI : {f'{trial.failed} raté(s)' if trial.failed else 'tout est bon'}.")
    return trial.failed


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("course", nargs="?")
    p.add_argument("--ici", action="store_true")
    a = p.parse_args()
    if sys.platform != "win32":
        raise SystemExit("Cet essai se fait sur le PC, sous Windows.")
    race, replay = pick(a.course)
    if batch_state.read_lock(DATA_DIR / "lot") or fermeture.sim_ouvert() or awake.session_locked():
        raise SystemExit("Une analyse est en cours, le simulateur est ouvert ou la session est verrouillée : rien n'est essayé.")
    if not a.ici:
        if demarrer_detache([sys.executable, "-m", "tests.essai_capture", race.name, "--ici"], cwd=ROOT, console=True) is None:
            raise SystemExit("L'essai n'a pas pu démarrer.")
        print(f"Essai lancé pour une douzaine de minutes. Rapport, fini quand sa dernière ligne dit « FINI » : {OUT / 'rapport.txt'}")
        return
    raise SystemExit(1 if attempt(race, replay) else 0)


if __name__ == "__main__":
    main()
