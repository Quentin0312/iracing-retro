// Contenus de cellule du tableau des tours : un chrono mis en valeur, des places gagnées ou perdues.
import { formatPlaces, type MomentKind } from '@/lib/race';
import { MomentShape } from './MomentShape';
import styles from './RaceCells.module.css';

export interface LapTimeTextProps {
  /** Déjà écrit par lib/format (formatLapTime, formatNumber). */
  value: string;
  /** Couleurs de chrono, comme dans iRacing : violet = mon meilleur tour, bleu = mon meilleur secteur. */
  highlight?: 'best-lap' | 'best-sector' | undefined;
  /** Pourquoi le tour n'est pas propre (« sortie de piste »), lu au survol du point rouge, celui de la régularité. */
  notClean?: string | undefined;
  /** Le temps ne compte pas pour mes meilleurs (tour pas propre, départ, stand) : en gris, même s'il est plus rapide. */
  muted?: boolean;
}

/** Un chrono dans un tableau, en chasse fixe, coloré s'il est mon meilleur tour ou secteur, marqué s'il ne compte pas. */
export function LapTimeText({ value, highlight, notClean, muted = false }: LapTimeTextProps) {
  return (
    <span className={styles.time} data-highlight={highlight} data-muted={muted || undefined}>
      {notClean && <span className={styles.notClean} role="img" aria-label={`Pas propre : ${notClean}`} title={`Pas propre : ${notClean}`} />}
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

/** Mes moments d'un tour, en formes ; le détail au survol. `note` : ce qui n'a pas de forme (« Stand »). */
export function MomentMarks({ moments, note }: { moments: readonly { id: string; kind: MomentKind; label: string }[]; note?: string | undefined }) {
  return (
    <span className={styles.marks}>
      {moments.map((m) => (
        <span key={m.id} role="img" aria-label={m.label} title={m.label}>
          <MomentShape kind={m.kind} />
        </span>
      ))}
      {note}
    </span>
  );
}
