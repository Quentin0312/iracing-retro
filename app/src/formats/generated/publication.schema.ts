/* Fichier généré par `npm run gen:types` depuis docs/schemas/publication.schema.json. Ne pas modifier à la main. */

/**
 * Ce que le PC publie sur la page web privée (publication.json, sur le VPS)
 *
 * Préparé par iretro.remote.publication, gardé et servi par iretro.remote.store. Voir docs/acces-distance.md.
 */
export interface PublicationDoc {
  format: 'iretro.publication';
  version: string;
  /**
   * Ce qui est servi : chemin (api/races, posters/…, assets/…) vers sa fiche.
   */
  files: {
    [k: string]:
      | {
          /**
           * L'empreinte du contenu envoyé, compressé s'il l'est.
           */
          sha256: string;
          /**
           * Le type servi (Content-Type).
           */
          type: string;
          /**
           * Le contenu envoyé est compressé.
           */
          gzip: boolean;
          [k: string]: unknown | undefined;
        }
      | undefined;
  };
  /**
   * Les copies légères de Mes moments, dans le stockage en ligne.
   */
  clips: string[];
  [k: string]: unknown | undefined;
}
