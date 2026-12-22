/* Fichier généré par `npm run gen:types` depuis docs/schemas/settings-view.schema.json. Ne pas modifier à la main. */

/**
 * Vue « Réglages » servie à l'appli (GET /api/settings)
 *
 * Réponse du serveur local (iretro.server), calculée par iretro.settings_view à partir de config.toml. Pas un fichier : une réponse d'API, versionnée comme les formats. Voir docs/api.md.
 */
export interface SettingsViewDoc {
  format: 'iretro.settings-view';
  version: string;
  /**
   * Une analyse tourne : seul video_lead_s se change.
   */
  analysis_running: boolean;
  /**
   * Le dossier des données.
   */
  data: {
    path: string;
    /**
     * Imposé au lancement (option ou variable) : il ne se déplace pas d'ici.
     */
    locked: boolean;
    [k: string]: unknown | undefined;
  };
  /**
   * Le déplacement en cours.
   */
  move: null | {
    target: string;
    phase: 'copy' | 'check' | 'finish';
    progress: number;
    can_cancel: boolean;
    [k: string]: unknown | undefined;
  };
  /**
   * Pourquoi le dernier déplacement n'a pas abouti, en clair.
   */
  move_error: string | null;
  paths: {
    id: 'iracing' | 'replays' | 'videos' | 'telemetry' | 'app_settings' | 'simulator' | 'app' | 'ffmpeg';
    kind: 'folder' | 'file';
    /**
     * L'emplacement utilisé ; null s'il n'a pas été trouvé.
     */
    path: string | null;
    exists: boolean;
    /**
     * Choisi par l'utilisateur ; sinon trouvé tout seul.
     */
    custom: boolean;
    /**
     * Imposé par une variable d'environnement.
     */
    locked: boolean;
    [k: string]: unknown | undefined;
  }[];
  values: {
    frame_rate: 30 | 60;
    /**
     * Hauteur filmée sur l'écran virtuel (2160 : 4K).
     */
    resolution: 1080 | 1440 | 2160;
    sound: 'virtual' | 'speakers';
    max_tries: number;
    max_race_hours: number;
    max_wait_hours: number;
    min_free_gb: number;
    /**
     * La semaine : la vidéo démarre ce temps avant l'événement cliqué.
     */
    video_lead_s: number;
    [k: string]: unknown | undefined;
  };
  [k: string]: unknown | undefined;
}
