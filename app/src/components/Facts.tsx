// Quelques faits sur une ligne, une icône et une valeur chacun : pas de libellé, il se lit au survol (règle n° 1
// de l'écran). Sert à l'en-tête d'une course et à la météo.
import type { ReactNode } from 'react';
import { Icon, type IconName } from './Icon';
import styles from './Facts.module.css';

export type FactTone = 'neutral' | 'best-lap' | 'incident' | 'wind' | 'track' | 'air' | 'rain';

export interface FactProps {
  /** Une icône de l'appli, ou un dessin qui a déjà un sens ailleurs (la forme d'un moment). */
  icon: IconName | { shape: ReactNode };
  /** Ce que dit la valeur, pour les lecteurs d'écran et au survol (« Mon meilleur tour »). */
  name: string;
  /** Au survol, quand il y a plus à dire que le nom. */
  detail?: string;
  /** Couleur de l'icône. */
  tone?: FactTone;
  /** Sans valeur quand l'icône dit tout (le ciel). */
  children?: ReactNode;
}

export function Facts({ label, size = 'md', children }: { label: string; /** `lg` : les chiffres clés d'une page. */ size?: 'md' | 'lg'; children: ReactNode }) {
  return (
    <ul className={styles.facts} data-size={size} aria-label={label}>
      {children}
    </ul>
  );
}

export function Fact({ icon, name, detail, tone = 'neutral', children }: FactProps) {
  return (
    <li title={detail ?? name}>
      <span className={styles.icon} data-tone={tone} role="img" aria-label={name}>
        {typeof icon === 'string' ? <Icon name={icon} size={20} /> : icon.shape}
      </span>
      {children}
    </li>
  );
}
