"""Enregistreur du son d'une sortie audio (loopback WASAPI), horodaté.

Brique indépendante : elle enregistre ce que joue une sortie audio de Windows
(par ex. la sortie virtuelle où l'on envoie iRacing pendant la capture) dans un
fichier WAV, et note l'instant (horloge time.perf_counter) de son premier
échantillon. Ça permet de recaler ce son sur une vidéo dont on connaît aussi
l'instant de départ.

Les silences sont comblés par des zéros (la bibliothèque soundcard le fait quand
la sortie ne joue rien), donc la durée du WAV suit le temps réel.

Usage (diagnostic) :
  python -m iretro.enregistreur_son              liste les sorties audio
  python -m iretro.enregistreur_son --calibrer   replay ouvert, iRacing sur la sortie par
      défaut : mesure le retard de démarrage de la capture vidéo d'iRacing par rapport
      à l'ordre de démarrage (3 captures de 10 s comparées à l'enregistrement).
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path

from .ffmpeg import chemin_ffmpeg, ffprobe_voisin

TAUX = 48000
BLOC = 480  # 10 ms
SEUIL_MUET = 0.001           # -60 dBFS : un moteur dépasse de loin, un appareil sans signal reste dessous


@dataclass
class Prise:
    wav: Path
    debut: float     # perf_counter du premier échantillon
    duree_s: float
    debut_brut: float = 0.0  # estimation au premier bloc (diagnostic : moins fiable)
    crete: float = 1.0       # niveau le plus fort entendu, de 0 à 1

    @property
    def muette(self) -> bool:
        """Rien d'audible du début à la fin : le programme jouait ailleurs."""
        return self.crete < SEUIL_MUET


class Enregistreur:
    """with Enregistreur(sortie, wav) as e: ... ; e.prise après la sortie du with. sortie : son id Windows (deux
    sorties peuvent porter le même nom) ou son nom ; None, celle par défaut."""

    def __init__(self, sortie: str | None, wav: Path, taux: int = TAUX):
        self.sortie, self.wav, self.taux = sortie, Path(wav), taux
        self.prise: Prise | None = None
        self._stop = threading.Event()
        self._pret = threading.Event()
        self._erreur: BaseException | None = None
        self._fil = threading.Thread(target=self._boucle, daemon=True)
        self._debut: float | None = None
        self._dernier: float | None = None
        self._n = 0
        self._crete = 0.0

    def _micro(self):
        import soundcard as sc
        nom = self.sortie or sc.default_speaker().name
        return sc.get_microphone(nom, include_loopback=True)

    def _boucle(self):
        try:
            import numpy as np
            import comtypes
            try:
                comtypes.CoInitialize()
            except OSError:
                pass
            self.wav.parent.mkdir(parents=True, exist_ok=True)
            with wave.open(str(self.wav), "wb") as w, \
                    self._micro().recorder(samplerate=self.taux, channels=2, blocksize=BLOC) as rec:
                w.setnchannels(2)
                w.setsampwidth(2)
                w.setframerate(self.taux)
                rec.flush()
                self._pret.set()
                while not self._stop.is_set():
                    bloc = rec.record(numframes=BLOC)
                    t = time.perf_counter()
                    if self._debut is None:
                        self._debut = t - len(bloc) / self.taux
                    self._n += len(bloc)
                    self._dernier = t
                    self._crete = max(self._crete, float(np.abs(bloc).max(initial=0.0)))
                    w.writeframes((np.clip(bloc, -1, 1) * 32767).astype("<i2").tobytes())
        except BaseException as e:  # noqa: BLE001
            self._erreur = e
            self._pret.set()

    def __enter__(self):
        """Ne lève jamais : un son raté ne doit pas faire rater la capture. En cas
        d'échec, `prise` reste None et `erreur` dit pourquoi."""
        self._fil.start()
        self._pret.wait(10)
        t = time.time()
        while self._debut is None and self._fil.is_alive() and time.time() - t < 5:
            time.sleep(0.005)
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._fil.join(5)
        if self._erreur is None and self._debut is not None:
            # Le premier bloc arrive avec un retard variable (démarrage du flux) ; une fois
            # lancé, le flux est continu (silences comblés) : on date donc le début à partir
            # du dernier bloc reçu et du nombre d'échantillons.
            debut = self._dernier - self._n / self.taux
            self.prise = Prise(self.wav, debut, self._n / self.taux, self._debut, self._crete)
        return False

    @property
    def erreur(self) -> str | None:
        if self._erreur:
            return str(self._erreur)
        return None if self._debut is not None else "aucun son reçu"


