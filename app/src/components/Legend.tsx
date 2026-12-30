// Légende d'une carte, d'une frise ou d'un tableau : un repère dessiné et quelques mots par entrée.
import type { ChartSign } from './Chart';
import { iconShape } from './Icon';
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
  /** Ligne verticale tiretée : une moyenne. */
  | 'dashed-line'
  /** Le numéro d'un virage dans son cercle, comme sur la carte. */
  | 'corner';
/** Sens de la couleur : gagné, perdu, neutre, discret, ou les deux couleurs de chrono (meilleur tour, meilleur secteur). */
export type LegendTone = 'gain' | 'loss' | 'incident' | 'neutral' | 'muted' | 'best-lap' | 'best-sector' | 'me' | 'band';

export interface LegendItem {
  label: string;
  marker: LegendMarker;
  tone: LegendTone;
}

/** L'épée et le bouclier posés à côté d'un point de Chart, creux ou pleins comme eux. */
export interface SignLegendItem {
  label: string;
  signs: readonly ChartSign[];
}

export function Legend({ items, label = 'Légende' }: { items: readonly (LegendItem | SignLegendItem)[]; label?: string }) {
  return (
    <ul className={styles.legend} aria-label={label}>
      {items.map((item) => (
        <li key={item.label}>
          {'signs' in item ? (
            <span className={styles.signs} aria-hidden="true">
              {item.signs.map(({ shape, hollow }) => (
                <svg key={shape} data-hollow={hollow ? '' : undefined} width="15" height="15" viewBox="0 0 24 24">
                  {iconShape(shape)}
                </svg>
              ))}
            </span>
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
