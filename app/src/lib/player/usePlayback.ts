// Moteur de lecture commun à tous les lecteurs de l'appli, sans aucun affichage : il lit une liste de
// morceaux bout à bout comme une seule vidéo, saute d'un instant à l'autre, change de fichier au besoin,
// et donne à chaque image le temps de session montré. Un lecteur pose `videoRef` et `videoProps` sur son
// élément <video> et dessine ce qu'il veut autour ; le clavier (usePlayerKeys) et le plein écran
// (useFullscreen) sont à côté.
import { useCallback, useEffect, useRef, useState, type RefObject } from 'react';
import {
  locatePlaylist,
  neighbourFrame,
  playlistDuration,
  playlistTime,
  segmentFor,
  type VideoSegment,
} from './playlist';
import type { VideoSound } from './videoSound';

export interface VideoSeek {
  /** Instant à montrer, en secondes de session. */
  t: number;
  /** Change à chaque demande, même pour le même instant (deux clics sur le même moment). */
  key: number;
}

export interface PlaybackOptions {
  /** Les morceaux à lire. Une nouvelle liste garde l'instant montré : ne pas la recréer à chaque rendu. */
  segments: readonly VideoSegment[];
  sound: VideoSound;
  /** Vitesse de lecture ; 1 par défaut. */
  rate?: number;
  /** Demande d'aller à un instant (clic sur un moment) ; la lecture démarre. */
  seek?: VideoSeek | null;
  /**
   * Lecture commandée de l'extérieur, sans clic : `true` part du début de la liste, `false` s'arrête et y
   * revient. Absent : la vidéo attend, en pause, qu'on la lance.
   */
  autoPlay?: boolean;
  /** La liste recommence du début quand elle finit. */
  loop?: boolean;
  /** Se tait quand l'appli est réduite ou cachée, et reprend au retour. */
  pauseWhenHidden?: boolean;
  /** Pendant la lecture et après chaque saut, avec le temps de session montré. */
  onTime?: (t: number) => void;
  onPlayingChange?: (playing: boolean) => void;
  /** Le navigateur refuse le son tant qu'on n'a rien cliqué : avec cette fonction, la vidéo part muette et le dit. */
  onSoundRefused?: () => void;
}

export interface Playback {
  videoRef: RefObject<HTMLVideoElement | null>;
  /** À poser sur l'élément <video>, avec `videoRef`. */
  videoProps: {
    src: string | undefined;
    onLoadedMetadata: () => void;
    onPlay: () => void;
    onPause: () => void;
    onSeeked: () => void;
    onTimeUpdate: () => void;
    onEnded: () => void;
    onError: () => void;
  };
  playing: boolean;
  /** Temps de session montré ; `null` sans rien à lire. */
  now: number | null;
  /** Où en est la lecture dans la liste, et sa durée totale, en secondes. */
  position: number;
  duration: number;
  /** Va à un instant de session ; lecture ou pause ne changent pas, sauf si `play` le dit. */
  goTo: (t: number, play?: boolean) => void;
  /** Va à une position de la liste. */
  goToPosition: (position: number, play?: boolean) => void;
  toggle: () => void;
  /** Recule ou avance de quelques secondes de vidéo. */
  skip: (seconds: number) => void;
  /** Met en pause et montre l'image d'avant ou d'après, en passant au morceau voisin au besoin. */
  stepFrame: (direction: -1 | 1) => void;
}

/** Marge avant la fin d'un morceau : y sauter montre sa dernière image, pas le morceau suivant. */
const END_MARGIN_S = 0.05;

const inside = (segment: VideoSegment, t: number) => Math.min(Math.max(t, segment.from), segment.to - END_MARGIN_S);

