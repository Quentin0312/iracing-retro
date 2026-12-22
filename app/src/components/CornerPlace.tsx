import { cornerNumber } from '@/lib/corners';
import styles from './CornerPlace.module.css';

export interface CornerPlaceProps {
  id: string;
  name?: string | null | undefined;
}

/**
 * Un virage dans un titre : « à (5) Hislop's », avec le même numéro entouré que sur la carte, qui fait le
 * lien entre les deux ; « au virage (5) » quand il n'a pas de nom.
 */
export function CornerPlace({ id, name }: CornerPlaceProps) {
  const named = name != null && name !== '' && name !== id;
  return (
    <>
      {named ? 'à ' : 'au virage '}
      <span className={styles.badge} aria-hidden={named || undefined}>
        {cornerNumber(id)}
      </span>
      {named && ` ${name}`}
    </>
  );
}
