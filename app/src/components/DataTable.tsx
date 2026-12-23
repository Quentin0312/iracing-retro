import type { ReactNode } from 'react';
import { InfoTip } from './InfoTip';
import styles from './DataTable.module.css';

export interface Column<Row> {
  id: string;
  /** En-tête sur une ligne ; le détail va dans `info`. */
  header: string;
  info?: string;
  /** Contenu de la cellule, déjà mis en forme (lib/format, GapText…). */
  cell: (row: Row) => ReactNode;
  /** Chiffres : alignés à droite, en chasse fixe, pour se comparer d'une ligne à l'autre. */
  numeric?: boolean;
  /** Contenu aligné à droite sans être des chiffres : un bouton d'action au bout de la ligne. */
  end?: boolean;
  /** Texte libre (une note) : il peut passer à la ligne au lieu d'élargir le tableau. */
  wrap?: boolean;
}

export interface DataTableProps<Row> {
  /** La question à laquelle le tableau répond ; lue par les lecteurs d'écran. */
  caption: string;
  columns: readonly Column<Row>[];
  rows: readonly Row[];
  rowKey: (row: Row) => string;
  /** Rend chaque ligne cliquable (ouvrir la course, lancer la vidéo du passage). */
  onRowClick?: (row: Row) => void;
  /** Les lignes qui se cliquent ; toutes par défaut. */
  canClickRow?: (row: Row) => boolean;
  /** Nom de l'action au clic, pour le clavier et les lecteurs d'écran (« Ouvrir la course »). */
  rowActionLabel?: (row: Row) => string;
  /** Texte affiché quand il n'y a aucune ligne. */
  empty?: string;
}

/** Tableau de données : en-têtes sur une ligne, chiffres alignés, défilement horizontal si la place manque. */
export function DataTable<Row>({
  caption,
  columns,
  rows,
  rowKey,
  onRowClick,
  canClickRow = () => true,
  rowActionLabel,
  empty = 'Rien à afficher pour l’instant.',
}: DataTableProps<Row>) {
  if (rows.length === 0) return <p className={styles.empty}>{empty}</p>;
  return (
    <div className={styles.scroll}>
      <table className={styles.table}>
        <caption className={styles.caption}>{caption}</caption>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column.id} scope="col" data-numeric={column.numeric === true} data-end={column.end === true}>
                <span className={styles.header}>
                  {column.header}
                  {column.info && <InfoTip text={column.info} />}
                </span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={rowKey(row)}
              {...(onRowClick && canClickRow(row)
                ? {
                    className: styles.clickable,
                    tabIndex: 0,
                    'aria-label': rowActionLabel?.(row),
                    onClick: () => onRowClick(row),
                    onKeyDown: (event) => {
                      if (event.key === 'Enter' || event.key === ' ') {
                        event.preventDefault();
                        onRowClick(row);
                      }
                    },
                  }
                : {})}
            >
              {columns.map((column) => (
                <td key={column.id} data-numeric={column.numeric === true} data-end={column.end === true} data-wrap={column.wrap === true}>
                  {column.cell(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
