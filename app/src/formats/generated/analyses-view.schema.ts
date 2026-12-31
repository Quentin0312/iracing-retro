/* Fichier généré par `npm run gen:types` depuis docs/schemas/analyses-view.schema.json. Ne pas modifier à la main. */

/**
 * Vue « Analyses » servie à l'appli (GET /api/analyses)
 *
 * Réponse du serveur local (iretro.server), calculée par iretro.analyses_view à partir de lot/etat.json, lot/analysis_settings.json, des replays d'iRacing et de l'espace disque. Pas un fichier : une réponse d'API, versionnée comme les formats. Heures du PC, sans fuseau. Voir docs/format-analyses.md et docs/api.md.
 */
export interface AnalysesViewDoc {
  format: 'iretro.analyses-view';
  version: string;
  /**
   * Heure du PC au moment du calcul.
   */
  generated_at: string;
  /**
   * Vrai sur le PC Windows qui pilote iRacing : seul endroit où l'analyse se lance.
   */
  can_run: boolean;
  /**
   * Depuis 1.3 : le dossier des données se déplace (page Réglages) ; aucune analyse ne se lance pendant ce temps.
   */
  moving?: boolean;
  disk: {
    free_gb: number;
    /**
     * Courses qui tiennent encore, d'après la taille des dernières analysées ; null si aucune n'est analysée.
     */
    races_left: number | null;
    [k: string]: unknown | undefined;
  };
  running: null | {
    /**
     * La course en cours ; null quand le lot est entre deux courses (ou sur un ancien verrou).
     */
    id: string | null;
    track: string | null;
    date: string | null;
    /**
     * D'après les étapes réelles du lot quand il les a écrites (running.step), sinon d'après la durée habituelle d'une analyse.
     */
    progress: number;
    /**
     * Depuis 1.1 : l'étape en cours (lot/etat.json, progress.current) ; null entre deux étapes ou si le lot ne l'a pas encore écrite.
     */
    step?: null | {
      id: 'archive' | 'capture' | 'compression' | 'extraction' | 'analyse' | 'telemetrie' | 'plus_rapide';
      index: number;
      count: number;
    };
    /**
     * Heure où la course sera prête ; null si elle l'est déjà et que seul le tour du plus rapide se filme encore.
     */
    ready_at: string | null;
    /**
     * Depuis 1.2 : l'arrêt a été demandé (bouton Arrêter), le lot termine proprement l'étape en cours.
     */
    stopping?: boolean;
    [k: string]: unknown | undefined;
  };
  /**
   * Les courses qui attendent, dans l'ordre où elles passeront.
   */
  queue: {
    id: string;
    track: string | null;
    date: string | null;
    /**
     * Nom du replay (.rpy).
     */
    file: string;
    /**
     * Heure où la course sera prête.
     */
    ready_at: string;
    [k: string]: unknown | undefined;
  }[];
  /**
   * L'analyse de chaque nuit.
   */
  auto: {
    nightly: boolean;
    time: string;
    shutdown: boolean;
    next_run: string | null;
    /**
     * Heure où tout sera prêt, si la file ne bouge pas.
     */
    ready_at: string | null;
    [k: string]: unknown | undefined;
  };
  /**
   * Une entrée par nuit, la plus récente d'abord.
   */
  history: {
    /**
     * Jour de la soirée où la nuit commence (AAAA-MM-JJ) ; avant midi, c'est la nuit de la veille.
     */
    night: string;
    /**
     * Depuis 1.4 : l'analyse de cette nuit n'a pas démarré alors qu'une course attendait (PC éteint ou en veille).
     */
    missed?: boolean;
    races: {
      id: string;
      track: string | null;
      date: string | null;
      status: 'ready' | 'failed' | 'abandoned';
      /**
       * Pourquoi l'analyse a échoué (absent si la course est prête).
       */
      reason?: 'copy' | 'filming' | 'compression' | 'data' | 'unknown';
      /**
       * Reprise prévue la nuit suivante (absent si la course est prête).
       */
      will_retry?: boolean;
      /**
       * Depuis 1.4 : course abandonnée que POST /api/analyses/run peut relancer (iRacing a encore son replay) ; absent si la course est prête.
       */
      can_retry?: boolean;
      [k: string]: unknown | undefined;
    }[];
    [k: string]: unknown | undefined;
  }[];
  [k: string]: unknown | undefined;
}
