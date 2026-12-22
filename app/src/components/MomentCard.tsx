// Un moment de « Mes moments », en carte de la grille : une image de l'action, puis contre qui, la place
// gagnée et où. L'action se dit par sa marque, la même que dans la frise, et le petit plus par une icône et
// une valeur : la phrase entière est au survol. En grand, une action à la fois : MomentsFeed.
import type { ReactNode } from 'react';
import type { Tone } from '@/design/tones';
import type { MomentKind } from '@/lib/race';
import { StarToggle } from './Controls';
import { Icon, type IconName } from './Icon';
import { MomentShape } from './MomentShape';
import { PositionChange } from './Stat';
import { VideoThumb } from './VideoThumb';
import styles from './MomentCard.module.css';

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

export interface MomentCardProps extends MomentFacts {
  /** L'action en toutes lettres (« Je dépasse Keller, P6 à P5 »). */
  sentence: string;
  /** Numéro du tour. */
  lap: number | null;
  /** Jour de la course, déjà écrit par lib/format ; `whenDetail` : avec l'heure, au survol de la carte. */
  when: string;
  whenDetail: string;
  thumbnail: { src: string; at: number } | null;
  favorite: boolean;
  onFavorite: (favorite: boolean) => void;
  onOpen: () => void;
}

export function Places({ places }: Pick<MomentFacts, 'places'>) {
  if (places === null) return null;
  return <span className={styles.places}>{typeof places === 'string' ? places : <PositionChange start={places.before} finish={places.after} />}</span>;
}

export function Fact({ icon, title, children }: { icon: IconName; title: string; children: ReactNode }) {
  return (
    <span className={styles.fact} title={title}>
      <Icon name={icon} size={14} />
      {children}
    </span>
  );
}

export function Highlight({ highlight, iconSize = 16 }: { highlight: NonNullable<MomentFacts['highlight']>; iconSize?: number }) {
  return (
    <span className={styles.highlight} data-tone={highlight.tone ?? 'neutral'} title={highlight.sentence} role="img" aria-label={highlight.sentence}>
      {highlight.icon && <Icon name={highlight.icon} size={iconSize} />}
      {highlight.text}
    </span>
  );
}

export function MomentCard({ kind, name, places, corner, highlight, sentence, lap, when, whenDetail, thumbnail, favorite, onFavorite, onOpen }: MomentCardProps) {
  // Le bouton couvre la carte : son survol dit en toutes lettres tout ce que les icônes abrègent.
  const detail = [sentence, highlight?.sentence, corner && `virage ${corner}`, lap !== null && `tour ${lap}`, whenDetail].filter(Boolean);
  return (
    <article className={styles.card}>
      <VideoThumb thumbnail={thumbnail} badge={highlight ? <Highlight highlight={highlight} /> : undefined} />
      <span className={styles.star}>
        <StarToggle variant="bare" label={favorite ? 'Retirer de mes préférés' : 'Garder dans mes préférés'} on={favorite} onChange={onFavorite} />
      </span>
      <span className={styles.body}>
        <span className={styles.head}>
          <button type="button" className={styles.open} onClick={onOpen} title={detail.join('\n')} aria-label={`Voir : ${detail.join(', ')}`}>
            <MomentShape kind={kind} />
            <span className={styles.name}>{name}</span>
          </button>
          <Places places={places} />
        </span>
        <span className={styles.facts}>
          {corner && <Fact icon="corner" title="Virage">{corner}</Fact>}
          {lap !== null && <Fact icon="laps" title="Tour">{lap}</Fact>}
          <span className={styles.when}>{when}</span>
        </span>
      </span>
    </article>
  );
}
