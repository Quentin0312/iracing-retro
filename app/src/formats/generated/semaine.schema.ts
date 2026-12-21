/* Fichier généré par `npm run gen:types` depuis docs/schemas/semaine.schema.json. Ne pas modifier à la main. */

/**
 * Bilan de la semaine (semaines/<clé>/semaine.json)
 *
 * Écrit par iretro.semaine. Voir docs/format-semaine.md.
 */
export interface SemaineDoc {
  format: 'iretro.semaine';
  /**
   * « majeur.mineur » ; version courante 1.1, toute 1.x se lit
   */
  version: string | number;
  cle: string;
  calcul: {
    le?: string;
    outil?: string | null;
    courses: {
      id: string;
      date?: string | null;
      analyse?: boolean;
      virages?: boolean;
      [k: string]: unknown | undefined;
    }[];
    [k: string]: unknown | undefined;
  };
  semaine: {
    saison_id?: number | null;
    semaine?: number | null;
    serie_id?: number | null;
    circuit?: {
      id?: number | null;
      nom_affiche?: string | null;
      configuration?: string | null;
      longueur_m?: number | null;
      [k: string]: unknown | undefined;
    };
    voiture?: {
      id?: number | null;
      nom?: string | null;
      classe?: string | null;
      [k: string]: unknown | undefined;
    };
    du?: string | null;
    au?: string | null;
    nb_courses: number;
    categorie?: string | null;
    [k: string]: unknown | undefined;
  };
  avertissements?: string[];
  carte?: {
    trace?: string | null;
    decoupage?: string | null;
    virages?: {
      id: string;
      nom?: string | null;
      debut_pct: number;
      fin_pct: number;
      apex_pct: number;
      vitesse_apex_kmh?: number | null;
      carte?: null | {
        x: number;
        y: number;
        [k: string]: unknown | undefined;
      };
      passages_propres?: number;
      meilleur_s?: number | null;
      median_s?: number | null;
      regularite_s?: number | null;
      vitesse_min_mediane_kmh?: number | null;
      perte_moyenne_s?: number | null;
      ecart_a_rythme_egal_s?: number | null;
      perte_par_tour_s?: number | null;
      meilleur_passage?: string | null;
      pire_passage?: string | null;
      intensite?: number | null;
      couleur?: string;
      [k: string]: unknown | undefined;
    }[];
    [k: string]: unknown | undefined;
  };
  /**
   * virage → mes passages, du meilleur au pire
   */
  passages?: {
    [k: string]:
      | {
          id: string;
          course: string;
          date?: string | null;
          tour: number;
          temps_s?: number | null;
          ecart_meilleur_s?: number | null;
          rang?: number | null;
          vitesse_min_kmh?: number | null;
          propre: boolean;
          hors_piste?: boolean;
          stand?: boolean;
          debut_s?: number | null;
          fin_s?: number | null;
          videos?: Video[];
          [k: string]: unknown | undefined;
        }[]
      | undefined;
  };
  comparaison?: {
    reference?: string;
    virages?: {
      virage: string;
      courses?: number;
      ecart_s?: number | null;
      ecart_a_rythme_egal_s?: number | null;
      peloton_median_s?: number | null;
      plus_rapide_que?: number | null;
      meilleur_semaine_s?: number | null;
      meilleur_semaine_pilote?: string | null;
      meilleur_semaine_course?: string | null;
      [k: string]: unknown | undefined;
    }[];
    points_forts?: string[];
    points_faibles?: string[];
    [k: string]: unknown | undefined;
  };
  evolution?: {
    courses?: {
      course: string;
      date?: string | null;
      grille?: number | null;
      arrivee?: number | null;
      tours_propres?: number | null;
      meilleur_tour_s?: number | null;
      tour_moyen_s?: number | null;
      regularite_s?: number | null;
      tour_theorique_s?: number | null;
      gain_theorique_s?: number | null;
      ecart_meilleur_tour_s?: number | null;
      ecart_tour_moyen_s?: number | null;
      [k: string]: unknown | undefined;
    }[];
    [k: string]: unknown | undefined;
  };
  progression?: {
    [k: string]: unknown | undefined;
  };
  enchainements?: {
    [k: string]: unknown | undefined;
  };
  depassements?: {
    gagnes?: number;
    perdus?: number;
    non_places?: number;
    virages?: {
      [k: string]: unknown | undefined;
    }[];
    liste?: {
      id: string;
      course: string;
      date?: string | null;
      gagne: boolean;
      tour?: number | null;
      t_s?: number | null;
      virage?: string | null;
      pct?: number | null;
      carte?: null | {
        x: number;
        y: number;
        [k: string]: unknown | undefined;
      };
      adversaire?: string | null;
      position_avant?: number | null;
      position_apres?: number | null;
      score?: number | null;
      retenu?: boolean;
      description?: string;
      videos?: Video[];
      /**
       * Étiquettes de la détection : « pendant_mon_incident » (dépassé pendant mon incident), « erreur_adverse » (je double une voiture en difficulté). null avant la 1.1.
       */
      tags?: string[] | null;
      /**
       * Je double une voiture dont j'ai évité l'incident (esquive). null avant la 1.1.
       */
      avoided_incident?: boolean | null;
      [k: string]: unknown | undefined;
    }[];
    [k: string]: unknown | undefined;
  };
  faits?: {
    id: string;
    titre?: string;
    texte: string;
    [k: string]: unknown | undefined;
  }[];
  action_de_la_semaine?: null | Moment;
  montage?: {
    duree_s?: number | null;
    moments?: Moment[];
    non_filmes?: number;
    [k: string]: unknown | undefined;
  };
  /**
   * Mes erreurs, sorties de piste et incidents de la semaine, placés sur la carte (1.1 ; null dans un fichier 1.0).
   */
  mistakes?: null | {
    list: {
      id: string;
      race: string;
      date: string | null;
      type: 'incident' | 'sortie_piste' | 'erreur';
      lap: number | null;
      start_s: number;
      end_s: number | null;
      peak_s: number | null;
      corner: string | null;
      progress: number | null;
      map: null | {
        x: number;
        y: number;
        [k: string]: unknown | undefined;
      };
      opponent: string | null;
      tags: string[];
      position_before: number | null;
      position_after: number | null;
      time_lost_s: number | null;
      videos: Video[];
      [k: string]: unknown | undefined;
    }[];
    [k: string]: unknown | undefined;
  };
  [k: string]: unknown | undefined;
}
/**
 * Une vidéo brute qui montre l'instant : son fichier (relatif à iRacingRetro/) et l'intervalle à y lire, en secondes depuis le début du fichier.
 */
export interface Video {
  source?: string;
  id?: string | null;
  fichier: string;
  debut_video_s: number;
  fin_video_s: number;
  [k: string]: unknown | undefined;
}
/**
 * Un moment du montage de la semaine (même forme que l'action de la semaine).
 */
export interface Moment {
  id: string;
  course: string;
  date?: string | null;
  moment?: string;
  type: string;
  label?: string;
  score?: number | null;
  tour?: number | null;
  tags?: string[];
  description?: string;
  adversaire?: string | null;
  debut_s?: number | null;
  fin_s?: number | null;
  duree_s?: number | null;
  pic_s?: number | null;
  video?: Video | null;
  ordre?: number | null;
  action_de_la_semaine?: boolean;
  [k: string]: unknown | undefined;
}
