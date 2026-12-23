// La rangée de commandes du lecteur : une seule ligne, sous la barre de lecture. Elle n'a aucun état : le
// lecteur lui dit où en est la lecture et reçoit chaque geste.
import { usePlayer, usePlayerTime, type PlayerStop } from '@/lib/player/playerContext';
import { adjacentMoment, elapsedInRanges, formatClock } from '@/lib/player/playlist';
import type { LayerChoice } from '@/lib/player/layerChoice';
import type { VideoSound } from '@/lib/player/videoSound';
import { SegmentedControl } from '../Controls';
import { Icon } from '../Icon';
import { LayersMenu, SpeedMenu, VolumeControl, type VideoRate } from './PlayerMenus';
import styles from './PlayerBar.module.css';

export interface PlayerBarProps {
  playing: boolean;
  /** Les moments où aller d'un clic, avant et après l'instant montré. */
  stops: readonly PlayerStop[];
  sound: VideoSound;
  onSound: (sound: VideoSound) => void;
  rate: VideoRate;
  onRate: (rate: VideoRate) => void;
  onFullscreen: () => void;
  /** Lire la course entière, ou seulement ses moments forts ; absent quand la vidéo n'en distingue pas. */
  highlights?: { on: boolean; onChange: (on: boolean) => void };
  /** Les calques que l'on peut montrer ou cacher. */
  layers: readonly { id: string; label: string }[];
  layerChoice: LayerChoice;
}

export function PlayerBar({ playing, stops, sound, onSound, rate, onRate, onFullscreen, highlights, layers, layerChoice }: PlayerBarProps) {
  const { segments, duration, only, controls, playMoment } = usePlayer();
  const { now, position } = usePlayerTime();
  // Avec les moments forts seuls, le temps est le leur : on voit que la vidéo est devenue courte.
  const [seen, total] = only ? [elapsedInRanges(only, now ?? 0), elapsedInRanges(only, Infinity)] : [position, duration];
  const frameStep = (direction: -1 | 1) => {
    const name = direction === -1 ? 'Image précédente' : 'Image suivante';
    return (
      <button type="button" className={`${styles.icon} ${styles.step}`} aria-label={name} title={`${name} (touche ${direction === -1 ? ',' : ';'})`} onClick={() => controls.stepFrame(direction)}>
        {direction === -1 ? '\u22121' : '+1'}
      </button>
    );
  };
  const momentStep = (direction: -1 | 1) => {
    if (stops.length === 0) return null;
    const stop = adjacentMoment(stops, segments, position, direction);
    const name = direction === -1 ? 'Moment précédent' : 'Moment suivant';
    return (
      <button
        type="button"
        className={styles.icon}
        disabled={stop === null}
        aria-label={name}
        title={stop ? `${name} : ${stop.label}` : name}
        onClick={() => stop && playMoment(stop)}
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
        <button type="button" className={styles.play} onClick={controls.toggle} aria-label={playing ? 'Pause' : 'Lecture'} title={playing ? 'Pause (Espace)' : 'Lecture (Espace)'}>
          <Icon name={playing ? 'pause' : 'play'} size={18} />
        </button>
        {frameStep(1)}
        {momentStep(1)}
      </div>
      <VolumeControl sound={sound} onSound={onSound} />
      <span className={styles.clock}>
        {formatClock(seen)} / {formatClock(total)}
      </span>
      <span className={styles.spacer} />
      {highlights && (
        <SegmentedControl
          label="À regarder"
          options={[
            { id: 'race', label: 'Course entière' },
            { id: 'highlights', label: 'Moments forts' },
          ]}
          value={highlights.on ? 'highlights' : 'race'}
          onChange={(choice) => highlights.onChange(choice === 'highlights')}
        />
      )}
      {layers.length > 0 && <LayersMenu layers={layers} choice={layerChoice} />}
      <SpeedMenu rate={rate} onRate={onRate} />
      <button type="button" className={styles.icon} onClick={onFullscreen} aria-label="Plein écran" title="Plein écran">
        <Icon name="fullscreen" size={20} />
      </button>
    </div>
  );
}