# ---------- remise du son dans la vidéo ----------
# Délai entre l'ordre de démarrer la capture (SDK) et la première image de la vidéo
# d'iRacing. Mesuré sur le PC avec --calibrer ; réglable par IRETRO_RETARD_CAPTURE_MS.
RETARD_CAPTURE_S = float(os.environ.get("IRETRO_RETARD_CAPTURE_MS", "0")) / 1000


# Délais maximum des outils lancés après la capture : jamais d'attente sans fin (un ffmpeg bloqué
# ferait tourner l'étape à vide jusqu'à l'arrêt net du lot). ffprobe lit l'en-tête : quelques
# secondes, même sur un disque chargé ; remettre le son recopie toute la vidéo (17 Go pour une
# course) : bien moins d'une heure.
DELAI_FFPROBE_S = 900.0
DELAI_REMISE_SON_S = 3600.0


class DureeInconnue(RuntimeError):
    """ffprobe n'a pas répondu à temps : la vidéo n'est pas pour autant illisible (jamais supprimée)."""


def duree_video(video: Path) -> float | None:
    """Durée de la vidéo en secondes ; None si elle est illisible. DureeInconnue si ffprobe ne
    répond pas dans le délai : on ne sait pas, ce n'est pas « illisible »."""
    probe = ffprobe_voisin(chemin_ffmpeg())
    try:
        r = subprocess.run([str(probe) if probe.exists() else "ffprobe", "-v", "error", "-show_entries",
                            "format=duration", "-of", "csv=p=0", str(video)], capture_output=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=DELAI_FFPROBE_S)
    except subprocess.TimeoutExpired:
        raise DureeInconnue(f"ffprobe sans réponse en {DELAI_FFPROBE_S / 60:.0f} min sur {video.name}") from None
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def taille_video(video: Path) -> tuple[int, int] | None:
    """(largeur, hauteur) de l'image ; None si ffprobe ne le dit pas."""
    probe = ffprobe_voisin(chemin_ffmpeg())
    try:
        r = subprocess.run([str(probe) if probe.exists() else "ffprobe", "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=width,height", "-of", "csv=p=0", str(video)],
                           capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                           timeout=DELAI_FFPROBE_S)
        largeur, hauteur = r.stdout.strip().split(",")[:2]
        return int(largeur), int(hauteur)
    except (subprocess.TimeoutExpired, ValueError):
        return None


def remettre_son(video: Path, prise: Prise, t_ordre: float, retard_s: float | None = None,
                 garder_wav: bool = False) -> None:
    """Remplace la piste son de `video` par l'enregistrement, recalé : la première image
    de la vidéo correspond à l'instant t_ordre + retard. Le WAV est supprimé ensuite
    (sauf garder_wav, pour une vidéo en plusieurs morceaux)."""
    retard = RETARD_CAPTURE_S if retard_s is None else retard_s
    decal = t_ordre + retard - prise.debut   # position du début de la vidéo dans le WAV
    entree = ["-ss", f"{decal:.3f}"] if decal >= 0 else ["-itsoffset", f"{-decal:.3f}"]
    tmp = video.with_name(video.stem + ".son-tmp" + video.suffix)
    try:
        r = subprocess.run([chemin_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(video),
                            *entree, "-i", str(prise.wav), "-map", "0:v:0", "-map", "1:a:0",
                            # apad + shortest : le son est complété par du silence, la vidéo garde
                            # toute sa longueur même si l'enregistrement s'arrête avant elle.
                            "-c:v", "copy", "-af", "apad", "-c:a", "aac", "-b:a", "192k", "-shortest",
                            "-movflags", "+faststart", str(tmp)], capture_output=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=DELAI_REMISE_SON_S)
    except subprocess.TimeoutExpired:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"ffmpeg n'a pas remis le son en {DELAI_REMISE_SON_S / 60:.0f} min : arrêté, "
                           "vidéo gardée sans le son enregistré") from None
    if r.returncode != 0 or not tmp.exists():
        if tmp.exists():
            tmp.unlink()
        raise RuntimeError(f"ffmpeg n'a pas pu remettre le son : {(r.stderr or '')[-500:]}")
    try:
        avant, apres = duree_video(video), duree_video(tmp)
    except DureeInconnue:
        tmp.unlink(missing_ok=True)                 # sans contrôle de la durée, l'originale reste
        raise
    if avant is not None and (apres is None or apres < avant - 0.1):
        tmp.unlink(missing_ok=True)                 # jamais une vidéo raccourcie à la place de l'originale
        raise RuntimeError(f"son non remis : la vidéo aurait perdu {avant - (apres or 0):.2f} s")
    tmp.replace(video)
    if not garder_wav:
        prise.wav.unlink(missing_ok=True)


