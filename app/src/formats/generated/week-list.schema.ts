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
    [k: string]: unknown | undefined;
  }[];
  [k: string]: unknown | undefined;
}
