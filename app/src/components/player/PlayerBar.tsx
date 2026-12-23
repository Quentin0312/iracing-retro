// La rangée de commandes du lecteur : une seule ligne, sous l'image. Elle n'a aucun état : le lecteur lui
// dit où en est la lecture et reçoit chaque geste.
import type { ReactNode, RefObject } from 'react';
import { adjacentMoment, formatClock, type VideoSegment } from '@/lib/player/playlist';
import type { VideoSound } from '@/lib/player/videoSound';
import { Icon } from '../Icon';
import type { TimelineItem } from '../MomentsTimeline';
import { SpeedMenu, VolumeControl, type VideoRate } from './PlayerMenus';
import styles from './PlayerBar.module.css';

export interface PlayerBarProps {
  /** La barre de lecture, à laquelle le lecteur aligne ce qu'il dessine sur l'image. */
  seekRef: RefObject<HTMLInputElement | null>;
  segments: readonly VideoSegment[];
  playing: boolean;
  position: number;
  duration: number;
  onToggle: () => void;
  onStepFrame: (direction: -1 | 1) => void;
  onSeek: (position: number) => void;
  sound: VideoSound;
  onSound: (sound: VideoSound) => void;
  rate: VideoRate;
  onRate: (rate: VideoRate) => void;
  onFullscreen: () => void;
  /** Avant la vitesse : le choix de la vidéo. */
  controls?: ReactNode;
  /** Mes moments : le précédent, le suivant, et le bouton qui affiche ou cache leur bandeau. */
  moments?: {
    items: readonly TimelineItem[];
    onSelect: (item: TimelineItem) => void;
    shown: boolean;
    onShown: () => void;
  };
}

export function PlayerBar({
  seekRef,
  segments,
  playing,
  position,
  duration,
  onToggle,
  onStepFrame,
  onSeek,
  sound,
  onSound,
  rate,
  onRate,
  onFullscreen,
  controls,
  moments,
}: PlayerBarProps) {
  const frameStep = (direction: -1 | 1) => {
    const name = direction === -1 ? 'Image précédente' : 'Image suivante';
    return (
      <button type="button" className={`${styles.icon} ${styles.step}`} aria-label={name} title={`${name} (touche ${direction === -1 ? ',' : ';'})`} onClick={() => onStepFrame(direction)}>
        {direction === -1 ? '\u22121' : '+1'}
      </button>
    );
  };
  const momentStep = (direction: -1 | 1) => {
    if (!moments) return null;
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
  return (
    <div className={styles.bar}>
      <div className={styles.transport}>
        {momentStep(-1)}
        {frameStep(-1)}
        <button type="button" className={styles.play} onClick={onToggle} aria-label={playing ? 'Pause' : 'Lecture'} title={playing ? 'Pause (Espace)' : 'Lecture (Espace)'}>
          <Icon name={playing ? 'pause' : 'play'} size={18} />
        </button>
        {frameStep(1)}
        {momentStep(1)}
      </div>
      <VolumeControl sound={sound} onSound={onSound} />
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
        onChange={(event) => onSeek(Number(event.target.value))}
      />
      {controls}
      <SpeedMenu rate={rate} onRate={onRate} />
      {moments && (
        <button
          type="button"
          className={styles.icon}
          onClick={moments.onShown}
          aria-label="Mes moments sur la vidéo"
          aria-pressed={moments.shown}
          title={moments.shown ? 'Cacher Mes moments sur la vidéo' : 'Afficher Mes moments sur la vidéo'}
        >
          <Icon name="moments" size={20} />
        </button>
      )}
      <button type="button" className={styles.icon} onClick={onFullscreen} aria-label="Plein écran" title="Plein écran">
        <Icon name="fullscreen" size={20} />
      </button>
    </div>
  );
}

/** Sans rien à lire, il ne reste que le choix de la vidéo, à droite. */
export function EmptyBar({ children }: { children: ReactNode }) {
  return (
    <div className={styles.bar}>
      <div className={styles.spacer} />
      {children}
    </div>
  );
}
