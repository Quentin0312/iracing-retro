import type { ReactNode } from 'react';
import type { Tone } from '@/design/tones';
import { formatGap, formatPosition, gapTone, gapToneFrom } from '@/lib/format';
import { Icon } from './Icon';
import { InfoTip } from './InfoTip';
import styles from './Stat.module.css';

export interface StatProps {
  /** Ce que le chiffre mesure et par rapport à quoi (« Écart au meilleur tour de la course »). */
  label: string;
  info?: string;
  /** La valeur, déjà mise en forme par lib/format. Un écart de temps s'écrit avec formatGap et prend `tone={gapTone(…)}`. */
  value: string;
  /** Une précision sous la valeur (« −0,12 s depuis novembre »). */
  detail?: ReactNode;
  /** Couleur de la valeur : seulement si elle dit un temps gagné ou perdu. */
  tone?: Tone;
  size?: 'md' | 'lg';
}

/** Chiffre clé : un libellé explicite, une valeur, au plus une précision. */
export function Stat({ label, info, value, detail, tone = 'neutral', size = 'md' }: StatProps) {
  return (
    <div className={styles.stat}>
      <div className={styles.label}>
        {label}
        {info && <InfoTip text={info} />}
      </div>
      <div className={styles.value} data-tone={tone} data-size={size}>
        {value}
      </div>
      {detail && <div className={styles.detail}>{detail}</div>}
    </div>
  );
}

/** Rangée de chiffres clés courts (l'en-tête d'une course : départ, arrivée, tours…), qui passe à la ligne si la place manque. */
export function StatRow({ children }: { children: ReactNode }) {
  return <div className={styles.row}>{children}</div>;
}

export interface GapTextProps {
  /** Écart en secondes : positif = temps perdu, négatif = temps gagné. */
  seconds: number | null | undefined;
  digits?: number;
  /** En dessous, l'écart ne compte pas : gris. */
  from?: number;
}

/** Écart de temps signé et coloré selon son sens (« +0,37 s » en rouge, « −0,20 s » en vert). */
export function GapText({ seconds, digits = 2, from }: GapTextProps) {
  return (
    <span className={styles.gap} data-tone={from === undefined ? gapTone(seconds, digits) : gapToneFrom(seconds, from)}>
      {formatGap(seconds, digits)}
    </span>
  );
}

export interface PositionChangeProps {
  start: number | null | undefined;
  finish: number | null | undefined;
  /** Nombre de partants, écrit après l'arrivée (« / 12 »). */
  of?: number;
}

/** Position de départ puis d'arrivée (« P8 puis P5 », avec une flèche dessinée entre les deux). */
export function PositionChange({ start, finish, of }: PositionChangeProps) {
  // L'arrivée en vert si j'ai gagné des places, en rouge si j'en ai perdu (maquette validée).
  const tone: Tone = start == null || finish == null || start === finish ? 'neutral' : finish < start ? 'gain' : 'loss';
  return (
    <span className={styles.positions} role="img" aria-label={`Départ ${formatPosition(start)}, arrivée ${formatPosition(finish)}${of !== undefined ? ` sur ${of}` : ''}`}>
      {formatPosition(start)}
      <span className={styles.positionArrow}>
        <Icon name="arrow-right" size={13} />
      </span>
      <span className={styles.gap} data-tone={tone}>
        {formatPosition(finish)}
      </span>
      {of !== undefined && <span className={styles.starters}>/{of}</span>}
    </span>
  );
}
