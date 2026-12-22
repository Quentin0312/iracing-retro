// Commandes repliées de la barre du lecteur, comme sur les lecteurs courants : le volume s'affiche au
// survol de son icône, la vitesse et la vidéo se choisissent dans une liste qui s'ouvre au clic.
import { useEffect, useRef, useState } from 'react';
import { Icon } from './Icon';
import styles from './VideoPlayer.module.css';

const RATES = [
  { id: '0.5', label: 'x0,5' },
  { id: '1', label: 'x1' },
  { id: '2', label: 'x2' },
  { id: '4', label: 'x4' },
] as const;

export type VideoRate = (typeof RATES)[number]['id'];

export interface VideoSound {
  volume: number;
  muted: boolean;
}

export function VolumeControl({ sound, onSound }: { sound: VideoSound; onSound: (sound: VideoSound) => void }) {
  const silent = sound.muted || sound.volume === 0;
  const percent = silent ? 0 : Math.round(sound.volume * 100);
  return (
    <div className={styles.flyout}>
      <button
        type="button"
        className={styles.icon}
        aria-label="Couper le son de la vidéo"
        aria-pressed={silent}
        onClick={() => onSound(silent ? { volume: sound.volume || 1, muted: false } : { ...sound, muted: true })}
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

export interface VideoMenuProps<Value extends string> {
  /** Ce que l'on choisit (« Vitesse de lecture ») : lu par les lecteurs d'écran et au survol. */
  label: string;
  options: readonly { id: Value; label: string }[];
  value: Value;
  onChange: (value: Value) => void;
}

/** Choix replié de la barre du lecteur : un bouton qui montre la valeur, la liste s'ouvre au clic. */
export function VideoMenu<Value extends string>({ label, options, value, onChange }: VideoMenuProps<Value>) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const current = options.find((o) => o.id === value)?.label ?? '';
  const close = () => {
    setOpen(false);
    ref.current?.querySelector('button')?.focus();
  };
  useEffect(() => {
    if (!open) return undefined;
    const outside = (event: Event) => {
      if (!ref.current?.contains(event.target as Node)) setOpen(false);
    };
    // En capture : Échap ferme la liste avant de fermer la fenêtre vidéo ou de quitter la page.
    const escape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      event.preventDefault();
      setOpen(false);
      ref.current?.querySelector('button')?.focus();
    };
    document.addEventListener('pointerdown', outside, true);
    document.addEventListener('focusin', outside);
    document.addEventListener('keydown', escape, true);
    return () => {
      document.removeEventListener('pointerdown', outside, true);
      document.removeEventListener('focusin', outside);
      document.removeEventListener('keydown', escape, true);
    };
  }, [open]);
  return (
    <div ref={ref} className={styles.flyout}>
      <button
        type="button"
        className={`${styles.icon} ${styles.value}`}
        aria-label={`${label} : ${current}`}
        aria-expanded={open}
        title={label}
        onClick={() => setOpen((o) => !o)}
      >
        {current}
      </button>
      {open && (
        <div className={styles.popup}>
          <div className={`${styles.sheet} ${styles.menu}`} role="group" aria-label={label}>
            {options.map((option) => (
              <button
                key={option.id}
                type="button"
                className={styles.choice}
                aria-pressed={option.id === value}
                onClick={() => {
                  onChange(option.id);
                  close();
                }}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export function SpeedMenu({ rate, onRate }: { rate: VideoRate; onRate: (rate: VideoRate) => void }) {
  return <VideoMenu label="Vitesse de lecture" options={RATES} value={rate} onChange={onRate} />;
}
