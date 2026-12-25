// Les filtres de Mes moments sur un téléphone, en une seule rangée : les actions, qui défilent du doigt,
// l'étoile, et le reste derrière un bouton. L'action choisie s'éclaire ; la toucher encore l'enlève.
import { useId, type ReactNode } from 'react';
import type { MomentKind } from '@/lib/race';
import { Icon } from './Icon';
import { MomentShape } from './MomentShape';
import styles from './PhoneFilters.module.css';

export interface PhoneFiltersProps<Id extends string> {
  marks: readonly { id: Id; label: string; shape: MomentKind }[];
  /** La marque choisie, `null` : toutes. */
  value: Id | null;
  onChange: (value: Id | null) => void;
  star: ReactNode;
  /** Combien de listes ont un choix : le bouton le montre d'une pastille. */
  chosen: boolean;
  /** Les listes (circuit, voiture…), dans le volet du bas. */
  children: ReactNode;
}

export function PhoneFilters<Id extends string>({ marks, value, onChange, star, chosen, children }: PhoneFiltersProps<Id>) {
  const id = useId();
  return (
    <div className={styles.row}>
      <div className={styles.marks} role="group" aria-label="Action">
        {marks.map((mark) => (
          <button key={mark.id} type="button" className={styles.mark} aria-pressed={mark.id === value} onClick={() => onChange(mark.id === value ? null : mark.id)}>
            <MomentShape kind={mark.shape} />
            {mark.label}
          </button>
        ))}
      </div>
      <div className={styles.star}>{star}</div>
      <button type="button" className={styles.more} popoverTarget={id} aria-label="Filtres" data-chosen={chosen}>
        <Icon name="filter" size={20} />
      </button>
      <div id={id} popover="auto" className={styles.sheet} aria-label="Filtres" role="group">
        {children}
      </div>
    </div>
  );
}
