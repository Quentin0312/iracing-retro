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
  /**
   * La météo de chaque course de la semaine, par identifiant de course.
   */
  weather: {
    [k: string]:
      | null
      | {
          /**
           * moyenne pendant la course, à défaut la valeur annoncée
           */
          air_c: number | null;
          /**
           * moyenne de la piste pendant la course
           */
          track_c: number | null;
          wind_kmh: number | null;
          /**
           * d'où vient le vent, degrés depuis le nord, sens horaire
           */
          wind_from_deg: number | null;
          rain_pct: number | null;
          /**
           * ciel qu'il a fait le plus longtemps pendant la course (absent avant 1.4)
           */
          sky?: 'clear' | 'partly_cloudy' | 'mostly_cloudy' | 'overcast' | null;
        }
      | undefined;
  };
  /**
   * Mes places dans chaque course de la semaine, par identifiant de course (depuis 1.3).
   */
  places: {
    [k: string]:
      | null
      | {
          /**
           * ma place à l'arrivée, dans ma classe quand il y en a plusieurs
           */
          finish: number | null;
          /**
           * ma place si seul le rythme comptait : mon tour médian face à celui des pilotes de ma classe, sans le premier tour ni les tours passés par le stand (dans une course mouillée, tour par tour, sur ceux que nous avons faits tous les deux) ; null avec moins de 3 tours
           */
          pace: number | null;
        }
      | undefined;
  };
  [k: string]: unknown | undefined;
}
