// Ce qui s'écrit à côté d'un point de Chart : un écart et son signe sur une ligne, quelques mots sur une autre. Quand
// les points se serrent, le signe passe sur sa propre ligne ; quand la place manque, les mots s'en vont d'abord, puis
// le signe (`labelSizes`, du plus complet au plus réduit). La place de chaque étiquette : `@/lib/pointLabels`.
import type { Box } from '@/lib/pointLabels';
import type { SeriesTone } from '@/design/tones';
import type { ChartLabel } from './Chart';
import { iconShape } from './Icon';
import styles from './PointLabel.module.css';

type Row = 'text' | 'sign' | 'value' | 'value-and-sign';

const ROW_HEIGHT = 15;
const VALUE_CHAR = 7.2; // chasse fixe en --font-size-sm
const TEXT_CHAR = 6; // en moyenne, en --font-size-sm
const SIGN_SIZE = 15;
const SIGN_SPACE = 3; // entre le chiffre et son signe

function rowWidth(label: ChartLabel, row: Row): number {
  switch (row) {
    case 'text':
      return (label.text?.length ?? 0) * TEXT_CHAR;
    case 'sign':
      return SIGN_SIZE;
    case 'value':
      return (label.value?.length ?? 0) * VALUE_CHAR;
    case 'value-and-sign':
      return rowWidth(label, 'value') + SIGN_SPACE + SIGN_SIZE;
  }
}

/** Les lignes d'une étiquette au-dessus de son point, de haut en bas ; au-dessous, dans l'autre sens. */
function rowsOf({ text, value, sign }: ChartLabel, stacked: boolean): Row[][] {
  const main: Row[] = value && sign ? (stacked ? ['sign', 'value'] : ['value-and-sign']) : value ? ['value'] : sign ? ['sign'] : [];
  const variants: Row[][] = text ? [['text', ...main], main] : [main];
  if (value && sign) variants.push(['value']);
  return variants.filter((rows) => rows.length > 0);
}

/** Largeur d'une étiquette sur une ligne, sans ses mots : plus large que l'espace entre deux points, elle s'empile. */
export function lineWidth(label: ChartLabel): number {
  return rowWidth(label, label.value && label.sign ? 'value-and-sign' : label.value ? 'value' : 'sign');
}

/** Tailles possibles d'une étiquette, de la plus complète à la plus réduite ; aucune si elle n'a rien à dire. */
export function labelSizes(label: ChartLabel, stacked: boolean): { width: number; height: number }[] {
  return rowsOf(label, stacked).map((rows) => ({ width: Math.max(...rows.map((row) => rowWidth(label, row))), height: rows.length * ROW_HEIGHT }));
}

export interface PointLabelProps {
  label: ChartLabel;
  /** La couleur du signe. */
  series: SeriesTone;
  side: 'above' | 'below';
  stacked: boolean;
  /** Rang de la taille retenue dans `labelSizes`. */
  size: number;
  box: Box;
}

export function PointLabel({ label, series, side, stacked, size, box }: PointLabelProps) {
  const rows = rowsOf(label, stacked)[size] ?? [];
  const middle = (box.x0 + box.x1) / 2;
  return (
    <g data-point-label="">
      {(side === 'above' ? rows : [...rows].reverse()).map((row, i) => {
        const y = box.y0 + (i + 0.5) * ROW_HEIGHT;
        const [left, right] = [middle - rowWidth(label, row) / 2, middle + rowWidth(label, row) / 2];
        return (
          <g key={row}>
            {row === 'text' && (
              <text className={styles.text} x={middle} y={y} dy="0.35em" textAnchor="middle">
                {label.text}
              </text>
            )}
            {(row === 'value' || row === 'value-and-sign') && (
              <text className={styles.value} data-tone={label.tone} x={left} y={y} dy="0.35em">
                {label.value}
              </text>
            )}
            {(row === 'sign' || row === 'value-and-sign') && label.sign && (
              <svg className={styles.sign} data-tone={series} data-hollow={label.sign.hollow ? '' : undefined} x={right - SIGN_SIZE} y={y - SIGN_SIZE / 2} width={SIGN_SIZE} height={SIGN_SIZE} viewBox="0 0 24 24">
                {iconShape(label.sign.shape)}
              </svg>
            )}
          </g>
        );
      })}
    </g>
  );
}
