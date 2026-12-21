/* Fichier généré par `npm run gen:types` depuis docs/schemas/positions.schema.json. Ne pas modifier à la main. */

/**
 * Positions de toutes les voitures (positions.json.gz)
 *
 * Écrit par l'extraction (iretro.course_data), compressé en gzip. Toutes les séries ont la longueur de « t ». Voir docs/format-course.md.
 */
export interface PositionsDoc {
  format: 'iretro.positions';
  /**
   * « majeur.mineur » ; version courante 1.1, toute 1.x se lit
   */
  version: string | number;
  iracing?: Iracing;
  t: number[];
  /**
   * clé : car_idx en texte
   */
  voitures: {
    [k: string]:
      | {
          distance: (number | null)[];
          surface?: (number | null)[];
          stand?: (number | null)[];
          [k: string]: unknown | undefined;
        }
      | undefined;
  };
  etat_session?: (number | null)[];
  /**
   * télémétrie de la voiture suivie par la caméra : nom de variable → série
   */
  camera?: {
    [k: string]: unknown[] | undefined;
  };
  [k: string]: unknown | undefined;
}
export interface Iracing {
  version: string | null;
  source: 'WeekendInfo' | 'installation' | null;
  build: string | null;
  sdk: number | null;
  [k: string]: unknown | undefined;
}
