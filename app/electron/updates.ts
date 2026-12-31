// Mises à jour de l'appli installée (electron-updater, releases GitHub du dépôt public, lues sans jeton).
// Conception : docs/installation.md, section 4. Téléchargées en arrière-plan, installées seulement quand
// Quentin le demande, et jamais pendant une analyse.
import { rm } from 'node:fs/promises';
import path from 'node:path';
import electronUpdater, { type UpdateDownloadedEvent } from 'electron-updater';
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
/** Au retour sur la fenêtre, pas plus souvent que ça ; plus vite après un échec (connexion revenue). */
const FOCUS_CHECK_MS = 10 * 60 * 1000;
const FOCUS_RETRY_MS = 60 * 1000;
/** Au clic, la recherche d'une version plus récente ne retient pas longtemps celle qui est déjà prête. */
const CLICK_CHECK_MS = 10_000;
/** Le serveur doit répondre vite : la vérification d'une analyse en cours ne reste jamais suspendue. */
const SERVER_TIMEOUT_MS = 5000;
/** Le serveur attend lui-même jusqu'à 20 s que l'envoi soit sorti. */
const STOP_SEND_TIMEOUT_MS = 30_000;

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
  /** Où en est le clic sur « Mettre à jour » : `latest` cherche la dernière version, `install` ne change plus de version. */
  private click: 'latest' | 'install' | null = null;
  /** La recherche en cours, téléchargement compris. */
  private searching: Promise<void> | null = null;
  /** L'installateur prêt. */
  private installer: string | null = null;
  /** Dernière recherche ; null tant que `start` n'a pas eu lieu (appli lancée depuis le dépôt). */
  private lastCheck: number | null = null;
  /** Vrai pendant une course : rien n'est cherché ni téléchargé, la recherche suivante attend. */
  paused: () => boolean = () => false;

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

  /** Cherche au démarrage, puis toutes les 4 h et au retour sur la fenêtre (checkOnFocus) ; télécharge sans rien demander, n'installe que sur un clic. */
  start(): void {
    const current = this.state.current;
    autoUpdater.autoDownload = false; // searchLatest décide
    autoUpdater.autoInstallOnAppQuit = false;
    autoUpdater.on('update-not-available', () => this.set({ status: 'idle', current })); // efface un échec passé
    autoUpdater.on('download-progress', (progress: { percent: number }) => {
      if (this.state.status === 'downloading') this.set({ ...this.state, percent: Math.round(progress.percent) });
    });
    autoUpdater.on('update-downloaded', (info: UpdateDownloadedEvent) => {
      // electron-updater laisse l'installateur précédent à côté du nouveau.
      if (this.installer !== null && this.installer !== info.downloadedFile) void rm(this.installer, { force: true }).catch(() => undefined);
      this.installer = info.downloadedFile;
      this.set({ status: 'ready', current, next: info.version });
    });
    autoUpdater.on('error', (error: Error) => {
      if (this.installing) {
        const { onFailed } = this.installing;
        this.installing = null;
        onFailed(error.message);
        return;
      }
      if (this.state.status !== 'ready') this.set({ status: 'error', current, message: error.message });
    });
    this.lastCheck = 0; // en pause pendant une course : la recherche se rattrape au retour sur la fenêtre
    this.check();
    setInterval(() => this.check(), CHECK_EVERY_MS).unref();
  }

  private check(): void {
    if (this.state.status === 'downloading' || this.click === 'install' || this.paused()) return;
    void this.search();
  }

  /** Une seule recherche à la fois. Un échec arrive par l'événement « error » ; la promesse ne le redit pas. */
  private search(): Promise<void> {
    this.lastCheck = Date.now();
    this.searching ??= this.searchLatest()
      .catch(() => undefined)
      .finally(() => (this.searching = null));
    return this.searching;
  }

  // Un téléchargement qui échoue efface l'installateur déjà prêt : il ne part que pour une autre version, une fois
  // GitHub joint, et le bouton laisse sa place à l'avancement. Hors ligne, la version prête le reste.
  private async searchLatest(): Promise<void> {
    const result = await autoUpdater.checkForUpdates();
    if (!result?.isUpdateAvailable || this.click === 'install') return;
    const next = result.updateInfo.version;
    if (this.state.status === 'ready' && this.state.next === next) return;
    this.set({ status: 'downloading', current: this.state.current, next, percent: 0 });
    // electron-updater a rangé la carte des morceaux de la version prête, jamais installée, à la place de celle de la
    // version installée : gardée, elle ferait tout retélécharger au lieu des seuls morceaux changés.
    if (this.installer !== null) await rm(path.join(path.dirname(this.installer), '..', 'current.blockmap'), { force: true }).catch(() => undefined);
    await autoUpdater.downloadUpdate();
  }

  /** Au clic : la dernière version publiée devient la version prête ; sans réponse de GitHub, celle qui l'est déjà le reste. */
  private async prepareLatest(): Promise<void> {
    if (this.paused()) return;
    const search = this.search();
    let timer: NodeJS.Timeout | undefined;
    const timeout = new Promise<void>((resolve) => (timer = setTimeout(resolve, CLICK_CHECK_MS)));
    await Promise.race([search, timeout]);
    clearTimeout(timer);
    if (this.state.status === 'downloading') await search;
  }

  /** Quentin revient sur l'appli, laissée ouverte : une version sortie entre-temps se voit sans attendre 4 h. */
  checkOnFocus(): void {
    if (this.lastCheck === null || this.state.status === 'downloading') return;
    const wait = this.state.status === 'error' ? FOCUS_RETRY_MS : FOCUS_CHECK_MS;
    if (Date.now() - this.lastCheck >= wait) this.check();
  }

  /**
   * Installe la dernière version publiée, téléchargée d'abord s'il le faut, et relance l'appli, sauf pendant une analyse : ses fichiers
   * (le Python embarqué) sont en cours d'usage, l'installateur les remplacerait sous elle.
   * Une réponse du serveur autre que 200 compte comme « injoignable », jamais comme « pas d'analyse ».
   */
  async install(serverUrl: string, hooks: InstallHooks): Promise<InstallRefusal | null> {
    if (this.state.status !== 'ready' || this.click) return 'not-ready';
    const proposed = this.state.next;
    this.click = 'latest';
    try {
      await this.prepareLatest();
      this.click = 'install';
      const refusal = await this.refusal(serverUrl, proposed);
      if (refusal) {
        this.click = null;
        return refusal;
      }
      await hooks.beforeInstall();
    } catch (error) {
      this.click = null;
      throw error;
    }
    // Installation silencieuse, appli relancée ensuite. Si l'installateur ne part pas, electron-updater
    // émet « error » (voir start) et onFailed relance l'appli sur la version actuelle.
    this.installing = hooks;
    autoUpdater.quitAndInstall(true, true);
    return null;
  }

  /** Ce qui empêche d'installer maintenant ; sinon l'envoi vers la page web est arrêté. */
  private async refusal(serverUrl: string, proposed: string): Promise<InstallRefusal | null> {
    if (this.state.status !== 'ready') return 'not-ready';
    // Une course a pu démarrer pendant le téléchargement : le bouton reste, pour après.
    if (this.state.next !== proposed && this.paused()) return 'not-ready';
    let view: unknown;
    try {
      const response = await fetch(new URL('api/analyses', serverUrl), { signal: AbortSignal.timeout(SERVER_TIMEOUT_MS) });
      if (!response.ok) return 'server-unreachable';
      view = await response.json();
    } catch {
      return 'server-unreachable';
    }
    if (analysisRunning(view)) return 'analysis-running';
    return (await sendStopped(serverUrl)) ? null : 'server-unreachable';
  }
}

/** Arrête l'envoi vers la page web, un programme à part qui se sert lui aussi du Python embarqué. */
async function sendStopped(serverUrl: string): Promise<boolean> {
  try {
    const response = await fetch(new URL('api/remote/stop', serverUrl), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{}',
      signal: AbortSignal.timeout(STOP_SEND_TIMEOUT_MS),
    });
    return response.ok && ((await response.json()) as { stopped?: unknown }).stopped === true;
  } catch {
    return false;
  }
}
