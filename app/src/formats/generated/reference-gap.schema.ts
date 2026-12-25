/* Fichier généré par `npm run gen:types` depuis docs/schemas/reference-gap.schema.json. Ne pas modifier à la main. */

/**
 * Moi face à un pilote plus rapide, mètre par mètre et virage par virage (reference_gap.json)
 *
 * Écrit par iretro.reference. Voir docs/format-reference.md.
 */
export interface ReferenceGapDoc {
  format: 'iretro.reference-gap';
  /**
   * « majeur.mineur » ; version courante 1.1, toute 1.x se lit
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
  /**
   * mon meilleur tour propre contre le sien, mètre par mètre ; null sans positions, ou face à moi-même
   */
  lap_gap?: {
    /**
     * instant de la course où commence mon meilleur tour
     */
    my_start_s: number;
    /**
     * instant de la course où commence le sien
     */
    ref_start_s: number;
    /**
     * un point tous les 10 m environ, en part du tour, de 0 à 1
     */
    lap_pct: number[];
    /**
     * temps perdu depuis la ligne ; il monte là où je perds, il descend là où je gagne
     */
    gap_s: number[];
    /**
     * ma vitesse au même endroit
     */
    my_speed_kmh: (number | null)[];
    /**
     * la sienne
     */
    ref_speed_kmh: (number | null)[];
    [k: string]: unknown | undefined;
  } | null;
  corners: {
    id: string;
    name: string;
    /**
     * début du virage, en part du tour
     */
    start_pct?: number | null;
    /**
     * son point le plus lent (celui du découpage, le même pour tous)
     */
    apex_pct?: number | null;
    /**
     * sa fin : le bout de la ligne droite qui suit
     */
    end_pct?: number | null;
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
     * part de loss_s perdue avant le point le plus lent
     */
    entry_loss_s?: number | null;
    /**
     * part de loss_s perdue après ; la somme des deux est loss_s
     */
    exit_loss_s?: number | null;
    /**
     * temps du virage dans mon meilleur tour propre
     */
    my_best_lap_s: number | null;
    /**
     * temps du virage dans le meilleur tour propre de la référence
     */
    ref_best_lap_s: number | null;
    /**
     * my_best_lap_s - ref_best_lap_s ; la somme des virages est le dernier point de lap_gap
     */
    best_lap_loss_s: number | null;
    /**
     * part de best_lap_loss_s perdue avant le point le plus lent
     */
    best_lap_entry_loss_s?: number | null;
    /**
     * part de best_lap_loss_s perdue après
     */
    best_lap_exit_loss_s?: number | null;
    /**
     * mon début de freinage habituel, en mètres avant le point le plus lent ; null s'il est vu dans moins de la moitié des passages propres
     */
    my_brake_m?: number | null;
    /**
     * passages propres où ce freinage est vu
     */
    my_brakings?: number | null;
    /**
     * vitesse la plus basse, médiane des passages propres
     */
    my_min_speed_kmh?: number | null;
    /**
     * vitesse au bout de la ligne droite qui suit, médiane des passages propres
     */
    my_exit_speed_kmh?: number | null;
    /**
     * son début de freinage habituel, en mètres avant le point le plus lent ; null s'il est vu dans moins de la moitié des passages propres
     */
    ref_brake_m?: number | null;
    /**
     * passages propres où ce freinage est vu
     */
    ref_brakings?: number | null;
    /**
     * vitesse la plus basse, médiane des passages propres
     */
    ref_min_speed_kmh?: number | null;
    /**
     * vitesse au bout de la ligne droite qui suit, médiane des passages propres
     */
    ref_exit_speed_kmh?: number | null;
    /**
     * nos vitesses habituelles au même endroit de la piste (médiane des passages propres) ; null sans positions (1.2)
     */
    speed?: {
      /**
       * premier point, en mètres après le point le plus lent (négatif : avant)
       */
      from_m: number;
      /**
       * mètres entre deux points
       */
      step_m: number;
      my_kmh: (number | null)[];
      ref_kmh: (number | null)[];
    } | null;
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
