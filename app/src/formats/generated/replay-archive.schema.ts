/* Fichier généré par `npm run gen:types` depuis docs/schemas/replay-archive.schema.json. Ne pas modifier à la main. */

/**
 * Copie archivée du replay (courses/<course>/replay.json)
 *
 * Écrit par le lot à l'archivage du replay, lu par l'extraction. Les premiers fichiers n'ont pas de champ format et notent "version": 1. Voir docs/format-lot-etat.md.
 */
export interface ReplayArchiveDoc {
  format?: 'iretro.replay-archive';
  version: string | number;
  /**
   * Nom du fichier de replay d'iRacing.
   */
  replay: string;
  /**
   * La copie, relative au dossier iRacingRetro (replays/…).
   */
  replay_archive: string;
  /**
   * Chemin du replay d'origine.
   */
  origine?: string;
  /**
   * Taille en octets.
   */
  taille: number;
  sha256: string;
  /**
   * Heure de l'archivage (heure locale ISO).
   */
  archive_le?: string;
  [k: string]: unknown | undefined;
}
