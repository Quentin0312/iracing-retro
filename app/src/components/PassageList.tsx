// Mes passages dans un virage, du meilleur au pire : une ligne par passage, avec sa barre (plus elle est
// longue, plus j'y ai perdu de temps face à mon meilleur passage) et un bouton pour revoir la vidéo.
import type { ReactNode } from 'react';
import { formatGap } from '@/lib/format';
import { Icon } from './Icon';
import styles from './PassageList.module.css';

/** Temps perdu qui remplit la barre. Fixe : un seul tête-à-queue de plusieurs secondes écraserait toutes les autres. */
const FULL_BAR_S = 1;

export interface PassageRow {
  id: string;
  /** Où le retrouver (« mer. 16 déc., 21 h 40, tour 6 »). */
  label: string;
  /** Temps perdu face à mon meilleur passage, en secondes (0 pour le meilleur). */
  lost: number;
  /** Pas de vidéo sur le disque : le bouton n'apparaît pas. */
  onPlay?: () => void;
}

export function PassageList({ rows, label }: { rows: readonly PassageRow[]; label: string }): ReactNode {
  return (
    <ul className={styles.list} aria-label={label}>
      {rows.map((row, index) => (
        <li key={row.id} className={styles.row}>
          <span className={styles.where}>
            {row.label}
          </span>
          <span className={styles.track} aria-hidden="true">
            <span className={styles.bar} style={{ width: `${100 * Math.min(1, Math.max(0, row.lost / FULL_BAR_S))}%` }} />
          </span>
          <span className={styles.value} data-best={index === 0}>
            {index === 0 ? 'meilleur' : formatGap(row.lost)}
          </span>
          {row.onPlay ? (
            <button type="button" className={styles.play} onClick={row.onPlay} aria-label={`Voir la vidéo du passage : ${row.label}`}>
              <Icon name="play" size={14} />
            </button>
          ) : (
            <span className={styles.play} aria-hidden="true" />
          )}
        </li>
      ))}
    </ul>
  );
}
