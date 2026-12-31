/* Fichier généré par `npm run gen:types` depuis docs/schemas/background-view.schema.json. Ne pas modifier à la main. */

/**
 * Ce que montre l'icône près de l'horloge (GET /api/background)
 *
 * Réponse du serveur local (iretro.server), calculée par iretro.background_view. Pas un fichier : une réponse d'API, versionnée comme les formats. Voir docs/api.md.
 */
export interface BackgroundViewDoc {
  format: 'iretro.background-view';
  version: string;
  /**
   * Le simulateur d'iRacing est ouvert. Sans analyse en cours, ou avec une analyse qui attend qu'il se ferme, c'est une course : le reste n'est pas lu et vaut null, 0 ou faux.
   */
  sim_open: boolean;
  /**
   * Le dossier des données se déplace.
   */
  moving: boolean;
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
   * Courses en attente d'analyse, sans celle en cours.
   */
  waiting: number;
  /**
   * Une analyse peut se lancer d'ici (Windows, aucun déplacement en cours).
   */
  can_run: boolean;
  /**
   * La dernière analyse finie ; null si aucune, ou pendant une analyse. Celle qui ne fait plus que filmer les plus rapides y est déjà : ses courses sont prêtes.
   */
  last_run: null | {
    started: string;
    /**
     * Dernière ligne de son journal : distingue deux analyses lancées dans la même minute.
     */
    ended: string;
    /**
     * Finie sans avoir pu traiter une seule des courses qui attendent (écran virtuel absent, disque plein). Faux après un arrêt demandé.
     */
    blocked: boolean;
    races: {
      id: string;
      track: string | null;
      ready: boolean;
      /**
       * Pourquoi l'analyse a échoué ; null si la course est prête.
       */
      reason: 'copy' | 'filming' | 'compression' | 'data' | 'unknown' | null;
      [k: string]: unknown | undefined;
    }[];
    [k: string]: unknown | undefined;
  };
  [k: string]: unknown | undefined;
}