export function usePlayback({
  segments,
  sound,
  rate = 1,
  seek = null,
  autoPlay,
  loop = false,
  pauseWhenHidden = false,
  onTime,
  onPlayingChange,
  onSoundRefused,
}: PlaybackOptions): Playback {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [wantedIndex, setIndex] = useState(0);
  // Une liste plus courte vient d'arriver : on reste sur un morceau qui existe, sans démonter la vidéo.
  const index = Math.max(0, Math.min(wantedIndex, segments.length - 1));
  const segment = segments[index];
  const [playing, setPlaying] = useState(autoPlay ?? false);
  const [now, setNow] = useState<number | null>(segments[0]?.from ?? null);
  const lastT = useRef<number | null>(segments[0]?.from ?? null);
  // Saut demandé, pas encore fait. Il se fait une fois le morceau affiché : tout de suite si son fichier
  // est déjà chargé (la prise unique : tous les passages dans un même fichier), sinon à son chargement.
  const pending = useRef<{ index: number; t: number; play: boolean } | null>(null);
  const [jump, setJump] = useState(0);

  // Les fonctions reçues, toujours les dernières : une page peut les recréer à chaque rendu.
  const callbacks = useRef({ onTime, onPlayingChange, onSoundRefused });
  useEffect(() => {
    callbacks.current = { onTime, onPlayingChange, onSoundRefused };
  });

  const report = useCallback((t: number) => {
    lastT.current = t;
    setNow(t);
    callbacks.current.onTime?.(t);
  }, []);

  /** Demande un saut dans un morceau ; `applyJump` le fait dès que possible. */
  const jumpTo = useCallback((target: number, t: number, play: boolean) => {
    pending.current = { index: target, t, play };
    setIndex(target);
    setJump((n) => n + 1);
  }, []);

  const start = (video: HTMLVideoElement) => {
    video.play().catch((error: unknown) => {
      const reason = error instanceof DOMException ? error.name : '';
      if (reason === 'NotAllowedError' && !video.muted && callbacks.current.onSoundRefused) {
        callbacks.current.onSoundRefused();
        video.muted = true;
        start(video);
        return;
      }
      // Interrompue par un saut (AbortError), la lecture reprend avec lui : ce n'est pas un arrêt.
      if (reason !== 'AbortError') setPlaying(false);
    });
  };

  /** Fait le saut demandé, si le fichier de son morceau est affiché et chargé. */
  const applyJump = () => {
    const video = videoRef.current;
    const target = pending.current;
    if (!video || !segment || !target || target.index !== index || video.readyState < HTMLMediaElement.HAVE_METADATA) return;
    pending.current = null;
    video.currentTime = Math.max(0, target.t - segment.videoStart);
    report(target.t);
    if (target.play) start(video);
    else video.pause();
    setPlaying(target.play);
  };

  const goTo = useCallback(
    (t: number, play?: boolean) => {
      const target = segmentFor(segments, t);
      const s = target === null ? undefined : segments[target];
      if (target === null || !s) return;
      const clamped = inside(s, t);
      jumpTo(target, clamped, play ?? pending.current?.play ?? playing);
      report(clamped);
    },
    [segments, playing, jumpTo, report],
  );

  /** Fin du morceau en cours : le suivant, le premier si la liste tourne en boucle, sinon l'arrêt. */
  const finishSegment = () => {
    const next = segments[index + 1] ? index + 1 : loop ? 0 : null;
    const s = next === null ? undefined : segments[next];
    if (next !== null && s) {
      jumpTo(next, s.from, true);
      report(s.from);
      return;
    }
    videoRef.current?.pause();
    if (segment) report(segment.to);
  };

  /** L'instant montré pendant la lecture, et le passage au morceau suivant. */
  const follow = () => {
    const video = videoRef.current;
    // Un saut en attente : la vidéo montre encore l'instant d'avant, on n'en tire rien.
    if (!video || !segment || video.paused || pending.current !== null) return;
    const t = segment.videoStart + video.currentTime;
    if (t >= segment.to) finishSegment();
    else report(t);
  };
  const latestFollow = useRef(follow);
  useEffect(() => {
    latestFollow.current = follow;
  });

  // Nouvelle liste : on reste au même instant de la course si possible, en pause. Lecture commandée : on
  // repart du début, en marche ou à l'arrêt.
  useEffect(() => {
    const t = autoPlay === undefined ? lastT.current : null;
    const target = t === null ? 0 : (segmentFor(segments, t) ?? 0);
    const s = segments[target];
    if (s) jumpTo(target, t === null ? s.from : inside(s, t), autoPlay ?? false);
    else {
      pending.current = null;
       
      setIndex(target);
    }
    setPlaying(autoPlay ?? false);
  }, [segments, autoPlay, jumpTo]);

  // Demande de saut venue de la page.
  const seekKey = seek?.key;
  useEffect(() => {
    // un ordre donné au lecteur (la vidéo est un objet extérieur à React), pas un état déduit d'un autre
     
    if (seek) goTo(seek.t, true);
    // seulement quand une nouvelle demande arrive
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seekKey]);

  // Le saut demandé, une fois le bon morceau affiché.
  useEffect(() => {
    applyJump();
    // seulement quand un nouveau saut est demandé
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jump]);

  // À chaque image pendant la lecture. `onTimeUpdate` prend le relais quand la fenêtre est couverte.
  useEffect(() => {
    if (!playing) return undefined;
    let frame = 0;
    const tick = () => {
      latestFollow.current();
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing]);

  // Vitesse et volume sont des réglages de l'élément vidéo, qui les oublie quand son fichier change.
  const src = segment?.src;
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    video.defaultPlaybackRate = rate;
    video.playbackRate = rate;
    video.volume = sound.volume;
    video.muted = sound.muted;
  }, [rate, sound.volume, sound.muted, src]);

  useEffect(() => {
    if (!pauseWhenHidden) return undefined;
    let resume = false;
    const onVisibility = () => {
      const video = videoRef.current;
      if (!video) return;
      if (document.hidden) {
        // Un fichier encore en chargement ne doit pas partir tout seul, avec le son, une fois l'appli réduite.
        resume = !video.paused || (pending.current?.play ?? false);
        if (pending.current) pending.current.play = false;
        video.pause();
      } else if (resume) {
        if (pending.current) pending.current.play = true;
        else void video.play().catch(() => undefined);
      }
    };
    document.addEventListener('visibilitychange', onVisibility);
    return () => document.removeEventListener('visibilitychange', onVisibility);
  }, [pauseWhenHidden]);

  const toggle = () => {
    const video = videoRef.current;
    if (!video || !segment) return;
    if (pending.current) {
      // Le fichier se charge encore : le saut en attente garde ce que je viens de demander.
      const play = !pending.current.play;
      pending.current.play = play;
      setPlaying(play);
      if (play) start(video);
      else video.pause();
      return;
    }
    if (!video.paused) {
      video.pause();
      return;
    }
    // À la fin du dernier morceau, la lecture reprend du début.
    const finished = index === segments.length - 1 && (lastT.current ?? 0) >= segment.to - 2 * END_MARGIN_S;
    if (finished) goTo(segments[0]?.from ?? 0, true);
    else start(video);
  };

  const goToPosition = (target: number, play?: boolean) => {
    const spot = locatePlaylist(segments, target);
    if (spot) goTo(spot.t, play);
  };

  // La position au plus juste : celle de l'affichage peut avoir une image de retard.
  const skip = (seconds: number) => goToPosition(playlistTime(segments, index, lastT.current ?? segment?.from ?? 0) + seconds);

  const stepFrame = (direction: -1 | 1) => {
    const video = videoRef.current;
    if (!video || !segment || pending.current) return;
    video.pause();
    setPlaying(false);
    const time = neighbourFrame(video.currentTime, direction);
    const t = segment.videoStart + time;
    if (t >= segment.from && t < segment.to) {
      video.currentTime = time;
      report(t);
      return;
    }
    const other = segments[index + direction];
    if (!other) return;
    const edge = direction === 1 ? other.from : other.to - END_MARGIN_S;
    jumpTo(index + direction, edge, false);
    report(edge);
  };

  return {
    videoRef,
    videoProps: {
      src,
      onLoadedMetadata: applyJump,
      onPlay: () => {
        setPlaying(true);
        onPlayingChange?.(true);
      },
      onPause: () => {
        setPlaying(false);
        onPlayingChange?.(false);
      },
      onSeeked: () => {
        const video = videoRef.current;
        if (video && segment && video.paused && pending.current === null) report(segment.videoStart + video.currentTime);
      },
      onTimeUpdate: follow,
      // Le fichier s'arrête avant la fin prévue du morceau : on enchaîne quand même.
      onEnded: () => {
        if (videoRef.current?.ended && pending.current === null) finishSegment();
      },
      // Fichier absent ou illisible : rien ne se lira, la commande redevient « Lecture ».
      onError: () => setPlaying(false),
    },
    playing,
    now,
    position: now === null ? 0 : playlistTime(segments, index, now),
    duration: playlistDuration(segments),
    goTo,
    goToPosition,
    toggle,
    skip,
    stepFrame,
  };
}
