// Les faits d'un moment de « Mes moments » : contre qui, la place gagnée, où, et le petit plus. Une icône et
// une valeur ; la phrase entière est au survol.
import type { Tone } from '@/design/tones';
import type { MomentKind } from '@/lib/race';
import { Icon, type IconName } from './Icon';
import { PositionChange } from './Stat';
import styles from './MomentFacts.module.css';

export interface MomentFacts {
  kind: MomentKind;
  /** Contre qui, ou « Départ ». */
  name: string;
  /** Places avant et après, ou une seule place déjà écrite (« P4 » à l'arrivée). */
  places: { before: number; after: number } | string | null;
  /** Nom du virage, ou son numéro seul (« 4 »). */
  corner: string | null;
  /** Le petit plus, seulement si l'action sort du lot. */
  highlight: { icon: IconName | null; text: string | null; sentence: string; tone?: Tone } | null;
}

export function Places({ places }: Pick<MomentFacts, 'places'>) {
  if (places === null) return null;
  return typeof places === 'string' ? <span>{places}</span> : <PositionChange start={places.before} finish={places.after} />;
}

export function Highlight({ highlight, iconSize = 16 }: { highlight: NonNullable<MomentFacts['highlight']>; iconSize?: number }) {
  return (
    <span className={styles.highlight} data-tone={highlight.tone ?? 'neutral'} title={highlight.sentence} role="img" aria-label={highlight.sentence}>
      {highlight.icon && <Icon name={highlight.icon} size={iconSize} />}
      {highlight.text}
    </span>
  );
}
