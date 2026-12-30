/* Fichier généré par `npm run gen:types` depuis docs/schemas/track-edges.schema.json. Ne pas modifier à la main. */

/**
 * Les bords de la piste d'un circuit (circuits/<id>/edges.json)
 *
 * Écrit par iretro.driven_lap. Voir docs/format-tour.md.
 */
export interface TrackEdgesDoc {
  format: 'iretro.track-edges';
  /**
   * « majeur.mineur » ; version courante 1.0, toute 1.x se lit
   */
  version: string;
  track: {
    /**
     * numéro du circuit chez iRacing (TrackID)
     */
    id: number | null;
    name?: string | null;
    config?: string | null;
    /**
     * longueur du tour, en avancement
     */
    length_m: number;
    /**
     * latitude et longitude qu'iRacing donne comme celles du circuit (TrackLatitude, TrackLongitude) : x_m et y_m se comptent de là
     *
     * @minItems 2
     * @maxItems 2
     */
    origin: [number, number];
    [k: string]: unknown | undefined;
  };
  /**
   * my_laps : d'après la télémétrie de mes tours ; camera : vus d'au-dessus dans le replay, jamais remplacés par mes tours
   */
  source: 'my_laps' | 'camera';
  /**
   * les courses dont viennent les bords (my_laps)
   */
  races?: string[];
  /**
   * avancement entre deux points, à peu près
   */
  step_m: number;
  /**
   * le bord gauche dans le sens de la course : [est, nord], en mètres depuis track.origin
   */
  left: [number, number][];
  right: [number, number][];
  /**
   * vrai : bord mesuré ; faux : jusqu'où je roule d'habitude
   */
  left_line: boolean[];
  right_line: boolean[];
  [k: string]: unknown | undefined;
}
