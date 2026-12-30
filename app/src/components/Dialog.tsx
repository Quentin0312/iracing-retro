// Fenêtre par-dessus la page, avec un titre et une croix. On la ferme (croix, Échap, clic à côté) pour retrouver
// la page où elle était. C'est la boîte de dialogue native du navigateur : le reste de la page est inactif tant
// qu'elle est ouverte, le clavier reste dedans et le focus revient sur le bouton qui l'a ouverte.
import { useEffect, useRef, type ReactNode } from 'react';
import { Icon } from './Icon';
import styles from './Dialog.module.css';

export interface DialogProps {
  title: string;
  /** Une précision sous le titre (« mer. 16 déc., 21 h 40 »). */
  subtitle?: string;
  /** `lg` : une vidéo, presque toute la fenêtre ; `xl` : deux vidéos côte à côte. */
  size?: 'md' | 'lg' | 'xl';
  onClose: () => void;
  children: ReactNode;
}

export function Dialog({ title, subtitle, size = 'md', onClose, children }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return undefined;
    if (!dialog.open) dialog.showModal();
    // Le focus va à la fenêtre, pas à la croix : la barre d'espace met la vidéo en pause au lieu de fermer.
    dialog.focus();
    return () => {
      if (dialog.open) dialog.close();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={styles.dialog}
      data-size={size}
      aria-label={title}
      onClose={() => {
        // En développement React monte, démonte puis remonte le composant : l'événement « fermé »
        // du premier montage arrive quand la boîte est déjà rouverte, et ne doit rien fermer.
        if (!ref.current?.open) onClose();
      }}
      onClick={(event) => {
        // Un clic sur le fond (hors de la fenêtre) ferme.
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className={styles.window}>
        <header className={styles.header}>
          <div className={styles.heading}>
            <h2 className={styles.title}>{title}</h2>
            {subtitle && <p className={styles.subtitle}>{subtitle}</p>}
          </div>
          <button type="button" className={styles.close} onClick={onClose} aria-label="Fermer">
            <Icon name="close" size={18} />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  );
}
