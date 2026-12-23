// Commandes repliées de la barre du lecteur, comme sur les lecteurs courants : le volume s'affiche au survol
// de son icône ; la vitesse et ce qui s'affiche sur la vidéo se choisissent dans un panneau qui s'ouvre au clic.
import type { LayerChoice } from '@/lib/player/layerChoice';
import { isSilent, toggledSound, type VideoSound } from '@/lib/player/videoSound';
import { Checkbox } from '../Controls';
import { Icon } from '../Icon';
import { Flyout } from './Flyout';
import styles from './PlayerBar.module.css';

const RATES = [
  { id: '0.5', label: 'x0,5' },
  { id: '1', label: 'x1' },
  { id: '2', label: 'x2' },
  { id: '4', label: 'x4' },
] as const;

export type VideoRate = (typeof RATES)[number]['id'];

export function VolumeControl({ sound, onSound }: { sound: VideoSound; onSound: (sound: VideoSound) => void }) {
  const silent = isSilent(sound);
  const percent = silent ? 0 : Math.round(sound.volume * 100);
  return (
    <div className={styles.flyout}>
      <button
        type="button"
        className={styles.icon}
        aria-label="Couper le son de la vidéo"
        aria-pressed={silent}
        onClick={() => onSound(toggledSound(sound))}
      >
        <Icon name={silent ? 'muted' : 'volume'} size={20} />
      </button>
      <div className={`${styles.popup} ${styles.onHover}`}>
        <div className={styles.sheet}>
          <input
            type="range"
            className={styles.volume}
            min={0}
            max={100}
            step={5}
            value={percent}
            aria-label="Volume"
            aria-valuetext={`${percent} %`}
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

/** Vitesse de lecture : le bouton montre celle qui est choisie. */
export function SpeedMenu({ rate, onRate }: { rate: VideoRate; onRate: (rate: VideoRate) => void }) {
  const current = RATES.find((r) => r.id === rate)?.label ?? '';
  return (
    <Flyout label="Vitesse de lecture" buttonLabel={`Vitesse de lecture : ${current}`} button={current} closeOnChoice>
      {RATES.map(({ id, label }) => (
        <button key={id} type="button" className={styles.choice} aria-pressed={id === rate} onClick={() => onRate(id)}>
          {label}
        </button>
      ))}
    </Flyout>
  );
}

/** Ce qui est affiché sur la vidéo : une case par calque. Le menu reste ouvert, pour en changer plusieurs. */
export function LayersMenu({ layers, choice }: { layers: readonly { id: string; label: string }[]; choice: LayerChoice }) {
  return (
    <Flyout label="Affichage sur la vidéo" button={<Icon name="layers" size={20} />}>
      {layers.map(({ id, label }) => (
        <Checkbox key={id} label={label} checked={choice.shown(id)} onChange={() => choice.toggle(id)} />
      ))}
    </Flyout>
  );
}
