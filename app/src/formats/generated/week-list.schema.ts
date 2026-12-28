/* Fichier généré par `npm run gen:types` depuis docs/schemas/week-list.schema.json. Ne pas modifier à la main. */

/**
 * Liste de mes semaines servie à l'appli (GET /api/weeks)
 *
 * Réponse du serveur local (iretro.server), calculée par iretro.week_view : les semaines de course connues, la plus récente d'abord. Pas un fichier : une réponse d'API, versionnée comme les formats. Voir docs/api.md.
 */
export interface WeekListDoc {
  format: 'iretro.week-list';
  version: string;
  weeks: {
    key: string;
    /**
     * Saison et semaine de course d'iRacing, du mardi au lundi (iretro.season) ; null sans date.
     */
    season_week: null | {
      year: number;
      season: number;
      /**
       * À partir de 1 ; 13 : la semaine sans championnat.
       */
      week: number;
      /**
       * Le mardi, AAAA-MM-JJ.
       */
      start: string;
      /**
       * Le lundi, AAAA-MM-JJ.
       */
      end: string;
      [k: string]: unknown | undefined;
    };
    /**
     * Nom du circuit.
     */
    track?: string | null;
    car?: string | null;
    /**
     * Catégorie iRacing de la série.
     */
    category?: string | null;
    /**
     * Date de la première course de la semaine.
     */
    from: string;
    /**
     * Date de la dernière course de la semaine.
     */
    to: string;
    /**
     * Nombre de courses.
     */
    races: number;
    /**
     * « circuit-voiture » : la clé qui réunit toutes mes semaines sur ce circuit avec cette voiture (GET /api/weeks/<combo>). Depuis 1.5.
     */
    combo: string;
    /**
     * Combien de semaines différentes j'y ai couru, toutes séries confondues ; 1 : je n'y suis pas revenu. Depuis 1.5.
     */
    visits: number;
    [k: string]: unknown | undefined;
  }[];
  [k: string]: unknown | undefined;
}
