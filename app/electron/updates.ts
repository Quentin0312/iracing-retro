// Mises à jour de l'appli installée (electron-updater, releases GitHub du dépôt public, lues sans jeton).
// Conception : docs/installation.md, section 4. Téléchargées en arrière-plan, installées seulement quand
// Quentin le demande, et jamais pendant une analyse.
import electronUpdater, { type UpdateInfo } from 'electron-updater';
import { analysisRunning } from './server.js';

const { autoUpdater } = electronUpdater;

/** Ce que l'interface peut montrer : la version installée et où en est la suivante. */
export type UpdateState =
  | { status: 'idle'; current: string }
  | { status: 'downloading'; current: string; next: string; percent: number }
  | { status: 'ready'; current: string; next: string }
  | { status: 'error'; current: string; message: string };

/** Pourquoi une installation est refusée. */
export type InstallRefusal = 'analysis-running' | 'not-ready' | 'server-unreachable';

const CHECK_EVERY_MS = 4 * 60 * 60 * 1000;

export class Updates {
  private state: UpdateState;
  private readonly listeners = new Set<(state: UpdateState) => void>();

  constructor(current: string) {
    this.state = { status: 'idle', current };
  }

  get current(): UpdateState {
    return this.state;
  }

  onChange(listener: (state: UpdateState) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  private set(state: UpdateState): void {
    this.state = state;
    for (const listener of this.listeners) listener(state);
  }

  /** Cherche au démarrage puis toutes les 4 h ; télécharge sans rien demander, n'installe jamais seul. */
  start(): void {
    const current = this.state.current;
    autoUpdater.autoDownload = true;
    autoUpdater.autoInstallOnAppQuit = false;
    autoUpdater.on('update-available', (info: UpdateInfo) => this.set({ status: 'downloading', current, next: info.version, percent: 0 }));
    autoUpdater.on('download-progress', (progress: { percent: number }) => {
      if (this.state.status === 'downloading') this.set({ ...this.state, percent: Math.round(progress.percent) });
    });
    autoUpdater.on('update-downloaded', (info: UpdateInfo) => this.set({ status: 'ready', current, next: info.version }));
    autoUpdater.on('error', (error: Error) => {
      // Une version déjà téléchargée reste installable : une erreur de vérification suivante ne l'efface pas.
      if (this.state.status !== 'ready') this.set({ status: 'error', current, message: error.message });
    });
    const check = (): void => void autoUpdater.checkForUpdates().catch(() => undefined);
    check();
    setInterval(check, CHECK_EVERY_MS).unref();
  }

  /**
   * Installe la version téléchargée et relance l'appli, sauf pendant une analyse : ses fichiers
   * (le Python embarqué) sont en cours d'usage, l'installateur les remplacerait sous elle.
   */
  async install(serverUrl: string, beforeInstall: () => void): Promise<InstallRefusal | null> {
    if (this.state.status !== 'ready') return 'not-ready';
    let view: unknown;
    try {
      const response = await fetch(new URL('api/analyses', serverUrl));
      view = await response.json();
    } catch {
      return 'server-unreachable';
    }
    if (analysisRunning(view)) return 'analysis-running';
    beforeInstall();
    autoUpdater.quitAndInstall(true, true); // installation silencieuse, appli relancée ensuite
    return null;
  }
}
