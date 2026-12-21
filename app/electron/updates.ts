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
/** Le serveur doit répondre vite : la vérification d'une analyse en cours ne reste jamais suspendue. */
const SERVER_TIMEOUT_MS = 5000;

/** Ce que la fenêtre fait autour de l'installation. */
export interface InstallHooks {
  /** Juste avant l'installation : arrêter le serveur et attendre qu'il libère le Python embarqué. */
  beforeInstall: () => Promise<void>;
  /** L'installateur n'a pas pu être lancé (fichier absent, antivirus…) : l'appli doit repartir. */
  onFailed: (message: string) => void;
}

export class Updates {
  private state: UpdateState;
  private readonly listeners = new Set<(state: UpdateState) => void>();
  private installing: InstallHooks | null = null;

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
      if (this.installing) {
        const { onFailed } = this.installing;
        this.installing = null;
        onFailed(error.message);
        return;
      }
      if (this.state.status !== 'ready') this.set({ status: 'error', current, message: error.message });
    });
    // Une version prête le reste jusqu'à son installation : chercher la suivante lancerait un nouveau
    // téléchargement, qui effacerait l'installateur déjà prêt. La suivante est proposée après le redémarrage.
    const check = (): void => {
      if (this.state.status === 'ready' || this.installing) return;
      void autoUpdater.checkForUpdates().catch(() => undefined);
    };
    check();
    setInterval(check, CHECK_EVERY_MS).unref();
  }

  /**
   * Installe la version téléchargée et relance l'appli, sauf pendant une analyse : ses fichiers
   * (le Python embarqué) sont en cours d'usage, l'installateur les remplacerait sous elle.
   * Une réponse du serveur autre que 200 compte comme « injoignable », jamais comme « pas d'analyse ».
   */
  async install(serverUrl: string, hooks: InstallHooks): Promise<InstallRefusal | null> {
    if (this.state.status !== 'ready' || this.installing) return 'not-ready';
    let view: unknown;
    try {
      const response = await fetch(new URL('api/analyses', serverUrl), { signal: AbortSignal.timeout(SERVER_TIMEOUT_MS) });
      if (!response.ok) return 'server-unreachable';
      view = await response.json();
    } catch {
      return 'server-unreachable';
    }
    if (analysisRunning(view)) return 'analysis-running';
    this.installing = hooks;
    await hooks.beforeInstall();
    // Installation silencieuse, appli relancée ensuite. Si l'installateur ne part pas, electron-updater
    // émet « error » (voir start) et onFailed relance l'appli sur la version actuelle.
    autoUpdater.quitAndInstall(true, true);
    return null;
  }
}
