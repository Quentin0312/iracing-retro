import type { ReactNode } from 'react';
import { InfoTip } from './InfoTip';
import styles from './Card.module.css';

export interface CardProps {
  /** Titre court qui dit ce que le bloc montre. Obligatoire : un bloc sans titre ne se comprend pas seul.
   *  Du texte, avec au plus un `CornerPlace` (le numéro entouré d’un virage). */
  title: ReactNode;
  /** Détail du titre, dans une icône « i ». */
  info?: string;
  /** À droite du titre : un lien ou un bouton (« Voir la course »). */
  action?: ReactNode;
  /** Niveau du titre : 2 pour une carte directement dans la page, 3 dans un groupe (Section). */
  level?: 2 | 3;
  /** Nombre de colonnes occupées dans une grille (Grid). */
  span?: 1 | 2 | 3;
  children: ReactNode;
}

/** Carte : un bloc de la page, avec un seul sujet et un seul point d'attention. */
export function Card({ title, info, action, level = 2, span = 1, children }: CardProps) {
  const Heading = level === 2 ? 'h2' : 'h3';
  return (
    <section className={styles.card} data-span={span}>
      <header className={styles.header}>
        <div className={styles.heading}>
          <Heading className={styles.title}>{title}</Heading>
          {info && <InfoTip text={info} />}
        </div>
        {action && <div className={styles.action}>{action}</div>}
      </header>
      {children}
    </section>
  );
}
