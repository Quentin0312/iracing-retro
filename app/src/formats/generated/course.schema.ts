/* Fichier généré par `npm run gen:types` depuis docs/schemas/course.schema.json. Ne pas modifier à la main. */

/**
 * Données d'une course (course.json)
 *
 * Écrit par l'extraction (iretro.course_data). Voir docs/format-course.md. Temps en secondes de session, chemins relatifs à iRacingRetro/, null = inconnu.
 */
export interface CourseDoc {
  format: 'iretro.course';
  /**
   * « majeur.mineur » ; version courante 1.13, toute 1.x se lit
   */
  version: string | number;
  id: string;
  iracing?: Iracing;
  date: string;
  extraction?: {
    le?: string;
    outil?: string | null;
    detection_version?: string | number | null;
    lecture_trace?: {
      [k: string]: unknown | undefined;
    } | null;
    [k: string]: unknown | undefined;
  };
  circuit: {
    id: number | null;
    nom?: string | number | null;
    nom_affiche?: string | number | null;
    configuration?: string | number | null;
    longueur_m?: number | null;
    ville?: string | number | null;
    pays?: string | number | null;
    virages?: number | null;
    [k: string]: unknown | undefined;
  };
  voiture: {
    id: number | null;
    nom?: string | number | null;
    nom_court?: string | number | null;
    chemin?: string | number | null;
    classe_id?: number | null;
    classe?: string | number | null;
    [k: string]: unknown | undefined;
  };
  serie?: {
    id?: number | null;
    saison_id?: number | null;
    semaine?: number | null;
    ligue_id?: number | null;
    [k: string]: unknown | undefined;
  };
  session?: {
    session_id?: number | null;
    subsession_id?: number | null;
    num_session_course?: number | null;
    tours_prevus?: number | null;
    depart?: 'arrêté' | 'lancé' | null;
    version_simulateur?: string | null;
    [k: string]: unknown | undefined;
  };
  en_jeu?: {
    [k: string]: unknown | undefined;
  };
  conditions?: {
    /**
     * Vent moyen pendant ma course, m/s (depuis 1.10)
     */
    measured_wind_ms?: number | null;
    /**
     * D'où il venait, degrés depuis le nord, sens horaire (depuis 1.10)
     */
    measured_wind_from_deg?: number | null;
    /**
     * Pluie moyenne pendant ma course, en % comme la donne iRacing (depuis 1.10)
     */
    measured_rain_pct?: number | null;
    /**
     * Part de ma course courue sur une piste mouillée, en % (depuis 1.10)
     */
    wet_track_pct?: number | null;
    /**
     * Ciel qu'il a fait le plus longtemps pendant la course
     */
    sky?: 'clear' | 'partly_cloudy' | 'mostly_cloudy' | 'overcast' | null;
    [k: string]: unknown | undefined;
  };
  plateau?: {
    partants?: number;
    sof_estime?: number | null;
    split?: number | null;
    nb_splits?: number | null;
    [k: string]: unknown | undefined;
  };
  cles?: {
    week_end?: string | null;
    combo?: string | null;
    [k: string]: unknown | undefined;
  };
  pilote: {
    car_idx: number;
    nom?: string | number | null;
    numero?: string | null;
    user_id?: number | null;
    irating?: number | null;
    licence?: string | number | null;
    [k: string]: unknown | undefined;
  };
  resultat: {
    grille: number | null;
    arrivee: number | null;
    places_gagnees?: number | null;
    tours?: number;
    tours_course?: number | null;
    /**
     * points d'incident comptés par iRacing ; null si ni ses résultats ni le replay ne les donnent (0 est un vrai 0)
     */
    incidents?: number | null;
    meilleur_tour_s?: number | null;
    tour_moyen_s?: number | null;
    regularite_s?: number | null;
    tour_theorique_s?: number | null;
    meilleur_tour_course_s?: number | null;
    ecart_meilleur_tour_s?: number | null;
    ecart_meilleur_tour_pct?: number | null;
    meilleur_tour_moyen_course_s?: number | null;
    ecart_tour_moyen_s?: number | null;
    ecart_tour_moyen_pct?: number | null;
    [k: string]: unknown | undefined;
  };
  chrono: {
    depart_s: number;
    damier_s?: number | null;
    fin_trace_s?: number;
    tour_reference_s?: number | null;
    [k: string]: unknown | undefined;
  };
  secteurs?: {
    source?: string;
    debuts_pct: number[];
    [k: string]: unknown | undefined;
  };
  voitures: Voiture[];
  moments: (Moment & {
    retenu: boolean;
    clip?: string | null;
    [k: string]: unknown | undefined;
  })[];
  clips: {
    id: string;
    moments?: string[];
    debut_s?: number | null;
    fin_s?: number | null;
    duree_s?: number | null;
    score?: number | null;
    cameras?: {
      from_s: number;
      to_s: number;
      role: string;
      group?: string | null;
      [k: string]: unknown | undefined;
    }[];
    ralentis?: {
      from_s: number;
      to_s: number;
      [k: string]: unknown | undefined;
    }[];
    fichier: string | null;
    video_debut_s: number | null;
    [k: string]: unknown | undefined;
  }[];
  videos: {
    retrospective: {
      fichier: string;
      [k: string]: unknown | undefined;
    } | null;
    course_entiere: {
      fichier: string | null;
      video_debut_s: number | null;
      video_fin_s?: number | null;
      camera?: string | null;
      segments?: {
        fichier: string | null;
        video_debut_s: number | null;
        video_fin_s?: number | null;
        [k: string]: unknown | undefined;
      }[];
      /**
       * Trous du replay, comme dans course_entiere.json (1.13) : ses vidéos n'ont pas ces instants
       */
      time_jumps?: {
        /**
         * Dernier instant de session avant le trou
         */
        from_s: number;
        /**
         * Premier instant de session après le trou
         */
        to_s: number;
        [k: string]: unknown | undefined;
      }[];
      [k: string]: unknown | undefined;
    } | null;
    [k: string]: unknown | undefined;
  };
  replay?: {
    fichier?: string | null;
    archive?: string | null;
    sha256?: string | null;
    taille?: number | null;
    [k: string]: unknown | undefined;
  } | null;
  fichiers?: {
    trace?: string | null;
    moments?: string | null;
    positions?: string | null;
    circuit?: string | null;
    /**
     * depuis 1.3 : verdict d'iRacing utilisé (iracing_laps.json), null s'il n'y en a pas
     */
    iracing_laps?: string | null;
    [k: string]: unknown | undefined;
  };
  incidents_replay?: {
    t: number;
    car_idx?: number | null;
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
export interface Voiture {
  car_idx: number;
  nom?: string | number | null;
  numero?: string | null;
  user_id?: number | null;
  equipe?: string | number | null;
  voiture?: string | number | null;
  voiture_id?: number | null;
  classe?: string | number | null;
  classe_id?: number | null;
  irating?: number | null;
  licence?: string | number | null;
  grille?: number | null;
  arrivee?: number | null;
  arrivee_officielle?: number | null;
  arrivee_classe_officielle?: number | null;
  /**
   * points d'incident comptés par iRacing ; null si ni ses résultats ni le replay ne les donnent (0 est un vrai 0)
   */
  incidents?: number | null;
  abandon?: string | null;
  damier_s?: number | null;
  tours: Tour[];
  resume: Resume;
  /**
   * Tour commencé mais jamais terminé (arrêt, abandon, déconnexion, fin du replay) ; null si la voiture a pris le damier. Hors de tours et des résumés. Depuis 1.2.
   */
  unfinished_lap?: UnfinishedLap | null;
  [k: string]: unknown | undefined;
}
export interface Tour {
  n: number;
  debut_s: number;
  fin_s: number;
  temps_s: number;
  temps_officiel_s?: number | null;
  secteurs_s?: (number | null)[];
  position?: number | null;
  stand?: boolean;
  /**
   * relevé du replay : la voiture a été vue hors piste au moins une fois sur le tour
   */
  hors_piste?: boolean;
  premier_tour?: boolean;
  /**
   * tour qui compte : ni premier tour, ni stand, ni chrono manquant, et compté par iRacing (voir clean_source)
   */
  propre: boolean;
  /**
   * depuis 1.3 : incidents notés par iRacing sur ce tour (même à 0x), [] s'il n'en a noté aucun ; depuis 1.11, sans iracing_laps.json, ceux que compte ma télémétrie (0x exclus) ; null sans l'un ni l'autre
   */
  incident_events?: ('off_track' | 'contact' | 'car_contact' | 'lost_control')[] | null;
  /**
   * depuis 1.3 : d'où vient le jugement de « propre » : iracing (verdict tour par tour d'iRacing), best_lap (le meilleur tour d'iRacing a retenu ou écarté ce tour), telemetry (depuis 1.11 : points d'incident comptés dans ma télémétrie), replay (relevé hors piste dans le replay, à défaut) ; null dans un fichier plus ancien
   */
  clean_source?: 'iracing' | 'best_lap' | 'telemetry' | 'replay' | null;
  [k: string]: unknown | undefined;
}
export interface Resume {
  tours: number;
  tours_propres: number;
  meilleur_tour_s?: number | null;
  meilleur_tour_n?: number | null;
  tour_moyen_s?: number | null;
  tour_median_s?: number | null;
  regularite_s?: number | null;
  meilleurs_secteurs_s?: (number | null)[];
  tour_theorique_s?: number | null;
  [k: string]: unknown | undefined;
}
export interface UnfinishedLap {
  /**
   * Numéro du tour inachevé
   */
  n: number;
  /**
   * Passage de la ligne précédente (ou départ), temps de session
   */
  start_s: number;
  /**
   * Dernière fois que la voiture est vue sur ce tour
   */
  end_s: number;
  /**
   * Part du tour parcourue, au plus loin
   */
  distance: number;
  position: number | null;
  pit: boolean;
  off_track: boolean;
  [k: string]: unknown | undefined;
}
export interface Moment {
  id: string;
  /**
   * depuis 1.4 : id de l'événement d'events.json dont vient le moment ; null dans un fichier plus ancien
   */
  event_id?: string | null;
  type: string;
  label?: string;
  start_s: number;
  end_s: number;
  peak_s: number;
  lap?: number | null;
  score: number;
  camera?: {
    role: string;
    group?: string | null;
    car_idx?: number | null;
    car_number?: string | null;
    [k: string]: unknown | undefined;
  };
  opponent?: {
    car_idx: number;
    name?: string | number | null;
    car_number?: string | null;
    [k: string]: unknown | undefined;
  } | null;
  position_before?: number | null;
  position_after?: number | null;
  slow_motion?: {
    from_s: number;
    to_s: number;
    [k: string]: unknown | undefined;
  }[];
  tags?: string[];
  details?: {
    [k: string]: unknown | undefined;
  };
  description?: string;
  [k: string]: unknown | undefined;
}
