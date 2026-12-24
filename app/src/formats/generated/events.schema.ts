/* Fichier généré par `npm run gen:types` depuis docs/schemas/events.schema.json. Ne pas modifier à la main. */

export type Car = {
  car_idx: number;
  name?: string | number | null;
  car_number?: string | null;
  [k: string]: unknown | undefined;
} | null;

/**
 * Événements de ma course (events.json)
 *
 * Écrit par la brique iretro.events. Voir docs/format-events.md.
 */
export interface EventsDoc {
  format: 'iretro.events';
  /**
   * « majeur.mineur » ; version courante 1.12
   */
  version: string;
  iracing: Iracing;
  /**
   * Données qui ont servi : replay (toujours), telemetry (télémétrie de ma voiture), iracing (verdict d'iRacing tour par tour)
   */
  sources: ('replay' | 'telemetry' | 'iracing' | 'analyse')[];
  /**
   * Seuils de la détection utilisés pour ce fichier
   */
  settings: {
    [k: string]: unknown | undefined;
  };
  player: Car;
  race: {
    start_s: number;
    checkered_s: number | null;
    finish_s: number | null;
    laps: number | null;
    ref_lap_s: number;
    [k: string]: unknown | undefined;
  };
  events: Event[];
  pit_stops: {
    car_idx: number;
    entry_s: number;
    exit_s: number;
    [k: string]: unknown | undefined;
  }[];
  /**
   * Mes tours complets : pression, part du tour gênée, tour à l'air libre (null dans un fichier antérieur à 1.4)
   */
  laps:
    | {
        n: number;
        start_s: number;
        end_s: number;
        pit: boolean;
        first_lap: boolean;
        pressing_share: number | null;
        pressed_share: number | null;
        pressing: boolean;
        pressed: boolean;
        disturbed_share: number | null;
        clear_air: boolean | null;
        [k: string]: unknown | undefined;
      }[]
    | null;
  [k: string]: unknown | undefined;
}
export interface Iracing {
  version: string | null;
  source: 'WeekendInfo' | 'installation' | null;
  build: string | null;
  sdk: number | null;
  [k: string]: unknown | undefined;
}
export interface Event {
  id: string;
  /**
   * Un de : start, overtake, overtaken, battle, attack, defense, side_by_side, mistake, off_track, incident, avoidance, nearby_incident, close_finish, pit_exit (liste ouverte : un nouveau type est une version mineure)
   */
  kind: string;
  start_s: number;
  end_s: number;
  peak_s: number;
  lap: number | null;
  score: number;
  opponent: Car;
  position_before: number | null;
  position_after: number | null;
  tags: string[];
  details: {
    [k: string]: unknown | undefined;
  };
  key_windows: [number, number][];
  /**
   * Ma réaction à l'incident d'une autre voiture ; null si l'événement n'en est pas né
   */
  my_reaction: 'none' | 'reaction' | 'contact' | null;
  /**
   * Temps perdu face à mes autres tours au même endroit
   */
  cost_s: number | null;
  /**
   * id de l'événement cause ; un événement causé se montre dans sa cause
   */
  caused_by: string | null;
  /**
   * D'où vient le jugement
   */
  sources: ('replay' | 'telemetry' | 'iracing' | 'analyse')[];
  /**
   * Virage de l'analyse de performance (V4), pour une attaque ou une défense
   */
  corner: string | null;
  /**
   * probable : déduit (attaque, défense), pas mesuré
   */
  confidence: 'measured' | 'probable';
  /**
   * Moments d'une bataille (attaque, défense, côte à côte)
   */
  children: string[];
  /**
   * Dépassement fait ou subi : compte-t-il comme tel ; null pour les autres types
   */
  counted: boolean | null;
  [k: string]: unknown | undefined;
}
