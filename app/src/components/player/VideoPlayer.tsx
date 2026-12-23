// Lecteur vidéo de l'appli : l'image, son habillage et une rangée de commandes. La lecture elle-même est
// dans usePlayback ; ici, seulement l'affichage. Le lecteur donne à chaque instant le temps de session
// montré : la carte, la frise et les graphiques se calent dessus. Les vidéos sont brutes ; l'habillage
// (position, écarts, moment en cours) est dessiné par-dessus par la page (`overlay`).
import { useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { useFullscreen } from '@/lib/player/useFullscreen';
import { usePlayback, type VideoSeek } from '@/lib/player/usePlayback';
import { usePlayerKeys } from '@/lib/player/usePlayerKeys';
import { useVideoSound } from '@/lib/player/videoSound';
import type { VideoSegment } from '@/lib/player/playlist';
import { EmptyState } from '../EmptyState';
import type { TimelineItem } from '../MomentsTimeline';
import { MomentsStrip } from './MomentsStrip';
import { EmptyBar, PlayerBar } from './PlayerBar';
import type { VideoRate } from './PlayerMenus';
import styles from './VideoPlayer.module.css';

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

/** Saut des flèches du clavier, en secondes de vidéo. */
const KEY_STEP_S = 5;

export function VideoPlayer({ label, segments, seek = null, onTime, overlay, controls, empty, onPlayingChange, moments }: VideoPlayerProps) {
  const playerRef = useRef<HTMLDivElement | null>(null);
  const [rate, setRate] = useState<VideoRate>('1');
  const [sound, changeSound] = useVideoSound();
  const [showStrip, setShowStrip] = useState(readStripChoice);
  const toggleFullscreen = useFullscreen(playerRef);
  const { videoRef, videoProps, playing, position, duration, goToPosition, toggle, skip, stepFrame } = usePlayback({
    segments,
    sound,
    rate: Number(rate),
    seek,
    onTime,
    ...(onPlayingChange ? { onPlayingChange } : {}),
  });
  const hasVideo = segments.length > 0;
  usePlayerKeys(playerRef, hasVideo ? { toggle, back: () => skip(-KEY_STEP_S), forward: () => skip(KEY_STEP_S), frame: stepFrame } : null);

  // Le bandeau Mes moments se cale sur la barre de lecture : même début, même largeur.
  const frameRef = useRef<HTMLDivElement | null>(null);
  const seekRef = useRef<HTMLInputElement | null>(null);
  const [track, setTrack] = useState<{ left: number; width: number } | null>(null);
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
  }, [hasVideo]);

  if (!hasVideo) {
    return (
      <div className={styles.player}>
        <div className={styles.frame}>
          <div className={styles.empty}>
            <EmptyState title={empty} />
          </div>
        </div>
        {controls && <EmptyBar>{controls}</EmptyBar>}
      </div>
    );
  }

  const toggleStrip = () => {
    const next = !showStrip;
    setShowStrip(next);
    try {
      window.localStorage.setItem(STRIP_KEY, next ? 'shown' : 'hidden');
    } catch {
      // sans stockage, le choix vaut pour la séance
    }
  };
  const shownMoments = moments && moments.items.length > 0 ? moments : undefined;
  return (
    <div ref={playerRef} className={styles.player} data-video-player>
      <div ref={frameRef} className={styles.frame}>
        <video ref={videoRef} {...videoProps} className={styles.video} preload="metadata" playsInline aria-label={label} onClick={toggle} />
        {/* L'habillage remonte au-dessus du bandeau quand il est affiché. */}
        <div className={styles.layers}>
          <div className={styles.overlay}>{overlay}</div>
          {shownMoments && showStrip && (
            <MomentsStrip
              items={shownMoments.items}
              segments={segments}
              position={position}
              track={track}
              selected={shownMoments.selected ?? null}
              onSelect={shownMoments.onSelect}
              onPickPosition={(p) => goToPosition(p, true)}
              {...(shownMoments.groupLabel ? { groupLabel: shownMoments.groupLabel } : {})}
            />
          )}
        </div>
      </div>
      <PlayerBar
        seekRef={seekRef}
        segments={segments}
        playing={playing}
        position={position}
        duration={duration}
        onToggle={toggle}
        onStepFrame={stepFrame}
        onSeek={goToPosition}
        sound={sound}
        onSound={changeSound}
        rate={rate}
        onRate={setRate}
        onFullscreen={toggleFullscreen}
        controls={controls}
        {...(shownMoments ? { moments: { items: shownMoments.items, onSelect: shownMoments.onSelect, shown: showStrip, onShown: toggleStrip } } : {})}
      />
    </div>
  );
}
