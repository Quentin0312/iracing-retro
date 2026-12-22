// Lecteur vidéo de l'appli. Il lit une suite de morceaux bout à bout (les clips du Résumé, ou les
// segments de la course entière) comme une seule vidéo, et donne à chaque instant le temps de
// session montré : la carte, la frise et les graphiques se calent dessus. Les vidéos sont brutes ;
// l'habillage (position, écarts, moment en cours) est dessiné par-dessus par la page (`overlay`).
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import {
  adjacentMoment,
  formatClock,
  locatePlaylist,
  neighbourFrame,
  playlistDuration,
  playlistTime,
  segmentFor,
  type VideoSegment,
} from '@/lib/race';
import { usePlayerKeys } from '@/lib/usePlayerKeys';
import { EmptyState } from './EmptyState';
import { Icon } from './Icon';
import { MomentsStrip } from './MomentsStrip';
import type { TimelineItem } from './MomentsTimeline';
import styles from './VideoPlayer.module.css';
import { SpeedMenu, VolumeControl, type VideoRate, type VideoSound } from './VideoTools';

export interface VideoSeek {
  /** Instant à montrer, en secondes de session. */
  t: number;
  /** Change à chaque demande, même pour le même instant (deux clics sur le même moment). */
  key: number;
}

export interface VideoPlayerProps {
  /** Nom de la vidéo pour les lecteurs d'écran (« Résumé de la course »). */
  label: string;
  segments: readonly VideoSegment[];
  /** Demande d'aller à un instant (clic sur un moment de la frise) ; la lecture démarre. */
  seek?: VideoSeek | null;
  /** Appelé pendant la lecture et après chaque saut, avec le temps de session montré. */
  onTime: (t: number) => void;
  /** Habillage dessiné sur l'image. */
  overlay?: ReactNode;
  /** À droite sous l'image : le choix de la vidéo. */
  controls?: ReactNode;
  /** Texte quand il n'y a rien à lire. */
  empty: string;
  /** Appelé quand la lecture démarre ou s'arrête. */
  onPlayingChange?: (playing: boolean) => void;
  /** Mes moments, en bandeau en bas de l'image ; un bouton l'affiche ou le cache. */
  moments?: VideoMoments;
}

/** Les moments du bandeau : les mêmes que ceux de la frise, et le même clic. */
export interface VideoMoments {
  items: readonly TimelineItem[];
  selected?: string | null;
  onSelect: (item: TimelineItem) => void;
  groupLabel?: (items: readonly TimelineItem[]) => string;
}

// Le choix d'afficher le bandeau est retenu d'une course et d'une séance à l'autre.
const STRIP_KEY = 'iretro.video.moments';
const readStripChoice = () => {
  try {
    return window.localStorage.getItem(STRIP_KEY) !== 'hidden';
  } catch {
    return true;
  }
};

// Le volume est retenu d'une course et d'une séance à l'autre ; la vitesse, elle, repart à x1.
const SOUND_KEY = 'iretro.video.sound';
const readSound = (): { volume: number; muted: boolean } => {
  try {
    const stored = JSON.parse(window.localStorage.getItem(SOUND_KEY) ?? 'null') as { volume?: unknown; muted?: unknown } | null;
    if (stored && typeof stored.volume === 'number' && stored.volume >= 0 && stored.volume <= 1) {
      return { volume: stored.volume, muted: stored.muted === true };
    }
  } catch {
    // réglage illisible : le son par défaut
  }
  return { volume: 1, muted: false };
};

/** Saut des flèches du clavier, en secondes de vidéo. */
const KEY_STEP_S = 5;

