// Deuxième ligne de commandes du lecteur : moment précédent et suivant, image par image, vitesse, volume.
import { SegmentedControl } from './Controls';
import { Icon } from './Icon';
import type { TimelineItem } from './MomentsTimeline';
import styles from './VideoPlayer.module.css';

const RATES = [
  { id: '0.5', label: 'x0,5' },
  { id: '1', label: 'x1' },
  { id: '2', label: 'x2' },
  { id: '4', label: 'x4' },
] as const;

export type VideoRate = (typeof RATES)[number]['id'];

export interface VideoToolsProps {
  /** Les moments voisins de l'instant montré ; `null` : la vidéo n'a pas de moments. */
  moments: { previous: TimelineItem | null; next: TimelineItem | null; onSelect: (item: TimelineItem) => void } | null;
  /** Met en pause au besoin, puis avance ou recule d'une image. */
  onStep: (direction: -1 | 1) => void;
  rate: VideoRate;
  onRate: (rate: VideoRate) => void;
  sound: { volume: number; muted: boolean };
  onSound: (sound: { volume: number; muted: boolean }) => void;
}

export function VideoTools({ moments, onStep, rate, onRate, sound, onSound }: VideoToolsProps) {
  const silent = sound.muted || sound.volume === 0;
  const momentButton = (direction: 'previous' | 'next') => {
    const item = moments?.[direction] ?? null;
    const name = direction === 'previous' ? 'Moment précédent' : 'Moment suivant';
    return (
      <button
        type="button"
        className={styles.tool}
        disabled={item === null}
        aria-label={name}
        title={item ? `${name} : ${item.label}` : name}
        onClick={() => item && moments?.onSelect(item)}
      >
        <Icon name={direction} size={16} />
      </button>
    );
  };
  const frameButton = (direction: -1 | 1) => {
    const name = direction === -1 ? 'Image précédente' : 'Image suivante';
    return (
      <button type="button" className={styles.tool} aria-label={name} title={name} onClick={() => onStep(direction)}>
        {direction === -1 ? '\u22121' : '+1'}
      </button>
    );
  };
  return (
    <div className={styles.tools}>
      {moments && (
        <div className={styles.stepper}>
          {momentButton('previous')}
          <span aria-hidden="true">Moment</span>
          {momentButton('next')}
        </div>
      )}
      <div className={styles.stepper}>
        {frameButton(-1)}
        <span aria-hidden="true">Image</span>
        {frameButton(1)}
      </div>
      <div className={styles.settings}>
        <SegmentedControl label="Vitesse de lecture" options={RATES} value={rate} onChange={onRate} />
        <div className={styles.group}>
          <button
            type="button"
            className={styles.tool}
            aria-label="Couper le son de la vidéo"
            aria-pressed={silent}
            title={silent ? 'Remettre le son' : 'Couper le son'}
            onClick={() => onSound(silent ? { volume: sound.volume || 1, muted: false } : { ...sound, muted: true })}
          >
            <Icon name={silent ? 'muted' : 'volume'} size={18} />
          </button>
          <input
            type="range"
            className={styles.volume}
            min={0}
            max={100}
            step={5}
            value={silent ? 0 : Math.round(sound.volume * 100)}
            aria-label="Volume"
            aria-valuetext={`${silent ? 0 : Math.round(sound.volume * 100)} %`}
            data-own-arrows
            onChange={(event) => {
              const volume = Number(event.target.value) / 100;
              onSound({ volume, muted: volume === 0 });
            }}
          />
        </div>
      </div>
    </div>
  );
}
