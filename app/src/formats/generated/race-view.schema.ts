/* Fichier généré par `npm run gen:types` depuis docs/schemas/race-view.schema.json. Ne pas modifier à la main. */

/**
 * Vue « Une course » servie à l'appli (GET /api/races/<id>)
 *
 * Réponse du serveur local (iretro.server), calculée par iretro.race_view à partir de course.json, positions.json.gz, circuit.json et analyse.json. Pas un fichier : une réponse d'API, versionnée comme les formats. Temps en secondes de session. Voir docs/api.md.
 */
export interface RaceViewDoc {
  format: 'iretro.race-view';
  version: string;
  id: string;
  date: string | null;
  track: string | null;
  track_config: string | null;
  car: string | null;
  starters: number | null;
  sof: number | null;
  incidents: number | null;
  grid: number | null;
  finish: number | null;
  /**
   * Ma place en passant la ligne, avant les pénalités ; `finish` est la place au classement officiel
   */
  finish_on_track: number | null;
  laps_total: number | null;
  race: {
    start_s: number | null;
    end_s: number | null;
    checkered_s: number | null;
    [k: string]: unknown | undefined;
  };
  /**
   * car_idx de ma voiture
   */
  me: number;
  /**
   * nom de chaque pilote, par car_idx
   */
  drivers: {
    [k: string]: string | null | undefined;
  };
  laps: {
    n: number;
    time_s: number | null;
    sectors_s: (number | null)[];
    position: number | null;
    /**
     * places gagnées (positif) ou perdues (négatif) sur le tour ; tour 1 : par rapport à la grille
     */
    places: number | null;
    start_s: number | null;
    end_s: number | null;
    /**
     * tour propre, jugé côté Python (course_data.is_clean_lap, champ propre de course.json) : l'appli ne le recalcule pas
     */
    clean: boolean;
    pit: boolean;
    off_track: boolean;
    /**
     * mon meilleur tour (tours propres)
     */
    best: boolean;
    /**
     * secteur égal à mon meilleur secteur de la course (tours propres) : ensemble, ils forment le tour théorique
     */
    best_sectors: boolean[];
    /**
     * part du tour avec une voiture devant à moins de 1 s (je mets la pression), de 0 à 1
     */
    pressing_share: number | null;
    /**
     * part du tour avec une voiture derrière à moins de 1 s (je suis sous pression), de 0 à 1
     */
    pressed_share: number | null;
    /**
     * je mets la pression pendant au moins la moitié du tour
     */
    pressing: boolean;
    /**
     * je suis sous pression pendant au moins la moitié du tour
     */
    pressed: boolean;
    /**
     * attaque ou défense probable : virage où je perds au moins 0,1 s sur mon temps médian avec une voiture à moins de 0,5 s
     */
    contested: {
      corner: string;
      /**
       * temps perdu sur mon temps médian dans ce virage
       */
      cost_s: number;
      /**
       * ahead : attaque probable ; behind : défense probable
       */
      close_car: 'ahead' | 'behind';
    }[];
    /**
     * le tour en un mot : une place s'est jouée (attack : dépassement ou attaque probable ; defense : place perdue ou défense probable), sinon la pression seule (pressing : mise, pressed : subie) ; null à l'air libre
     */
    stance: 'attack' | 'defense' | 'pressing' | 'pressed' | null;
    [k: string]: unknown | undefined;
  }[];
  /**
   * tous les événements de ma course (events.json), sauf attaque, défense, côte à côte et incident d'une voiture proche sans réaction
   */
  moments: {
    id: string;
    /**
     * type de l'événement dans events.json (docs/format-events.md) : start, overtake, overtaken, battle, mistake, off_track, incident, avoidance, close_finish, pit_exit…
     */
    kind: string;
    tags: string[];
    start_s: number | null;
    end_s: number | null;
    peak_s: number | null;
    /**
     * où lancer la vidéo pour voir l'action arriver vite (3.1)
     */
    play_from_s: number | null;
    lap: number | null;
    opponent: string | null;
    opponent_car_idx: number | null;
    position_before: number | null;
    position_after: number | null;
    /**
     * id du moment dont celui-ci est la conséquence (caused_by d'events.json, quand la frise montre la cause) : la page le montre dans sa cause, jamais seul
     */
    part_of: string | null;
    /**
     * dépassement fait ou subi : compte-t-il comme tel (counted d'events.json) ; null pour les autres types
     */
    counted: boolean | null;
    /**
     * ma réaction à l'incident d'une autre voiture (my_reaction d'events.json)
     */
    my_reaction: 'none' | 'reaction' | 'contact' | null;
    /**
     * temps perdu dans une de mes fautes (details.time_lost_s d'events.json)
     */
    time_lost_s: number | null;
    clip: string | null;
    [k: string]: unknown | undefined;
  }[];
  map: null | {
    /**
     * [avancement, x, y] en mètres (circuit.json)
     */
    points: number[][];
    /**
     * début de chaque secteur officiel, en avancement sur le tour (0 à 1) ; vide si inconnu
     */
    sectors: number[];
    [k: string]: unknown | undefined;
  };
  /**
   * Un échantillon toutes les step_s secondes à partir de start_s ; toutes les séries ont la même longueur.
   */
  timeline: {
    start_s: number | null;
    step_s: number;
    /**
     * ma position (1 + voitures qui ont parcouru plus de distance)
     */
    position: (number | null)[];
    /**
     * mon tour en cours
     */
    lap: (number | null)[];
    /**
     * car_idx de la voiture juste devant (au classement)
     */
    ahead: (number | null)[];
    /**
     * Place de la voiture devant ; pas toujours la mienne moins un : une voiture qui a quitté la course garde sa place jusqu'à ce qu'on la dépasse (absent avant 3.4)
     */
    ahead_position?: (number | null)[];
    /**
     * écart au chrono avec elle, positif
     */
    gap_ahead_s: (number | null)[];
    /**
     * car_idx de la voiture juste derrière
     */
    behind: (number | null)[];
    /**
     * Place de la voiture derrière ; pas toujours la mienne plus un : une voiture qui a quitté la course garde sa place jusqu'à ce qu'on la dépasse (absent avant 3.4)
     */
    behind_position?: (number | null)[];
    /**
     * écart au chrono avec elle, positif
     */
    gap_behind_s: (number | null)[];
    /**
     * par car_idx : avancement sur le tour (0 à 1), null hors piste
     */
    cars: {
      [k: string]: (number | null)[] | undefined;
    };
    [k: string]: unknown | undefined;
  };
  videos: {
    /**
     * Résumé : les clips bruts, dans l'ordre de la course
     */
    summary: {
      id: string | null;
      /**
       * chemin relatif à iRacingRetro/, servi sous /media/
       */
      path: string;
      moments: string[];
      /**
       * début de la partie du clip à montrer
       */
      start_s: number;
      end_s: number;
      /**
       * temps de session de la première image
       */
      video_start_s: number;
      [k: string]: unknown | undefined;
    }[];
    /**
     * Course entière, en un ou plusieurs segments
     */
    full: {
      path: string;
      video_start_s: number;
      video_end_s: number | null;
      [k: string]: unknown | undefined;
    }[];
    /**
     * les moments forts, passages de la course dans l'ordre et sans chevauchement : ce que le lecteur enchaîne avec « uniquement les moments forts »
     */
    highlights: {
      start_s: number;
      end_s: number;
      [k: string]: unknown | undefined;
    }[];
    /**
     * Le jeu s'est figé pendant la course : les vidéos de `full` passent de `from_s` à `to_s` d'une image à la suivante ; absent : jamais (3.9)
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
  };
  /**
   * virages de analyse.json (vide sans analyse) et mon écart aux pilotes de mon niveau
   */
  corners: {
    id: string;
    name: string;
    start_pct: number | null;
    end_pct: number | null;
    apex_pct: number | null;
    /**
     * mon temps médian dans le virage, passages propres
     */
    my_median_s: number | null;
    /**
     * mon écart aux pilotes de mon niveau, à rythme égal (ma classe ramenée à mon rythme : ecart_a_rythme_egal_s de analyse.json, comme La semaine) ; positif : plus lent
     */
    gap_s: number | null;
  }[];
  /**
   * meilleurs tours de ma classe (tours propres)
   */
  field: {
    best_lap_s: number | null;
    my_best_rank: number | null;
    /**
     * voitures de ma classe avec un tour propre
     */
    cars: number;
    /**
     * mon tour moyen, tours propres (course.json)
     */
    my_mean_lap_s: number | null;
    /**
     * mon tour théorique, mes meilleurs secteurs réunis (course.json) ; null s'ils viennent tous du même tour (3.2)
     */
    my_theoretical_lap_s: number | null;
    /**
     * j'ai gagné dans ma classe ; null : classement à l'arrivée inconnu
     */
    won: boolean | null;
  };
  weather: null | {
    /**
     * moyenne pendant la course, à défaut la valeur annoncée
     */
    air_c: number | null;
    /**
     * moyenne de la piste pendant la course
     */
    track_c: number | null;
    wind_kmh: number | null;
    /**
     * d'où vient le vent, degrés depuis le nord, sens horaire
     */
    wind_from_deg: number | null;
    rain_pct: number | null;
    /**
     * ciel qu'il a fait le plus longtemps pendant la course (absent avant 3.6)
     */
    sky?: 'clear' | 'partly_cloudy' | 'mostly_cloudy' | 'overcast' | null;
  };
  winner: null | {
    car_idx: number;
    name: string | null;
    /**
     * tour moyen, tours propres
     */
    mean_lap_s: number | null;
    laps: {
      n: number;
      time_s: number | null;
      position: number | null;
      /**
       * places gagnées (positif) ou perdues (négatif) sur le tour ; tour 1 : par rapport à la grille
       */
      places: number | null;
      /**
       * tour propre (course_data.is_clean_lap)
       */
      clean: boolean;
      pit: boolean;
      pressing_share: number | null;
      pressed_share: number | null;
      pressing: boolean;
      pressed: boolean;
      /**
       * le tour en un mot : une place s'est jouée (attack : dépassement ou attaque probable ; defense : place perdue ou défense probable), sinon la pression seule (pressing : mise, pressed : subie) ; null à l'air libre
       */
      stance: 'attack' | 'defense' | 'pressing' | 'pressed' | null;
    }[];
  };
  reference: null | {
    name: string | null;
    /**
     * écart de nos meilleurs tours propres
     */
    gap_s: number | null;
    /**
     * mon meilleur tour propre
     */
    my_lap: number | null;
    /**
     * longueur du circuit
     */
    track_m: number | null;
    corners: {
      id: string;
      name: string;
      /**
       * début du virage, avancement sur le tour
       */
      start_pct: number;
      /**
       * point le plus lent
       */
      apex_pct: number;
      /**
       * fin du virage, ligne droite suivante comprise
       */
      end_pct: number;
      /**
       * mon temps habituel moins le sien dans le virage ; positif : je perds ; toujours entry_loss_s + exit_loss_s
       */
      loss_s: number | null;
      /**
       * du début au point le plus lent
       */
      entry_loss_s: number | null;
      /**
       * du point le plus lent à la fin
       */
      exit_loss_s: number | null;
      /**
       * freinage et vitesses à moi, d'habitude (médiane des passages propres)
       */
      me: {
        /**
         * début du freinage, en mètres avant le point le plus lent ; null sans vrai freinage
         */
        brake_m: number | null;
        /**
         * vitesse la plus basse du virage
         */
        min_speed_kmh: number | null;
        /**
         * vitesse au bout de la ligne droite qui suit
         */
        exit_speed_kmh: number | null;
        /**
         * les freinages ont pu être mesurés ; false : brake_m est inconnu (circuit de plus de 10 km, positions absentes)
         */
        braking_known: boolean;
        /**
         * mes gestes habituels, d'après ma télémétrie, en mètres avant le point le plus lent (négatif : après) ; null sans télémétrie ou sans vrai freinage (3.5)
         */
        phases: {
          /**
           * je commence à freiner, d'après ma pédale ; le brake_m comparé à l'autre pilote vient des positions et se voit quelques mètres plus tard
           */
          brake_m: number | null;
          /**
           * je tourne en gardant du frein (trail braking) ; null si ce n'est pas mon habitude ici
           */
          turn_in_m: number | null;
          /**
           * je lâche le frein
           */
          release_m: number | null;
          /**
           * je reprends l'accélérateur
           */
          throttle_m: number | null;
          /**
           * je relâche l'accélérateur une première fois pendant la reprise ; null si ce n'est pas mon habitude
           */
          first_drop_m: number | null;
          /**
           * je suis à pleine charge, sans plus relâcher
           */
          full_throttle_m: number | null;
        } | null;
      };
      /**
       * freinage et vitesses de l'autre pilote, d'habitude (médiane des passages propres)
       */
      ref: {
        /**
         * début du freinage, en mètres avant le point le plus lent ; null sans vrai freinage
         */
        brake_m: number | null;
        /**
         * vitesse la plus basse du virage
         */
        min_speed_kmh: number | null;
        /**
         * vitesse au bout de la ligne droite qui suit
         */
        exit_speed_kmh: number | null;
        /**
         * les freinages ont pu être mesurés ; false : brake_m est inconnu (circuit de plus de 10 km, positions absentes)
         */
        braking_known: boolean;
      };
      /**
       * nos vitesses habituelles au même endroit de la piste (médiane des passages propres) ; null sans positions (3.5)
       */
      speed: {
        /**
         * premier point, en mètres après le point le plus lent (négatif : avant)
         */
        from_m: number;
        /**
         * mètres entre deux points
         */
        step_m: number;
        my_kmh: (number | null)[];
        ref_kmh: (number | null)[];
      } | null;
    }[];
  };
  driving: null | {
    /**
     * longueur du tour, en avancement
     */
    length_m: number;
    /**
     * avancement entre deux valeurs des colonnes d'un tour
     */
    step_m: number;
    edges: null | {
      step_m: number;
      /**
       * [est, nord] ; le bord gauche dans le sens de la course
       */
      left: [number, number][];
      right: [number, number][];
      /**
       * vrai : bord mesuré ; faux : jusqu'où je roule d'habitude
       */
      left_line: boolean[];
      right_line: boolean[];
      [k: string]: unknown | undefined;
    };
    photo:
      | null
      | {
          /**
           * l'image, chemin relatif à iRacingRetro/
           */
          path: string;
          /**
           * place du bord gauche : mètres vers l'est
           */
          left_m: number;
          /**
           * place du bord haut : mètres vers le nord
           */
          top_m: number;
          /**
           * ce que l'image couvre, en mètres
           */
          width_m: number;
          height_m: number;
          /**
           * finesse de l'image : mètres par pixel
           */
          m_per_px: number;
          [k: string]: unknown | undefined;
        }[];
    laps: {
      car_idx: number;
      me: boolean;
      /**
       * all : avec tout ce qui existe pour ma voiture ; any_car : seulement ce qu'un replay donne de n'importe quelle voiture
       */
      data: 'all' | 'any_car';
      lap: number;
      /**
       * début du tour, en secondes de session
       */
      start_s: number;
      time_s: number;
      /**
       * temps depuis le début du tour
       */
      t_s: (number | null)[] | null;
      /**
       * vers l'est
       */
      x_m: (number | null)[] | null;
      /**
       * vers le nord
       */
      y_m: (number | null)[] | null;
      /**
       * vitesse
       */
      speed_kmh: (number | null)[] | null;
      /**
       * accélérateur, de 0 à 1 ; null s'il n'est pas connu
       */
      throttle: (number | null)[] | null;
      /**
       * frein, de 0 à 1
       */
      brake: (number | null)[] | null;
      /**
       * volant, positif à gauche
       */
      steering_deg: (number | null)[] | null;
      /**
       * ce que fait le pilote de ses pédales, sans trou sur tout le tour
       */
      phases: {
        kind: 'throttle' | 'off_throttle' | 'braking' | 'trail_braking' | null;
        from_m: number;
        to_m: number;
        [k: string]: unknown | undefined;
      }[];
      gears: {
        gear: number;
        from_m: number;
        to_m: number;
        [k: string]: unknown | undefined;
      }[];
      techniques: {
        kind: string;
        /**
         * nom affiché
         */
        name: string;
        from_m: number;
        to_m: number;
        [k: string]: unknown | undefined;
      }[];
      /**
       * le film de ce tour ; null s'il n'est pas sur le disque, et pour le mien, qui est dans videos.full (3.10)
       */
      video: null | {
        /**
         * chemin relatif à iRacingRetro/
         */
        path: string;
        /**
         * temps de session de la première image
         */
        start_s: number;
        /**
         * temps de session de la dernière image
         */
        end_s: number;
        [k: string]: unknown | undefined;
      };
      [k: string]: unknown | undefined;
    }[];
    [k: string]: unknown | undefined;
  };
  [k: string]: unknown | undefined;
}
