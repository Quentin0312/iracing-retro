/* Fichier généré par `npm run gen:types` depuis docs/schemas/clip-captures.schema.json. Ne pas modifier à la main. */

/**
 * Clips filmés à part (courses/<course>/clips/captures.json)
 *
 * Écrit par la capture des clips (iretro.capture_clips), lu par la reprise (retro), le plan de montage et l'extraction. Version 2.0 ; un fichier 1.0 (les clips à la racine, sans champ format) est converti en mémoire à la lecture. Voir docs/format-montage.md.
 */
export interface ClipCapturesDoc {
  format: 'iretro.clip-captures';
  version: string;
  /**
   * Une entrée par id de clip de moments.json (c01, c02…).
   */
  clips: {
    [k: string]:
      | {
          /**
           * Vidéo du clip, relative au dossier clips/.
           */
          fichier: string;
          /**
           * Temps de session de la première image.
           */
          debut_s?: number | null;
          /**
           * Contrôle de la synchro image/temps de session au moment de la capture.
           */
          synchro?: {
            [k: string]: unknown | undefined;
          };
          [k: string]: unknown | undefined;
        }
      | undefined;
  };
  [k: string]: unknown | undefined;
}
