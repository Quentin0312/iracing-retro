// Filtre replié : son nom tant que rien n'est choisi, puis la valeur choisie et une croix pour l'enlever.
// `always` : il y a toujours un choix (la semaine de la page), donc pas de croix.
// La liste s'ouvre au clic ; chaque choix a son texte et, en gris, une précision (les dates d'une semaine).
// `beside` : un choix de plus, hors de la liste, dans le même cadre (toutes mes semaines sur ce circuit).
import { useId, useRef, useState, type KeyboardEvent } from 'react';
import { ALL } from '@/lib/races';
import { Icon } from './Icon';
import styles from './FilterMenu.module.css';

export interface FilterOption {
  id: string;
  label: string;
  /** Précision en gris, à droite. */
  detail?: string | undefined;
}

export interface FilterMenuProps {
  /** Ce que l'on filtre, en un mot (« Circuit »). */
  label: string;
  options: readonly FilterOption[];
  /** L'identifiant choisi, ou `ALL`. */
  value: string;
  onChange: (value: string) => void;
  /** Toujours un choix : pas de croix, et cette précision en gris après la valeur choisie (« 15 décembre 2026 »). */
  always?: { detail?: string | undefined };
  /** Un choix de plus, toujours visible à droite (« Mes 2 semaines ici ») : l'un des deux est allumé, comme dans un `SegmentedControl`. */
  beside?: { label: string; on: boolean; onToggle: () => void } | undefined;
}

export function FilterMenu({ label, options, value, onChange, always, beside }: FilterMenuProps) {
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const chosen = options.find((option) => option.id === value);

  const choices = () => [...(list.current?.querySelectorAll('button') ?? [])];
  const onKeyDown = (event: KeyboardEvent) => {
    if (!list.current?.matches(':popover-open')) return;
    // Liste ouverte : espace, flèches et pages sont à elle, pas à la vidéo derrière.
    event.stopPropagation();
    const all = choices();
    const at = all.findIndex((choice) => choice === document.activeElement);
    const next = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: all.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    all[Math.min(Math.max(next, 0), all.length - 1)]?.focus();
  };

  return (
    <div className={styles.root} data-chosen={chosen !== undefined} data-beside={beside !== undefined} onKeyDown={onKeyDown}>
      {/* La liste native (popover) passe au-dessus de tout, se ferme au clic dehors et avec Échap. */}
      <button
        ref={button}
        type="button"
        className={styles.button}
        popoverTarget={id}
        aria-expanded={open}
        aria-label={chosen ? `${label} : ${chosen.label}` : label}
        title={chosen ? label : undefined}
      >
        {chosen?.label ?? label}
        {chosen && always?.detail && <span className={styles.detail}>{always.detail}</span>}
        {(!chosen || always) && <Icon name="chevron-down" size={16} />}
      </button>
      {chosen && !always && (
        <button
          type="button"
          className={styles.clear}
          aria-label={`Enlever le filtre ${label}`}
          title="Enlever"
          onClick={() => {
            onChange(ALL);
            button.current?.focus();
          }}
        >
          <Icon name="close" size={14} />
        </button>
      )}
      {beside && (
        <button type="button" className={styles.beside} aria-pressed={beside.on} onClick={beside.onToggle}>
          {beside.label}
        </button>
      )}
      <div
        ref={list}
        id={id}
        popover="auto"
        role="group"
        aria-label={label}
        className={styles.list}
        onToggle={(event) => {
          const opened = event.newState === 'open';
          setOpen(opened);
          if (opened) (choices().find((choice) => choice.ariaPressed === 'true') ?? choices()[0])?.focus();
        }}
      >
        {options.map((option) => (
          <button
            key={option.id}
            type="button"
            className={styles.choice}
            aria-pressed={option.id === value}
            onClick={() => {
              onChange(option.id);
              list.current?.hidePopover();
            }}
          >
            {option.label}
            {option.detail && <span className={styles.detail}>{option.detail}</span>}
          </button>
        ))}
      </div>
    </div>
  );
}
