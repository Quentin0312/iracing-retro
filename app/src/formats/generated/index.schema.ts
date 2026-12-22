/* Fichier généré par `npm run gen:types` depuis docs/schemas/index.schema.json. Ne pas modifier à la main. */

/**
 * Liste des courses (courses/index.json)
 *
 * Écrit par l'extraction (iretro.course_data) : une ligne par course.json lisible, la plus récente d'abord. Voir docs/format-course.md.
 */
export interface IndexDoc {
  format: 'iretro.index';
  /**
   * « majeur.mineur » ; version courante 1.3, toute 1.x se lit
   */
  version: string | number;
  courses: {
    id: string;
    date?: string | null;
    /**
     * Saison et semaine de course d'iRacing, du mardi au lundi (iretro.season) ; null sans date. Depuis 1.3
     */
    season_week?: null | {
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
    version?: string | number | null;
    iracing?: Iracing | null;
    circuit?: string | number | null;
    configuration?: string | number | null;
    voiture?: string | number | null;
    serie_id?: number | null;
    /**
     * Catégorie iRacing de la série (Road, Oval, DirtRoad…), de serie.categorie ; depuis 1.2
     */
    categorie?: string | null;
    cles?: {
      [k: string]: unknown | undefined;
    } | null;
    grille?: number | null;
    arrivee?: number | null;
    meilleur_tour_s?: number | null;
    /**
     * Mon meilleur tour moins le meilleur tour de la course (pilotes de ma classe, tours propres), en secondes ; depuis 1.2
     */
    ecart_meilleur_tour_s?: number | null;
    ecart_meilleur_tour_pct?: number | null;
    moments?: number;
    retrospective?: string | null;
    course_entiere?: string | null;
    /**
     * Image de la carte : clip brut (relatif à iRacingRetro/) et instant à montrer dans ce fichier, celui du moment retenu le plus fort hors départ et arrivée ; depuis 1.2
     */
    vignette?: {
      fichier: string;
      instant_s: number;
      [k: string]: unknown | undefined;
    } | null;
    [k: string]: unknown | undefined;
  }[];
  [k: string]: unknown | undefined;
}
export interface Iracing {
  version: string | null;
  source: 'WeekendInfo' | 'installation' | null;
  build: string | null;
  sdk: number | null;
  [k: string]: unknown | undefined;
}
