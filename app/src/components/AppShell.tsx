import type { ReactNode } from 'react';
import styles from './AppShell.module.css';

export interface NavItem<Id extends string> {
  id: Id;
  label: string;
  /** Petit compteur à droite du libellé (courses à analyser). */
  badge?: string;
  /** Rangé à droite des onglets, à part des pages de courses (Réglages). */
  end?: boolean;
}

export interface AppShellProps<Id extends string> {
  /** Nom de l'appli, à gauche de la barre. */
  name: string;
  /** Une seule page (page web sur téléphone) : pas de barre pour en changer. */
  items: readonly NavItem<Id>[];
  current: Id;
  onNavigate: (id: Id) => void;
  /** À droite de la barre, après les onglets (la version de l'appli : AppVersion). */
  aside?: ReactNode;
  children: ReactNode;
}

/** Cadre de l'appli : barre de navigation en haut (titre puis onglets en texte) et zone de page dessous. */
export function AppShell<Id extends string>({ name, items, current, onNavigate, aside, children }: AppShellProps<Id>) {
  return (
    <div className={styles.shell}>
      {items.length > 1 && <nav className={styles.nav} aria-label="Navigation">
        <span className={styles.name}>{name}</span>
        <div className={styles.tabs}>
          {items.map((item) => (
            <button
              key={item.id}
              type="button"
              className={styles.tab}
              data-end={item.end === true}
              aria-current={item.id === current ? 'page' : undefined}
              onClick={() => onNavigate(item.id)}
            >
              {item.label}
              {item.badge && <span className={styles.badge}>{item.badge}</span>}
            </button>
          ))}
        </div>
        {aside}
      </nav>}
      <main className={styles.main}>
        <div className={styles.page}>{children}</div>
      </main>
    </div>
  );
}
