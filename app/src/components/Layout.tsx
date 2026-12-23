import { useId, type ReactNode } from 'react';
import { Icon } from './Icon';
import styles from './Layout.module.css';

export interface PageHeaderProps {
  title: string;
  /** Petite ligne au-dessus du titre (la date du jour, la course…). */
  context?: string;
  /** Juste après le titre : un repère court qui le complète (départ et arrivée d'une course). */
  badge?: ReactNode;
  /** À droite : les filtres qui s'appliquent à toute la page (période, combo). */
  filters?: ReactNode;
  /** Lien de retour au-dessus du titre (« Mes courses » depuis Une course). */
  back?: { label: string; onClick: () => void };
}

/** En-tête de page : même place et même style sur toutes les pages. */
export function PageHeader({ title, context, badge, filters, back }: PageHeaderProps) {
  return (
    <header className={styles.pageHeader}>
      <div>
        {back && (
          <button type="button" className={styles.back} onClick={back.onClick}>
            <Icon name="arrow-left" size={14} />
            {back.label}
          </button>
        )}
        {context && <p className={styles.context}>{context}</p>}
        <div className={styles.titleRow}>
          <h1 className={styles.pageTitle}>{title}</h1>
          {badge && <span className={styles.badge}>{badge}</span>}
        </div>
      </div>
      {filters && <div className={styles.filters}>{filters}</div>}
    </header>
  );
}

export interface SectionProps {
  /** Titre du groupe (« Mon rythme »). */
  title: string;
  /** Quelques mots qui précisent le sujet (« mes chronos face aux autres »). */
  subtitle?: string;
  /** Groupe qui se plie : un clic sur son titre cache ou remontre tout son contenu. */
  fold?: { open: boolean; onToggle: () => void };
  children: ReactNode;
}

/** Groupe de cartes sur un même sujet : c'est lui qui découpe une page longue. */
export function Section({ title, subtitle, fold, children }: SectionProps) {
  const id = useId();
  if (fold) {
    return (
      <section className={styles.section} data-folded={!fold.open}>
        <h2 className={styles.sectionTitle}>
          <button type="button" className={styles.fold} aria-expanded={fold.open} aria-controls={id} onClick={fold.onToggle}>
            <Icon name="chevron-down" size={20} />
            <span>
              {title}
              {subtitle && <span className={styles.foldSubtitle}>{subtitle}</span>}
            </span>
          </button>
        </h2>
        <div id={id} hidden={!fold.open}>
          {children}
        </div>
      </section>
    );
  }
  return (
    <section className={styles.section}>
      <h2 className={styles.sectionTitle}>
        {title}
        {subtitle && <span className={styles.sectionSubtitle}> · {subtitle}</span>}
      </h2>
      {children}
    </section>
  );
}

export interface GridProps {
  /** Nombre de colonnes sur un écran large ; la grille passe à moins de colonnes quand la place manque. */
  columns?: 2 | 3 | 4;
  /**
   * `start` : chaque carte garde sa hauteur au lieu de s'étirer sur la plus haute de la rangée
   * (deux cartes de contenus très inégaux côte à côte : pas de grand cadre vide).
   */
  align?: 'stretch' | 'start';
  children: ReactNode;
}

/** Grille de cartes adaptative (1280 × 1024 et 1920 × 1080). */
export function Grid({ columns = 3, align = 'stretch', children }: GridProps) {
  return (
    <div className={styles.grid} data-columns={columns} data-align={align}>
      {children}
    </div>
  );
}

/** Pile verticale : l'espacement standard entre les blocs d'une page. */
export function Stack({ children }: { children: ReactNode }) {
  return <div className={styles.stack}>{children}</div>;
}

/** Rangée d'éléments côte à côte (boutons, filtres), qui passe à la ligne si la place manque. */
export function Inline({ end = false, children }: { /** Rangée calée à droite (dernière colonne d'un tableau). */ end?: boolean; children: ReactNode }) {
  return (
    <div className={styles.inline} data-end={end}>
      {children}
    </div>
  );
}

export interface ColumnsProps {
  /** La colonne principale, large (la vidéo et ce qui s'y rattache). */
  main: ReactNode;
  /** La colonne de côté, étroite (carte, petits graphiques) ; elle passe dessous si la place manque. */
  aside: ReactNode;
}

/** Deux colonnes, environ trois quarts et un quart de la largeur. */
export function Columns({ main, aside }: ColumnsProps) {
  return (
    <div className={styles.columns}>
      <div className={styles.main}>{main}</div>
      <div className={styles.aside}>{aside}</div>
    </div>
  );
}
