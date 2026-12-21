// Contenus de cellule du tableau des tours : un chrono mis en valeur, des places gagnées ou perdues.
import { formatPlaces } from '@/lib/race';
import styles from './RaceCells.module.css';

export interface LapTimeTextProps {
  /** Déjà écrit par lib/format (formatLapTime, formatNumber). */
  value: string;
  /** Couleurs de chrono, comme dans iRacing : violet = mon meilleur tour, bleu = mon meilleur secteur. */
  highlight?: 'best-lap' | 'best-sector' | undefined;
}

/** Un chrono dans un tableau, en chasse fixe, coloré s'il est mon meilleur tour ou secteur. */
export function LapTimeText({ value, highlight }: LapTimeTextProps) {
  return (
    <span className={styles.time} data-highlight={highlight}>
      {value}
    </span>
  );
}

/** Places gagnées (« +1 », en vert) ou perdues (« −2 », en rouge) ; rien si aucune. */
export function PlacesText({ places }: { places: number | null | undefined }) {
  const text = formatPlaces(places);
  if (!text) return null;
  const gained = (places ?? 0) > 0;
  return (
    <span className={styles.places} data-tone={gained ? 'gain' : 'loss'} aria-label={`${Math.abs(places ?? 0)} ${Math.abs(places ?? 0) > 1 ? 'places' : 'place'} ${gained ? 'gagnée' : 'perdue'}${Math.abs(places ?? 0) > 1 ? 's' : ''}`}>
      {text}
    </span>
  );
}
