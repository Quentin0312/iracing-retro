/* Fichier généré par `npm run gen:types` depuis docs/schemas/week-view.schema.json. Ne pas modifier à la main. */

/**
 * Vue « La semaine » servie à l'appli (GET /api/weeks/<clé>)
 *
 * Réponse du serveur local (iretro.server), calculée par iretro.week_view : le bilan de la semaine (semaine.json, relu ou recalculé en mémoire s'il n'est plus à jour) et le tracé du circuit (circuit.json de la course la plus récente). Pas un fichier : une réponse d'API, versionnée comme les formats. Voir docs/api.md.
 */
export interface WeekViewDoc {
  format: 'iretro.week-view';
  version: string;
  /**
   * Clé de la semaine (« 6678-0_180-163 »).
   */
  key: string;
  /**
   * Le bilan de la semaine, tel que le décrit docs/format-semaine.md (schéma semaine.schema.json ; l'appli le type par SemaineDoc).
   */
  week: {
    [k: string]: unknown | undefined;
  };
  /**
   * Le tracé du circuit, ou null s'il n'a pas pu être reconstitué.
   */
  map: null | {
    /**
     * [avancement, x vers l'est, y vers le nord] en mètres, comme la vue d'une course.
     */
    points: number[][];
    [k: string]: unknown | undefined;
  };
  [k: string]: unknown | undefined;
}
