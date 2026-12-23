import type { ReactNode } from 'react';
import { PERIODS, type Period } from '@/lib/period';
import { Icon, type IconName } from './Icon';
import styles from './Controls.module.css';

export interface ButtonProps {
  children: ReactNode;
  /** Icône avant le texte. */
  icon?: IconName;
  onClick: () => void;
  /** `primary` : l'action principale de la page, une seule par écran. */
  variant?: 'primary' | 'secondary';
  disabled?: boolean;
}

export function Button({ children, icon, onClick, variant = 'secondary', disabled = false }: ButtonProps) {
  return (
    <button type="button" className={styles.button} data-variant={variant} onClick={onClick} disabled={disabled}>
      {icon && <Icon name={icon} size={16} />}
      {children}
    </button>
  );
}

export interface SegmentedControlProps<Value extends string> {
  /** Ce que l'on choisit (« Période ») : lu par les lecteurs d'écran. */
  label: string;
  /** `mark` : le symbole de ce choix ailleurs sur la page (le filtre sert alors de légende) ; `count` : combien. */
  options: readonly { id: Value; label: string; mark?: ReactNode; count?: number }[];
  value: Value;
  onChange: (value: Value) => void;
}

/** Choix parmi quelques options visibles d'un coup (période, vue). */
export function SegmentedControl<Value extends string>({ label, options, value, onChange }: SegmentedControlProps<Value>) {
  return (
    <div className={styles.segmented} role="group" aria-label={label}>
      {options.map((option) => (
        <button
          key={option.id}
          type="button"
          className={styles.segment}
          aria-pressed={option.id === value}
          onClick={() => onChange(option.id)}
        >
          {option.mark}
          {option.label}
          {option.count !== undefined && <span className={styles.count}>{option.count}</span>}
        </button>
      ))}
    </div>
  );
}

export interface StarToggleProps {
  /** Ce que l'étoile garde ou filtre, au survol et pour les lecteurs d'écran (« Mes préférés »). */
  label: string;
  on: boolean;
  onChange: (on: boolean) => void;
  /** `bare` : sans cadre, posée sur une image. */
  variant?: 'framed' | 'bare';
  /** Combien de préférés, quand l'étoile filtre. */
  count?: number;
}

/** Étoile : pleine quand elle est posée. Garde un préféré, ou ne montre qu'eux. */
export function StarToggle({ label, on, onChange, variant = 'framed', count }: StarToggleProps) {
  return (
    <button type="button" className={styles.star} data-variant={variant} aria-pressed={on} aria-label={label} title={label} onClick={() => onChange(!on)}>
      <Icon name={on ? 'star-filled' : 'star'} size={20} />
      {count !== undefined && <span className={styles.count}>{count}</span>}
    </button>
  );
}

export interface PeriodSelectProps {
  value: Period;
  onChange: (period: Period) => void;
}

/**
 * Choix de la période : semaine, mois, année ou tout. Un seul par page, dans l'en-tête (PageHeader) :
 * tous les graphiques de la page montrent la même période.
 */
export function PeriodSelect({ value, onChange }: PeriodSelectProps) {
  return (
    <div className={styles.selectLabel}>
      <span aria-hidden="true">Période</span>
      <SegmentedControl label="Période" options={PERIODS} value={value} onChange={onChange} />
    </div>
  );
}

export interface SelectProps<Value extends string> {
  label: string;
  /** Le choix se comprend seul : le libellé ne reste que pour les lecteurs d'écran. */
  hideLabel?: boolean;
  disabled?: boolean;
  options: readonly { id: Value; label: string }[];
  value: Value;
  onChange: (value: Value) => void;
}

/** Liste déroulante avec son libellé (filtre par circuit et voiture…). */
export function Select<Value extends string>({ label, hideLabel = false, options, value, onChange, disabled = false }: SelectProps<Value>) {
  return (
    <label className={styles.selectLabel}>
      {!hideLabel && label}
      <select
        className={styles.select}
        aria-label={hideLabel ? label : undefined}
        value={value}
        disabled={disabled}
        onChange={(event) => {
          const next = options.find((option) => option.id === event.target.value);
          if (next) onChange(next.id);
        }}
      >
        {options.map((option) => (
          <option key={option.id} value={option.id}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export interface CheckboxProps {
  /** Ce que la case règle, à l'affirmatif (« Éteindre le PC à la fin »). */
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
}

/** Case à cocher : un réglage oui ou non, appliqué dès qu'on la coche (pas de bouton Enregistrer). */
export function Checkbox({ label, checked, onChange, disabled = false }: CheckboxProps) {
  return (
    <label className={styles.checkbox} data-disabled={disabled}>
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(event) => onChange(event.target.checked)} />
      {label}
    </label>
  );
}

export interface TextFieldProps {
  /** Ce qu'il faut écrire, en une ligne (la question de la confirmation). */
  label: string;
  value: string;
  onChange: (value: string) => void;
}

/** Champ de texte d'une ligne avec son libellé au-dessus, comme `Select`. */
export function TextField({ label, value, onChange }: TextFieldProps) {
  return (
    <label className={styles.selectLabel}>
      {label}
      <input
        type="text"
        className={styles.input}
        value={value}
        autoComplete="off"
        spellCheck={false}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}
