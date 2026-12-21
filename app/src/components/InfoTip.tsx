import { useId, useLayoutEffect, useRef, useState, type CSSProperties } from 'react';
import { Icon } from './Icon';
import styles from './InfoTip.module.css';

export interface InfoTipProps {
  /** Le détail, en une ou deux phrases : ce que mesure le chiffre et par rapport à quoi. */
  text: string;
}

/**
 * Icône « i » : le détail d'un libellé, au survol ou au clavier.
 * Sert à garder les libellés sur une ligne ; l'essentiel doit se comprendre sans l'ouvrir.
 */
export function InfoTip({ text }: InfoTipProps) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [place, setPlace] = useState<CSSProperties>({});
  const buttonRef = useRef<HTMLButtonElement>(null);

  // La bulle est placée par rapport à la fenêtre (position fixe) : un tableau qui défile ou une carte
  // ne peuvent pas la couper. Elle s'ouvre du côté où il y a de la place.
  useLayoutEffect(() => {
    if (!open || !buttonRef.current) return;
    const { left, right, bottom } = buttonRef.current.getBoundingClientRect();
    const onRight = left > window.innerWidth / 2;
    setPlace({ top: bottom + 8, ...(onRight ? { right: window.innerWidth - right } : { left }) });
  }, [open]);

  // La position ne suit pas un défilement : on referme plutôt que de laisser la bulle flotter.
  useLayoutEffect(() => {
    if (!open) return;
    const close = () => setOpen(false);
    window.addEventListener('scroll', close, { capture: true, passive: true });
    window.addEventListener('resize', close);
    return () => {
      window.removeEventListener('scroll', close, { capture: true });
      window.removeEventListener('resize', close);
    };
  }, [open]);

  return (
    <span className={styles.root}>
      <button
        ref={buttonRef}
        type="button"
        className={styles.button}
        aria-label="Plus d’infos"
        aria-describedby={open ? id : undefined}
        aria-expanded={open}
        onPointerEnter={() => setOpen(true)}
        onPointerLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(event) => {
          if (event.key === 'Escape') setOpen(false);
        }}
      >
        <Icon name="info" size={15} />
      </button>
      {open && (
        <span role="tooltip" id={id} className={styles.bubble} style={place}>
          {text}
        </span>
      )}
    </span>
  );
}
