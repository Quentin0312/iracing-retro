/* Fichier généré par `npm run gen:types` depuis docs/schemas/circuit.schema.json. Ne pas modifier à la main. */

/**
 * Tracé du circuit (circuit.json)
 *
 * Écrit par l'extraction (iretro.circuit). Points [avancement, x, y] en mètres, x vers l'est, y vers le nord. Voir docs/format-course.md.
 */
export interface CircuitDoc {
  format: 'iretro.circuit';
  /**
   * « majeur.mineur » ; version courante 1.1, toute 1.x se lit
   */
  version: string | number;
  iracing?: Iracing;
  source?: string;
  sens_cap?: 'horaire' | 'trigonométrique';
  tours_utilises?: number;
  longueur_officielle_m?: number | null;
  longueur_tracee_m?: number | null;
  fermeture_moyenne_m?: number | null;
  /**
   * @minItems 3
   */
  points: [
    [number, number, number],
    [number, number, number],
    [number, number, number],
    ...[number, number, number][]
  ];
  [k: string]: unknown | undefined;
}
export interface Iracing {
  version: string | null;
  source: 'WeekendInfo' | 'installation' | null;
  build: string | null;
  sdk: number | null;
  [k: string]: unknown | undefined;
}