def attendre_vidcap(ir, actif: bool, timeout_s: float = 3.0) -> float | None:
    """perf_counter du moment où le SDK signale que la capture vidéo a vraiment
    démarré (actif=True) ou s'est arrêtée (VidCapActive). None si jamais vu."""
    fin = time.perf_counter() + timeout_s
    while time.perf_counter() < fin:
        v = ir["VidCapActive"]
        if v is None:
            return None
        if bool(v) == actif:
            return time.perf_counter()
        time.sleep(0.002)
    return None


# ---------- recalage ----------
def decalage_par_correlation(ref, autre, taux: int, max_s: float = 3.0) -> float:
    """De combien de secondes `autre` est en retard sur `ref` (positif : le même son
    arrive plus tard dans `autre`). Corrélation croisée par FFT sur la voie mono."""
    import numpy as np
    a = ref.mean(axis=1) if ref.ndim == 2 else ref
    b = autre.mean(axis=1) if autre.ndim == 2 else autre
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    c = np.fft.irfft(np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n)), n)
    m = int(max_s * taux)
    lags = np.concatenate([np.arange(0, m), np.arange(-m, 0)])
    vals = np.concatenate([c[:m], c[-m:]])
    return float(lags[int(np.argmax(vals))]) / taux


def read_wav(path: Path):
    """Un .wav PCM 16 bits : (échantillons float32 de forme (n, voies), fréquence)."""
    import numpy as np
    with wave.open(str(path), "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype("float32") / 32768
        return x.reshape(-1, w.getnchannels()), w.getframerate()


def _cameras_repere(ir):
    """(numéro de voiture, groupe repère, groupe du clip) pour le calibrage."""
    from .common import camera_group_nums, player_car
    from .synchro import camera_repere
    nums = camera_group_nums(ir)
    groupes = [g.get("GroupName", "") for g in (ir["CameraInfo"] or {}).get("Groups", [])]
    clip = next((g for g in groupes if g.lower() == "chase"), groupes[0] if groupes else None)
    rep = camera_repere(clip or "", groupes)
    return str(player_car(ir).get("car_number")), nums.get((rep or "").lower()), nums.get((clip or "").lower())


def _calibrer(n: int = 4, duree_s: float = 10.0) -> None:
    """iRacing joue sur la sortie par défaut : sa vidéo a donc le vrai son. On enregistre
    la même sortie en parallèle et on mesure où commence la vidéo par rapport à l'ordre
    de démarrage de la capture."""
    import tempfile
    import irsdk
    from .iracing.videos import snapshot, wait_new_file
    from .common import IRACING_VIDEOS, connect, data_dir
    ir = connect(timeout_s=10)
    if ir is None:
        raise SystemExit("iRacing ne répond pas : ouvrir un replay d'abord.")
    ff = chemin_ffmpeg()
    diag = data_dir("diagnostics")
    # En course, voiture en mouvement : en début de replay (essais, voiture au garage)
    # iRacing ignore les caméras sur ma voiture et reste en vue Scenic.
    from .scan_replay import race_session_num, seek
    sn = race_session_num(ir)
    seek(ir, sn, 0)
    t0 = float(ir["SessionTime"] or 0)
    ir.cam_set_state((ir["CamCameraState"] or 0) | irsdk.CameraState.ui_hidden)
    mesures, residus, images = [], [], []
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(1, n + 1):
            ref_wav = Path(tmp) / f"ref{i}.wav"
            seek(ir, sn, t0 + 120 + 30 * i)
            before = snapshot(IRACING_VIDEOS)
            voiture, cam_rep, cam_clip = _cameras_repere(ir)
            ir.cam_switch_num(voiture, cam_rep, 0)
            ir.replay_set_play_speed(1)
            time.sleep(1.0)
            with Enregistreur(None, ref_wav) as e:
                time.sleep(0.5)
                t_ordre = time.perf_counter()
                ir.video_capture(irsdk.VideoCaptureMode.start_video_capture)
                t_actif = attendre_vidcap(ir, True)
                time.sleep(1.6)
                ir.cam_switch_num(voiture, cam_clip, 0)
                t_coupe = time.perf_counter()
                time.sleep(duree_s - 1.6)
                t_fin = time.perf_counter()
                ir.video_capture(irsdk.VideoCaptureMode.end_video_capture)
                t_inactif = attendre_vidcap(ir, False)
                time.sleep(0.5)
            ir.replay_set_play_speed(0)
            f = wait_new_file(IRACING_VIDEOS, before)
            if f is None:
                raise SystemExit("Aucune vidéo produite.")
            dest = diag / f"calibrage-son-{i}{f.suffix.lower()}"
            if dest.exists():
                dest.unlink()
            f.replace(dest)
            vid_wav = Path(tmp) / f"vid{i}.wav"
            subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-i", str(dest), "-vn",
                            "-ac", "2", "-ar", str(TAUX), "-c:a", "pcm_s16le", str(vid_wav)], check=True)
            ref, _ = read_wav(ref_wav)
            vid, _ = read_wav(vid_wav)
            # Où, dans l'enregistrement, se trouve le début de la vidéo :
            pos_video = -decalage_par_correlation(ref, vid, TAUX, max_s=5.0)
            t_video = e.prise.debut + pos_video
            retard = t_video - t_ordre
            fin = t_video + len(vid) / TAUX - t_fin
            brut = e.prise.debut_brut + pos_video - t_ordre
            mesures.append(retard)
            from .synchro import LATENCE_CAMERA_S, scores_de_coupe, choisir_coupe
            scores = scores_de_coupe(dest, 5.0)
            v_coupe = choisir_coupe(scores, fenetre=(max(0.0, t_coupe - t_ordre - 1.6), t_coupe - t_ordre))
            top = sorted(scores, key=lambda x: x[1], reverse=True)[:3]
            if v_coupe is None:
                print(f"  Image : coupe de repère introuvable (meilleurs scores {top})")
            else:
                t_image0 = t_coupe + LATENCE_CAMERA_S - v_coupe
                ecart_img = t_image0 - t_video
                print(f"  Image : coupe à {v_coupe:.3f} s dans la vidéo, soit début {(t_image0 - t_ordre) * 1000:+.0f} ms "
                      f"après l'ordre ; image - son de la vidéo = {ecart_img * 1000:+.0f} ms (scores {top})")
                images.append(ecart_img)
            if t_actif is not None:
                res = t_video - t_actif
                residus.append(res)
                fin_inactif = (t_video + len(vid) / TAUX - t_inactif) if t_inactif else float("nan")
                print(f"  VidCapActive : passé à 1 {(t_actif - t_ordre) * 1000:+.0f} ms après l'ordre ; "
                      f"vidéo - VidCapActive = {res * 1000:+.0f} ms ; fin - retour à 0 = "
                      f"{fin_inactif * 1000:+.0f} ms")
            print(f"Essai {i} : la vidéo commence {retard * 1000:+.0f} ms après l'ordre de capture, "
                  f"finit {fin * 1000:+.0f} ms après l'ordre d'arrêt (estimation au 1er bloc : "
                  f"{brut * 1000:+.0f} ms ; son vidéo {len(vid) / TAUX:.2f} s, enregistrement "
                  f"{len(ref) / TAUX:.2f} s)")
    moy = sum(mesures) / len(mesures)
    ecart = max(mesures) - min(mesures)
    print(f"Retard moyen : {moy * 1000:+.0f} ms, écart entre essais : {ecart * 1000:.0f} ms")
    if images:
        print(f"Image calée par la coupe, comparée au son de la vidéo : moyenne "
              f"{sum(images) / len(images) * 1000:+.0f} ms, écart entre essais "
              f"{(max(images) - min(images)) * 1000:.0f} ms (proche de 0 et stable = méthode juste)")
    if residus:
        print(f"Calé sur VidCapActive : moyenne {sum(residus) / len(residus) * 1000:+.0f} ms, "
              f"écart entre essais : {(max(residus) - min(residus)) * 1000:.0f} ms")


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--calibrer", action="store_true")
    a = p.parse_args(argv)
    if a.calibrer:
        return _calibrer()
    import soundcard as sc
    defaut = sc.default_speaker().name
    for s in sc.all_speakers():
        print(f"{s.name}{'  (par défaut)' if s.name == defaut else ''}")


if __name__ == "__main__":
    main()
