// Accès aux données : tout passe par le serveur local (python -m iretro.server), qui lit iRacingRetro/
// par iretro.formats. En développement, Vite relaie /api et /media vers lui (vite.config.ts) ; une fois
// construite, l'interface est servie par lui (même adresse). Depuis un fichier (Electron sans serveur
// de pages), on vise le serveur sur la machine.
import { useEffect, useState } from 'react';
import type { AnalysesViewDoc, IndexDoc, RaceViewDoc, SemaineDoc, WeekListDoc, WeekViewDoc } from '@/formats/generated';

const DEFAULT_PORT = 8765;

function apiBase(): string {
  return window.location.protocol === 'file:' ? `http://127.0.0.1:${DEFAULT_PORT}` : '';
}

/** Adresse d'une vidéo, d'après son chemin relatif à iRacingRetro/. */
export function mediaUrl(path: string): string {
  return `${apiBase()}/media/${path.split('/').map(encodeURIComponent).join('/')}`;
}

/** Pourquoi une donnée manque : serveur injoignable, donnée absente (404) ou illisible. */
export type ErrorKind = 'offline' | 'missing' | 'unreadable';

class ApiError extends Error {
  constructor(
    readonly kind: ErrorKind,
    message: string,
  ) {
    super(message);
  }
}

async function getJson<T>(path: string, signal: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${apiBase()}${path}`, { signal });
  } catch (error) {
    throw new ApiError('offline', error instanceof Error ? error.message : String(error));
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { error?: string } | null;
    throw new ApiError(response.status === 404 ? 'missing' : 'unreadable', body?.error ?? `réponse ${response.status}`);
  }
  return (await response.json()) as T;
}

export type Resource<T> =
  | { status: 'loading' }
  | { status: 'error'; kind: ErrorKind; message: string }
  | { status: 'ready'; data: T };

function useResource<T>(path: string | null, reloadToken = 0): Resource<T> {
  const [state, setState] = useState<{ path: string | null; resource: Resource<T> }>({ path, resource: { status: 'loading' } });
  useEffect(() => {
    if (path === null) return undefined;
    const controller = new AbortController();
    getJson<T>(path, controller.signal).then(
      (data) => setState({ path, resource: { status: 'ready', data } }),
      (error: unknown) => {
        if (!controller.signal.aborted) {
          const kind = error instanceof ApiError ? error.kind : 'unreadable';
          setState({ path, resource: { status: 'error', kind, message: error instanceof Error ? error.message : String(error) } });
        }
      },
    );
    return () => controller.abort();
  }, [path, reloadToken]);
  // Pendant le chargement d'une autre adresse, on ne montre pas les données de la précédente.
  return state.path === path ? state.resource : { status: 'loading' };
}

/** La liste de mes courses (courses/index.json), la plus récente d'abord. */
export function useRaces(): Resource<IndexDoc> {
  return useResource<IndexDoc>('/api/races');
}

/** La vue « Une course » d'une course. */
export function useRace(id: string | null): Resource<RaceViewDoc> {
  return useResource<RaceViewDoc>(id === null ? null : `/api/races/${encodeURIComponent(id)}`);
}

/** Quand la page Analyses redemande l'état : tant qu'une analyse tourne, la barre avance. */
const ANALYSES_REFRESH_MS = 10_000;

/** La vue « Analyses » : redemandée toutes les 10 s, et tout de suite avec `reload()` (après une action). */
export function useAnalyses(): { resource: Resource<AnalysesViewDoc>; reload: () => void } {
  const [token, setToken] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setToken((value) => value + 1), ANALYSES_REFRESH_MS);
    return () => window.clearInterval(timer);
  }, []);
  return { resource: useResource<AnalysesViewDoc>('/api/analyses', token), reload: () => setToken((value) => value + 1) };
}

/** Une action de la page Analyses (lancer, arrêter, régler) ; répond le message du serveur en cas de refus. */
export async function postAction(path: '/api/analyses/run' | '/api/analyses/stop' | '/api/analyses/settings' | '/api/analyses/reset', body: Record<string, unknown>): Promise<{ ok: true } | { ok: false; message: string }> {
  try {
    const response = await fetch(`${apiBase()}${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (response.ok) return { ok: true };
    const error = (await response.json().catch(() => null)) as { error?: string } | null;
    return { ok: false, message: error?.error ?? `réponse ${response.status}` };
  } catch (error) {
    return { ok: false, message: error instanceof Error ? error.message : String(error) };
  }
}

/** La vue « La semaine » : le bilan de la semaine (format semaine.json) et le tracé du circuit. */
export interface WeekView {
  format: WeekViewDoc['format'];
  version: string;
  key: string;
  week: SemaineDoc;
  /** Le tracé du circuit, ou `null` s'il n'a pas pu être reconstitué. */
  map: { points: number[][] } | null;
}

/** Mes semaines de course (même circuit, même voiture), la plus récente d'abord. */
export function useWeeks(): Resource<WeekListDoc> {
  return useResource<WeekListDoc>('/api/weeks');
}

/** La vue « La semaine » d'une semaine. */
export function useWeek(key: string | null): Resource<WeekView> {
  return useResource<WeekView>(key === null ? null : `/api/weeks/${encodeURIComponent(key)}`);
}
