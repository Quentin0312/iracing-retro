/* Fichier généré par `npm run gen:types` depuis docs/schemas/analyse.schema.json. Ne pas modifier à la main. */

/**
 * Analyse de performance (analyse.json)
 *
 * Écrit par iretro.perf. Voir docs/format-analyse.md.
 */
export interface AnalyseDoc {
  format: 'iretro.analyse';
  /**
   * « majeur.mineur » ; version courante 1.6, toute 1.x se lit
   */
  version: string | number;
  course: string;
  iracing?: Iracing | null;
  calcul?: {
    le?: string;
    outil?: string | null;
    course_version?: string | number | null;
    carte?: boolean;
    [k: string]: unknown | undefined;
  };
  decoupage: {
    source?: string;
    reference?: string | null;
    profil_vitesse_kmh?: (number | null)[];
    nb_virages?: number;
    longueur_m?: number | null;
    virages: Virage[];
    [k: string]: unknown | undefined;
  };
  pilote?: {
    car_idx: number;
    nom?: string | number | null;
    [k: string]: unknown | undefined;
  };
  /**
   * La piste change en pleine course (pluie, piste qui sèche) : seules périodes dont les tours et les passages se comparent, en secondes de session ; null : toute la course
   */
  periodes_comparees?:
    | {
        debut_s: number;
        fin_s: number;
        [k: string]: unknown | undefined;
      }[]
    | null;
  resume: {
    tours_propres: number;
    meilleur_tour_s?: number | null;
    tour_moyen_s?: number | null;
    /**
     * celui de course.json : mes meilleurs secteurs réunis
     */
    tour_theorique_s: number | null;
    gain_theorique_s?: number | null;
    regularite_tours_s?: number | null;
    regularite_virages_s?: number | null;
    perte_moyenne_par_tour_s?: number | null;
    [k: string]: unknown | undefined;
  };
  virages: {
    virage: string;
    passages_propres: number;
    meilleur_s?: number | null;
    median_s?: number | null;
    moyen_s?: number | null;
    regularite_s?: number | null;
    meilleur_tour_n?: number | null;
    vitesse_min_mediane_kmh?: number | null;
    perte_moyenne_s?: number | null;
    [k: string]: unknown | undefined;
  }[];
  tours: {
    n: number;
    temps_s?: number | null;
    propre: boolean;
    virages_s: (number | null)[];
    perte_s?: (number | null)[];
    [k: string]: unknown | undefined;
  }[];
  comparaison?: {
    reference?: string | null;
    rythme_relatif?: number | null;
    virages?: {
      [k: string]: unknown | undefined;
    }[];
    points_forts?: unknown[];
    points_faibles?: unknown[];
    [k: string]: unknown | undefined;
  };
  enchainements?: {
    [k: string]: unknown | undefined;
  };
  passages: {
    id: string;
    virage: string;
    tour: number;
    debut_s?: number | null;
    fin_s?: number | null;
    temps_s?: number | null;
    vitesse_min_kmh?: number | null;
    hors_piste?: boolean;
    stand?: boolean;
    propre: boolean;
    videos?: {
      [k: string]: unknown | undefined;
    }[];
    [k: string]: unknown | undefined;
  }[];
  voitures?: {
    car_idx: number;
    nom?: string | number | null;
    classe_id?: number | null;
    moi?: boolean;
    meilleur_tour_s?: number | null;
    regularite_s?: number | null;
    virages?: {
      [k: string]: unknown | undefined;
    }[];
    /**
     * numéro de tour → temps de chaque virage
     */
    tours?: {
      [k: string]: (number | null)[] | undefined;
    };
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
export interface Virage {
  id: string;
  nom?: string | null;
  debut_pct: number;
  fin_pct: number;
  apex_pct?: number | null;
  vitesse_apex_kmh?: number | null;
  vitesse_max_avant_kmh?: number | null;
  carte?:
    | number[]
    | {
        [k: string]: unknown | undefined;
      }
    | null;
  [k: string]: unknown | undefined;
}
