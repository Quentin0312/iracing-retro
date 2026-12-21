/* Fichier généré par `npm run gen:types` depuis docs/schemas/trace.schema.json. Ne pas modifier à la main. */

/**
 * Ligne d'une trace (trace.jsonl.gz)
 *
 * Chaque ligne de la trace est un objet JSON validé par ce schéma, distingué par « type ». Voir docs/format-trace.md.
 */
export type TraceDoc = Header | Sample | Incident | Session;

export interface Header {
  type: 'header';
  format?: 'iretro.trace';
  version?: string | number;
  iracing?: Iracing;
  player: {
    car_idx: number | null;
    [k: string]: unknown | undefined;
  };
  car_vars?: string[];
  scalar_vars?: string[];
  available_vars?: string[];
  camera_groups?: {
    num?: number | null;
    name?: string | number | null;
    [k: string]: unknown | undefined;
  }[];
  race_session_num?: number | null;
  /**
   * infos de session d'iRacing, telles quelles
   */
  session?: {
    [k: string]: unknown | undefined;
  } | null;
  [k: string]: unknown | undefined;
}
export interface Iracing {
  version: string | null;
  source: 'WeekendInfo' | 'installation' | null;
  build: string | null;
  sdk: number | null;
  [k: string]: unknown | undefined;
}
export interface Sample {
  type: 's';
  SessionTime: number | null;
  CarIdxLapDistPct?: (number | null)[] | null;
  [k: string]: unknown | undefined;
}
export interface Incident {
  type: 'incident';
  SessionTime: number | null;
  CarIdx?: number | null;
  [k: string]: unknown | undefined;
}
export interface Session {
  type: 'session';
  session: {
    [k: string]: unknown | undefined;
  };
  [k: string]: unknown | undefined;
}
