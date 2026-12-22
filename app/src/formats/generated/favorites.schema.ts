/* Fichier généré par `npm run gen:types` depuis docs/schemas/favorites.schema.json. Ne pas modifier à la main. */

/**
 * Mes moments préférés (favorites.json)
 *
 * Écrit par le serveur local quand je pose ou retire une étoile sur la page Mes moments. Voir docs/format-favoris.md.
 */
export interface FavoritesDoc {
  format: 'iretro.favorites';
  version: string;
  favorites: {
    /**
     * L'id de la course.
     */
    race: string;
    /**
     * Le genre d'action au moment de l'étoile.
     */
    type: string;
    /**
     * L'instant fort, en secondes de session.
     */
    peak_s: number;
    /**
     * La voiture concernée ; null sans adversaire.
     */
    opponent_car_idx: number | null;
    [k: string]: unknown | undefined;
  }[];
  [k: string]: unknown | undefined;
}
