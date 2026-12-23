// Mes passages dans un virage, du meilleur au pire : une ligne par passage, avec sa barre (plus elle est
// longue, plus j'y ai perdu de temps face à mon meilleur passage) et un bouton pour revoir la vidéo. Dans le
// lecteur, sans les barres : la liste y laisse voir l'image.
import { useCallback, type ReactNode } from 'react';
import { formatGap } from '@/lib/format';
import { Icon } from './Icon';
import styles from './PassageList.module.css';

export interface PassageRow {
  id: string;
  /** Où le retrouver (« mer. 16 déc., 21 h 40, tour 6 »). */
  label: string;
  /** Temps perdu face à mon meilleur passage, en secondes (0 pour le meilleur). */
  lost: number;
  /** Pas de vidéo sur le disque : le bouton n'apparaît pas. */
  onPlay?: () => void;
  /** Le passage dont la vidéo est ouverte : sa ligne ressort. */
  selected?: boolean;
}

export function PassageList({ rows, label, bars = true }: { rows: readonly PassageRow[]; label: string; bars?: boolean }): ReactNode {
  // Dans le lecteur, la ligne du passage ouvert est visible d'emblée, même loin dans la liste
  // (à l'image suivante : la fenêtre du lecteur s'ouvre juste après le premier rendu).
  const showSelected = useCallback((row: HTMLLIElement | null) => {
    requestAnimationFrame(() => row?.scrollIntoView({ block: 'nearest' }));
  }, []);
  const worst = Math.max(...rows.map((row) => row.lost), 0.001);
  return (
    <ul className={styles.list} aria-label={label} data-bars={bars}>
      {rows.map((row, index) => (
        <li key={row.id} className={styles.row} aria-current={row.selected} {...(row.selected ? { ref: showSelected } : {})}>
          <span className={styles.where}>
            {row.label}
          </span>
          {bars && (
            <span className={styles.track} aria-hidden="true">
              <span className={styles.bar} style={{ width: `${Math.max(3, (100 * row.lost) / worst)}%` }} />
            </span>
          )}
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
