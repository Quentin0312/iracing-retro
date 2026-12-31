/* Fichier généré par `npm run gen:types` depuis docs/schemas/moments-view.schema.json. Ne pas modifier à la main. */

/**
 * Vue « Mes moments » servie à l'appli (GET /api/moments)
 *
 * Réponse du serveur local (iretro.server), calculée par iretro.moments_view : mes plus belles actions de toutes les courses, la plus récente d'abord. Pas un fichier : une réponse d'API, versionnée comme les formats. Voir docs/api.md.
 */
export interface MomentsViewDoc {
  format: 'iretro.moments-view';
  version: string;
  moments: {
    /**
     * « <course>/<événement> ».
     */
    id: string;
    race: string;
    /**
     * L'id de l'événement dans events.json.
     */
    event: string;
    date: string | null;
    /**
     * Saison et semaine de course d'iRacing, du mardi au lundi (iretro.season) ; null sans date.
     */
    season_week: null | {
      year: number;
      season: number;
      /**
       * À partir de 1 ; 13 : la semaine sans championnat.
       */
      week: number;
      /**
       * Le mardi, AAAA-MM-JJ.
       */
      start: string;
      /**
       * Le lundi, AAAA-MM-JJ.
       */
      end: string;
      [k: string]: unknown | undefined;
    };
    track: string | null;
    car: string | null;
    /**
     * Le genre d'action, celui du filtre de la page.
     */
    type: 'overtake' | 'battle' | 'avoidance' | 'start' | 'finish';
    /**
     * Le type d'events.json.
     */
    kind: string;
    tags: string[];
    counted: boolean | null;
    /**
     * Comme dans events.json.
     */
    my_reaction: 'none' | 'reaction' | 'contact' | null;
    lap: number | null;
    /**
     * Le virage où l'action a lieu (même découpage que La semaine), avec son vrai nom s'il est connu, sinon « V4 » ; null sans analyse, au départ et à l'arrivée.
     */
    corner: null | {
      id: string;
      name: string;
      [k: string]: unknown | undefined;
    };
    opponent: string | null;
    opponent_car_idx: number | null;
    position_before: number | null;
    position_after: number | null;
    /**
     * Le petit plus, seulement si l'action sort du lot : dans le dernier tour (last_lap, sans valeur), places gagnées d'un coup, secondes côte à côte, tours de bataille, iRating de plus que moi, écart à l'arrivée en secondes (devant ou derrière).
     */
    highlight: null | {
      kind:
        'last_lap' | 'places' | 'side_by_side' | 'battle_laps' | 'irating' | 'finish_ahead' | 'finish_behind';
      value: number | null;
      [k: string]: unknown | undefined;
    };
    /**
     * Début de l'extrait à montrer (secondes de session) : quelques secondes avant l'action. L'appli le joue tel quel.
     */
    start_s: number;
    end_s: number;
    /**
     * Instant fort.
     */
    peak_s: number;
    /**
     * La vidéo qui le montre, clip d'abord : chemin relatif à iRacingRetro/, et la partie à montrer en secondes dans ce fichier.
     */
    video: {
      path: string;
      start_s: number;
      end_s: number;
      /**
       * Où y tombe l'instant fort (`peak_s` du moment), en secondes dans ce fichier (1.3).
       */
      peak_s?: number;
      [k: string]: unknown | undefined;
    };
    /**
     * Une image du moment à son point fort, lisible PC éteint : seulement sur la page web (docs/acces-distance.md).
     */
    image?: string | null;
    favorite: boolean;
    [k: string]: unknown | undefined;
  }[];
  [k: string]: unknown | undefined;
}
