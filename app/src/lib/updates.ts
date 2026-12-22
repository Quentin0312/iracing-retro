// Mises à jour de l'appli installée : l'état vient de la fenêtre Electron (electron/updates.ts), par le
// pont window.iretro (electron/preload.cts). Dans un navigateur ou depuis Vite, ce pont n'existe pas :
// rien n'est montré. Conception : docs/installation.md, section 4.
import { useEffect, useState } from 'react';

/** Même forme que UpdateState de electron/updates.ts (le contrat entre la fenêtre et l'interface). */
export type UpdateState =
  | { status: 'idle'; current: string }
  | { status: 'downloading'; current: string; next: string; percent: number }
  | { status: 'ready'; current: string; next: string }
  | { status: 'error'; current: string; message: string };

interface UpdatesBridge {
  state: () => Promise<unknown>;
  install: () => Promise<unknown>;
  onChange: (listener: (state: unknown) => void) => () => void;
}

function bridge(): UpdatesBridge | null {
  const iretro = (window as { iretro?: { updates?: UpdatesBridge } }).iretro;
  return iretro?.updates ?? null;
}

function isUpdateState(value: unknown): value is UpdateState {
  return typeof value === 'object' && value !== null && typeof (value as { current?: unknown }).current === 'string';
}

const ANALYSIS_POLL_MS = 30_000;

/** Ce qui empêche d'installer la mise à jour maintenant. */
export type UpdateBlock = 'analysis' | 'move';

export interface AppUpdates {
  version: string;
  /** La version téléchargée, prête à installer. */
  next: string | undefined;
  /** La version qui se télécharge, et où elle en est (0 à 100). */
  downloading: { next: string; percent: number } | undefined;
  /** La recherche ou le téléchargement a échoué ; un nouvel essai suit tout seul. */
  failed: boolean;
  /** Une analyse tourne : l'installation attend. */
  blocked: UpdateBlock | null;
  install: () => void;
}

/** La version de l'appli et sa mise à jour ; null hors de l'appli installée. */
export function useAppUpdates(): AppUpdates | null {
  const [state, setState] = useState<UpdateState | null>(null);
  const [blocked, setBlocked] = useState<UpdateBlock | null>(null);

  useEffect(() => {
    const updates = bridge();
    if (!updates) return undefined;
    let live = true;
    void updates.state().then((value) => {
      if (live && isUpdateState(value)) setState(value);
    });
    const stop = updates.onChange((value) => {
      if (isUpdateState(value)) setState(value);
    });
    return () => {
      live = false;
      stop();
    };
  }, []);

  // Une version prête : on regarde si une analyse ou un déplacement des données est en cours (ils bloquent l'installation), puis toutes les 30 s.
  const ready = state?.status === 'ready';
  useEffect(() => {
    if (!ready) return undefined;
    let live = true;
    const check = (): void => {
      fetch('/api/analyses')
        .then((response) => response.json() as Promise<{ running?: unknown; moving?: unknown }>)
        .then((view) => {
          if (live) setBlocked(view.moving === true ? 'move' : view.running != null ? 'analysis' : null);
        })
        .catch(() => undefined);
    };
    check();
    const timer = window.setInterval(check, ANALYSIS_POLL_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [ready]);

  if (!state) return null;
  return {
    version: state.current,
    next: state.status === 'ready' ? state.next : undefined,
    downloading: state.status === 'downloading' ? { next: state.next, percent: state.percent } : undefined,
    failed: state.status === 'error',
    blocked,
    install: () => {
      void bridge()
        ?.install()
        .then((refusal) => {
          if (refusal === 'analysis-running') setBlocked((now) => now ?? 'analysis');
        });
    },
  };
}
