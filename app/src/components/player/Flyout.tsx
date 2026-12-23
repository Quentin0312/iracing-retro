// Panneau de la barre du lecteur qui s'ouvre vers le haut, au clic sur son bouton. C'est un popover natif, comme
// FilterMenu : il passe au-dessus de tout et se ferme avec Échap (sans fermer la fenêtre vidéo) ou d'un clic à
// côté, et après un choix si on n'en fait qu'un (`closeOnChoice`).
import { useId, useRef, useState, type ReactNode } from 'react';
import styles from './PlayerBar.module.css';

export interface FlyoutProps {
  /** Ce que l'on règle : au survol du bouton, et pour les lecteurs d'écran. */
  label: string;
  /** Nom du bouton pour les lecteurs d'écran, quand il dit aussi la valeur choisie. */
  buttonLabel?: string;
  /** Ce que montre le bouton : une icône, ou la valeur choisie. */
  button: ReactNode;
  closeOnChoice?: boolean;
  children: ReactNode;
}

export function Flyout({ label, buttonLabel = label, button, closeOnChoice = false, children }: FlyoutProps) {
  const id = useId();
  const menu = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className={`${styles.icon} ${styles.value}`} popoverTarget={id} aria-label={buttonLabel} aria-expanded={open} title={label}>
        {button}
      </button>
      <div
        ref={menu}
        id={id}
        popover="auto"
        role="group"
        aria-label={label}
        className={`${styles.sheet} ${styles.menu}`}
        onToggle={(event) => setOpen(event.newState === 'open')}
        onClick={closeOnChoice ? () => menu.current?.hidePopover() : undefined}
      >
        {children}
      </div>
    </>
  );
}
