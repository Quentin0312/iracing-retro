// Légende d'une carte, d'une frise ou d'un tableau : un repère dessiné et quelques mots par entrée.
import styles from './Legend.module.css';

/** Forme du repère : la même que dans la carte, la frise ou le tableau qu'il explique. */
export type LegendMarker =
  | 'up'
  | 'down'
  | 'diamond'
  | 'square'
  | 'circle'
  | 'dot'
  | 'bar'
  | 'line'
  /** Les bandes de contexte d'une courbe de Chart : pleine au-dessus, perlée au-dessous. */
  | 'band-above'
  | 'band-below'
  /** Carré creux : attaque ou défense probable. */
  | 'hollow-square'
  /** Ligne verticale tiretée : une moyenne. */
  | 'dashed-line'
  /** Le numéro d'un virage dans son cercle, comme sur la carte. */
  | 'corner';
/** Sens de la couleur : gagné, perdu, neutre, discret, ou les deux couleurs de chrono (meilleur tour, meilleur secteur). */
export type LegendTone = 'gain' | 'loss' | 'incident' | 'neutral' | 'muted' | 'best-lap' | 'best-sector' | 'me' | 'band' | 'winner';

export interface LegendItem {
  label: string;
  marker: LegendMarker;
  tone: LegendTone;
}

export function Legend({ items, label = 'Légende' }: { items: readonly LegendItem[]; label?: string }) {
  return (
    <ul className={styles.legend} aria-label={label}>
      {items.map((item) => (
        <li key={item.label}>
          {item.marker === 'band-above' || item.marker === 'band-below' ? (
            <svg className={styles.band} data-tone={item.tone} width="24" height="14" viewBox="0 0 24 14" aria-hidden="true">
              <line className={styles.bandLine} x1="3" x2="21" y1={item.marker === 'band-above' ? 10 : 4} y2={item.marker === 'band-above' ? 10 : 4} />
              <line
                className={item.marker === 'band-above' ? styles.bandAbove : styles.bandBelow}
                x1="3"
                x2="21"
                y1={item.marker === 'band-above' ? 3 : 11}
                y2={item.marker === 'band-above' ? 3 : 11}
              />
            </svg>
          ) : (
            <span className={styles.marker} data-marker={item.marker} data-tone={item.tone} aria-hidden="true">
              {item.marker === 'corner' && '1'}
            </span>
          )}
          {item.label}
        </li>
      ))}
    </ul>
  );
}