export function VideoPlayer({ label, segments, seek = null, onTime, overlay, controls, empty, onPlayingChange, moments }: VideoPlayerProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [rate, setRate] = useState<VideoRate>('1');
  const [sound, setSound] = useState(readSound);
  const playerRef = useRef<HTMLDivElement | null>(null);
  const [wantedIndex, setIndex] = useState(0);
  // Une liste plus courte vient d'arriver (Course entière) : on reste sur un morceau qui existe, sans démonter la vidéo.
  const index = Math.max(0, Math.min(wantedIndex, segments.length - 1));
  const [playing, setPlaying] = useState(false);
  const [now, setNow] = useState<number | null>(segments[0]?.from ?? null);
  const [showStrip, setShowStrip] = useState(readStripChoice);
  // Le bandeau Mes moments se cale sur la barre de lecture : même début, même largeur.
  const frameRef = useRef<HTMLDivElement | null>(null);
  const seekRef = useRef<HTMLInputElement | null>(null);
  const [track, setTrack] = useState<{ left: number; width: number } | null>(null);
  const hasSegment = segments.length > 0;
  useLayoutEffect(() => {
    const frame = frameRef.current;
    const bar = seekRef.current;
    if (!frame || !bar) return undefined;
    const measure = () => {
      const f = frame.getBoundingClientRect();
      const b = bar.getBoundingClientRect();
      setTrack({ left: b.left - f.left, width: b.width });
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(frame);
    observer.observe(bar);
    return () => observer.disconnect();
  }, [hasSegment]);
  // Saut demandé, pas encore fait. Il se fait une fois le morceau affiché : tout de suite si son fichier
  // est déjà chargé (la prise unique : tous les passages dans un même fichier), sinon à son chargement.
  const pending = useRef<{ index: number; t: number; play: boolean } | null>(null);
  const [jump, setJump] = useState(0);
  const lastT = useRef<number | null>(segments[0]?.from ?? null);
  const segment = segments[index];

  const report = useCallback(
    (t: number) => {
      lastT.current = t;
      setNow(t);
      onTime(t);
    },
    [onTime],
  );

  /** Demande un saut dans un morceau ; `applyJump` le fait dès que possible. */
  const jumpTo = useCallback((target: number, t: number, play: boolean) => {
    pending.current = { index: target, t, play };
    setIndex(target);
    setJump((n) => n + 1);
  }, []);

  /** Lance la lecture. Interrompue par un saut (AbortError), elle reprend avec lui : ce n'est pas un arrêt. */
  const startPlayback = (video: HTMLVideoElement) => {
    video.play().catch((error: unknown) => {
      if (!(error instanceof DOMException && error.name === 'AbortError')) setPlaying(false);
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
    if (target.play) startPlayback(video);
    else video.pause();
    setPlaying(target.play);
  };

  /** Va à l'instant t (secondes de session) : change de morceau si besoin. */
  const goTo = useCallback(
    (t: number, play: boolean) => {
      const target = segmentFor(segments, t);
      const s = target === null ? undefined : segments[target];
      if (target === null || !s) return;
      const clamped = Math.min(Math.max(t, s.from), s.to - 0.05);
      jumpTo(target, clamped, play);
      report(clamped);
    },
    [segments, jumpTo, report],
  );

  /** Fin du morceau en cours : le suivant, ou l'arrêt à la fin du dernier. */
  const finishSegment = useCallback(() => {
    const next = segments[index + 1];
    if (next) {
      jumpTo(index + 1, next.from, true);
      report(next.from);
      return;
    }
    videoRef.current?.pause();
    const s = segments[index];
    if (s) report(s.to);
  }, [segments, index, jumpTo, report]);

  // Nouvelle liste (Résumé ou Course entière) : on reste au même instant de la course si possible.
  useEffect(() => {
    const t = lastT.current;
    const target = t === null ? 0 : (segmentFor(segments, t) ?? 0);
    const s = segments[target];
    if (s) jumpTo(target, t === null ? s.from : Math.min(Math.max(t, s.from), s.to - 0.05), false);
    else {
      pending.current = null;
      setIndex(target);
    }
    setPlaying(false);
  }, [segments, jumpTo]);

  // Demande de saut venue de la page.
  const seekKey = seek?.key;
  useEffect(() => {
    // un ordre donné au lecteur (la vidéo est un objet extérieur à React), pas un état déduit d'un autre
    // eslint-disable-next-line react-hooks/set-state-in-effect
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

  // Pendant la lecture : le temps de session à chaque image, et le passage au morceau suivant.
  useEffect(() => {
    if (!playing) return undefined;
    let frame = 0;
    const tick = () => {
      const video = videoRef.current;
      const s = segments[index];
      // Un saut en attente : la vidéo montre encore l'instant d'avant, on n'en tire rien.
      if (video && s && !video.paused && pending.current === null) {
        const t = s.videoStart + video.currentTime;
        if (t >= s.to) finishSegment();
        else report(t);
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, index, segments, report, finishSegment]);

  const toggle = () => {
    const video = videoRef.current;
    if (!video || !segment) return;
    if (pending.current) {
      // Le fichier se charge encore : le saut en attente garde ce que je viens de demander.
      const play = !pending.current.play;
      pending.current.play = play;
      setPlaying(play);
      if (play) startPlayback(video);
      else video.pause();
      return;
    }
    if (video.paused) {
      // À la fin de la dernière partie, la lecture reprend du début.
      const last = segments.at(-1);
      if (index === segments.length - 1 && last && (lastT.current ?? 0) >= last.to - 0.1) goTo(segments[0]?.from ?? 0, true);
      else startPlayback(video);
    } else {
      video.pause();
    }
  };

  // Vitesse et volume sont des réglages de l'élément vidéo, qui les oublie quand son fichier change.
  const source = segment?.src;
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    video.defaultPlaybackRate = Number(rate);
    video.playbackRate = Number(rate);
    video.volume = sound.volume;
    video.muted = sound.muted;
  }, [rate, sound, source]);

  const changeSound = (next: VideoSound) => {
    setSound(next);
    try {
      window.localStorage.setItem(SOUND_KEY, JSON.stringify(next));
    } catch {
      // sans stockage, le réglage vaut pour la séance
    }
  };

  /** La position dans la liste, au plus juste : celle de l'affichage peut avoir une image de retard. */
  const currentPosition = () => playlistTime(segments, index, lastT.current ?? segment?.from ?? 0);

  /** Recule ou avance de quelques secondes de vidéo, sans changer lecture ou pause. */
  const skip = (seconds: number) => {
    const spot = locatePlaylist(segments, currentPosition() + seconds);
    if (spot) goTo(spot.t, pending.current?.play ?? playing);
  };

  /** En pause : l'image d'avant ou d'après, en passant au morceau voisin au besoin. */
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
    const edge = direction === 1 ? other.from : other.to - 0.05;
    jumpTo(index + direction, edge, false);
    report(edge);
  };

  usePlayerKeys(
    playerRef,
    segment ? { toggle, back: () => skip(-KEY_STEP_S), forward: () => skip(KEY_STEP_S), frame: stepFrame } : null,
  );

  if (!segment) {
    return (
      <div className={styles.player}>
        <div className={styles.frame}>
          <div className={styles.empty}>
            <EmptyState title={empty} />
          </div>
        </div>
        {controls && (
          <div className={styles.bar}>
            <div className={styles.spacer} />
            {controls}
          </div>
        )}
      </div>
    );
  }

  const duration = playlistDuration(segments);
  const position = now === null ? 0 : playlistTime(segments, index, now);
  // Plein écran : tout le lecteur (vidéo, habillage et commandes), pas la vidéo seule.
  const toggleStrip = () => {
    const next = !showStrip;
    setShowStrip(next);
    try {
      window.localStorage.setItem(STRIP_KEY, next ? 'shown' : 'hidden');
    } catch {
      // sans stockage, le choix vaut pour la séance
    }
  };
  const hasMoments = moments !== undefined && moments.items.length > 0;
  const frameStep = (direction: -1 | 1) => {
    const name = direction === -1 ? 'Image précédente' : 'Image suivante';
    return (
      <button type="button" className={`${styles.icon} ${styles.step}`} aria-label={name} title={`${name} (touche ${direction === -1 ? ',' : ';'})`} onClick={() => stepFrame(direction)}>
        {direction === -1 ? '\u22121' : '+1'}
      </button>
    );
  };
  const momentStep = (direction: -1 | 1) => {
    if (!hasMoments) return null;
    const item = adjacentMoment(moments.items, segments, position, direction);
    const name = direction === -1 ? 'Moment précédent' : 'Moment suivant';
    return (
      <button
        type="button"
        className={styles.icon}
        disabled={item === null}
        aria-label={name}
        title={item ? `${name} : ${item.label}` : name}
        onClick={() => item && moments.onSelect(item)}
      >
        <Icon name={direction === -1 ? 'previous' : 'next'} size={28} />
      </button>
    );
  };
  const toggleFullscreen = () => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void playerRef.current?.requestFullscreen();
  };
  return (
    <div ref={playerRef} className={styles.player} data-video-player>
      <div ref={frameRef} className={styles.frame}>
        <video
          ref={videoRef}
          className={styles.video}
          src={segment.src}
          preload="metadata"
          playsInline
          aria-label={label}
          onLoadedMetadata={applyJump}
          onPlay={() => {
            setPlaying(true);
            onPlayingChange?.(true);
          }}
          onPause={() => {
            setPlaying(false);
            onPlayingChange?.(false);
          }}
          onSeeked={() => {
            const video = videoRef.current;
            if (video && video.paused && pending.current === null) report(segment.videoStart + video.currentTime);
          }}
          // Le fichier s'arrête avant la fin prévue du morceau : on enchaîne quand même.
          onEnded={() => {
            if (videoRef.current?.ended && pending.current === null) finishSegment();
          }}
          onClick={toggle}
        />
        {/* L'habillage remonte au-dessus du bandeau quand il est affiché. */}
        <div className={styles.layers}>
          <div className={styles.overlay}>{overlay}</div>
          {hasMoments && showStrip && (
            <MomentsStrip
              items={moments.items}
              segments={segments}
              position={position}
              track={track}
              selected={moments.selected ?? null}
              onSelect={moments.onSelect}
              onPickPosition={(p) => {
                const spot = locatePlaylist(segments, p);
                if (spot) goTo(spot.t, true);
              }}
              {...(moments.groupLabel ? { groupLabel: moments.groupLabel } : {})}
            />
          )}
        </div>
      </div>
      <div className={styles.bar}>
        <div className={styles.transport}>
          {momentStep(-1)}
          {frameStep(-1)}
          <button type="button" className={styles.play} onClick={toggle} aria-label={playing ? 'Pause' : 'Lecture'} title={playing ? 'Pause (Espace)' : 'Lecture (Espace)'}>
            <Icon name={playing ? 'pause' : 'play'} size={18} />
          </button>
          {frameStep(1)}
          {momentStep(1)}
        </div>
        <VolumeControl sound={sound} onSound={changeSound} />
        <span className={styles.clock}>
          {formatClock(position)} / {formatClock(duration)}
        </span>
        <input
          ref={seekRef}
          className={styles.seek}
          type="range"
          min={0}
          max={Math.max(1, Math.round(duration))}
          step={1}
          value={Math.round(position)}
          aria-label="Avancer dans la vidéo"
          title="Flèches gauche et droite : reculer ou avancer de 5 s"
          aria-valuetext={`${formatClock(position)} sur ${formatClock(duration)}`}
          onChange={(event) => {
            const spot = locatePlaylist(segments, Number(event.target.value));
            if (spot) goTo(spot.t, pending.current?.play ?? playing);
          }}
        />
        {controls}
        <SpeedMenu rate={rate} onRate={setRate} />
        {hasMoments && (
          <button
            type="button"
            className={styles.icon}
            onClick={toggleStrip}
            aria-label="Mes moments sur la vidéo"
            aria-pressed={showStrip}
            title={showStrip ? 'Cacher Mes moments sur la vidéo' : 'Afficher Mes moments sur la vidéo'}
          >
            <Icon name="moments" size={20} />
          </button>
        )}
        <button type="button" className={styles.icon} onClick={toggleFullscreen} aria-label="Plein écran" title="Plein écran">
          <Icon name="fullscreen" size={20} />
        </button>
      </div>
    </div>
  );
}

/** Une ligne du classement autour de moi : place, nom, écart au chrono (vide pour moi). */
export interface OverlayRow {
  position: string;
  name: string;
  gap?: string;
}

export interface VideoOverlayProps {
  /** En haut à gauche, comme à la télé : la voiture devant, moi, la voiture derrière. */
  ahead?: OverlayRow | null;
  me?: OverlayRow | null;
  behind?: OverlayRow | null;
  /** En haut à droite : le tour (« Tour 7 / 15 »). */
  lap?: { value: string; total?: string } | null;
  /** En bas à gauche : le moment en cours. */
  moment?: string | null;
}

/** Habillage de la vidéo, dessiné par l'appli (les vidéos restent sans overlay incrusté). */
export function VideoOverlay({ ahead, me, behind, lap, moment }: VideoOverlayProps) {
  const rows = [
    ahead ? { ...ahead, kind: 'other' } : null,
    me ? { ...me, kind: 'me' } : null,
    behind ? { ...behind, kind: 'other' } : null,
  ].filter((row) => row !== null);
  // Quand ma place change, les lignes coulissent (vers le bas si je gagne une place, vers le haut
  // si j'en perds) au lieu de sauter d'un coup. `turn` relance l'animation à chaque changement.
  const place = me ? Number.parseInt(me.position.replace(/\D/g, ''), 10) : Number.NaN;
  const previous = useRef(place);
  const [slide, setSlide] = useState<{ dir: 'up' | 'down'; turn: number } | null>(null);
  useEffect(() => {
    const before = previous.current;
    previous.current = place;
    if (Number.isNaN(before) || Number.isNaN(place) || before === place) return;
    setSlide((s) => ({ dir: place < before ? 'down' : 'up', turn: (s?.turn ?? 0) + 1 }));
  }, [place]);
  return (
    <>
      {rows.length > 0 && (
        <div key={slide?.turn ?? 0} className={`${styles.panel} ${styles.tower}`} data-slide={slide?.dir}>
          {rows.map((row) => (
            <div key={`${row.position}-${row.name}`} className={styles.towerRow} data-me={row.kind === 'me'}>
              <span className={styles.towerPos}>{row.position}</span>
              <span className={styles.towerName}>{row.name}</span>
              <span className={styles.towerGap}>{row.gap ?? ''}</span>
            </div>
          ))}
        </div>
      )}
      {lap && (
        <div className={`${styles.panel} ${styles.topRight}`}>
          <span className={styles.strong}>{lap.value}</span>
          {lap.total && <span className={styles.small}>{`\u00a0/ ${lap.total}`}</span>}
        </div>
      )}
      {moment && <div className={`${styles.panel} ${styles.bottomLeft}`}>{moment}</div>}
    </>
  );
}
