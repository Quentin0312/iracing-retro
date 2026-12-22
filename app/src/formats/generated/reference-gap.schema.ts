/* Fichier généré par `npm run gen:types` depuis docs/schemas/reference-gap.schema.json. Ne pas modifier à la main. */

/**
 * Temps perdu par virage face à la référence (reference_gap.json)
 *
 * Écrit par iretro.reference. Voir docs/format-reference.md.
 */
export interface ReferenceGapDoc {
  format: 'iretro.reference-gap';
  /**
   * « majeur.mineur » ; version courante 1.0, toute 1.x se lit
   */
  version: string;
  race: string | null;
  computed?: {
    at?: string;
    tool?: string | null;
    [k: string]: unknown | undefined;
  };
  /**
   * écart recherché au meilleur tour
   */
  target_gap_s: number;
  me: {
    car_idx: number;
    name?: string | null;
    best_lap: {
      n: number;
      time_s: number;
      [k: string]: unknown | undefined;
    } | null;
    [k: string]: unknown | undefined;
  };
  /**
   * null si je n'ai aucun tour propre
   */
  reference: {
    kind: 'driver' | 'my_best_lap';
    car_idx: number;
    name?: string | null;
    best_lap: {
      n: number;
      time_s: number;
      [k: string]: unknown | undefined;
    };
    /**
     * mon meilleur tour propre moins le sien
     */
    gap_s: number;
    [k: string]: unknown | undefined;
  } | null;
  corners: {
    id: string;
    name: string;
    my_clean_passes: number;
    ref_clean_passes: number;
    /**
     * mon temps habituel : médiane de mes passages propres (null s'il y en a moins de 2)
     */
    my_median_s: number | null;
    /**
     * temps habituel de la référence ; si la référence est mon meilleur tour, le temps de ce tour
     */
    ref_s: number | null;
    /**
     * my_median_s - ref_s ; positif : je perds du temps
     */
    loss_s: number | null;
    /**
     * temps du virage dans mon meilleur tour propre
     */
    my_best_lap_s: number | null;
    /**
     * temps du virage dans le meilleur tour propre de la référence
     */
    ref_best_lap_s: number | null;
    /**
     * my_best_lap_s - ref_best_lap_s ; la somme des virages est l'écart au tour
     */
    best_lap_loss_s: number | null;
    [k: string]: unknown | undefined;
  }[];
  /**
   * virages où loss_s vaut au moins 0,1 s, du plus coûteux au moins coûteux
   *
   * @maxItems 3
   */
  worst_corners: [] | [string] | [string, string] | [string, string, string];
  [k: string]: unknown | undefined;
}
