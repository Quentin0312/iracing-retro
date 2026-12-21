import type { ReactNode } from 'react';
import styles from './EmptyState.module.css';

export interface EmptyStateProps {
  /** Ce qui manque, en quelques mots. */
  title: string;
  /** Ce qu'il faut faire pour que ça apparaisse. */
  children?: ReactNode;
}

/** Quand il n'y a encore rien à montrer : dit pourquoi et quoi faire, jamais un écran vide. */
export function EmptyState({ title, children }: EmptyStateProps) {
  return (
    <div className={styles.root}>
      <p className={styles.title}>{title}</p>
      {children && <p className={styles.text}>{children}</p>}
    </div>
  );
}
