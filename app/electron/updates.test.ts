import { EventEmitter } from 'node:events';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const fake = vi.hoisted(() => ({ updater: null as unknown, rm: vi.fn() }));
vi.mock('node:fs/promises', () => ({ rm: fake.rm }));
vi.mock('electron-updater', () => ({
  default: {
    get autoUpdater() {
      return fake.updater;
    },
  },
}));

const MINUTE = 60_000;

describe('Updates', () => {
  const updater = Object.assign(new EventEmitter(), { checkForUpdates: vi.fn(), downloadUpdate: vi.fn(), quitAndInstall: vi.fn() });

  /** GitHub propose cette version ; null : l'appli est à jour. */
  const publish = (version: string | null) =>
    updater.checkForUpdates.mockImplementation(() => {
      if (version === null) updater.emit('update-not-available', { version: '0.1.57' });
      return Promise.resolve({ isUpdateAvailable: version !== null, updateInfo: { version: version ?? '0.1.57' } });
    });
  const downloaded = (version: string) => updater.emit('update-downloaded', { version, downloadedFile: `/nulle-part/pending/${version}.exe` });
  /** electron-updater émet « error », puis rejette sa promesse. */
  const fail = (message: string) => () => {
    updater.emit('error', new Error(message));
    return Promise.reject(new Error(message));
  };
  const server = (running: unknown = null, stopped = true) =>
    vi.stubGlobal('fetch', vi.fn((url: URL) => Promise.resolve(Response.json(url.pathname === '/api/remote/stop' ? { stopped } : { running }))));
  const newHooks = () => ({ beforeInstall: vi.fn(() => Promise.resolve()), onFailed: vi.fn() });
  const SERVER = 'http://127.0.0.1:8765/';
  const ready = (next: string) => ({ status: 'ready', current: '0.1.57', next });

  const start = async () => {
    vi.resetModules();
    const { Updates } = await import('./updates');
    const updates = new Updates('0.1.57');
    updates.start();
    await vi.advanceTimersByTimeAsync(0);
    return updates;
  };
  /** L'appli ouverte, avec la 0.1.58 déjà téléchargée. */
  const startReady = async () => {
    publish('0.1.58');
    const updates = await start();
    expect(updates.current).toEqual(ready('0.1.58'));
    return updates;
  };

  beforeEach(() => {
    fake.updater = updater;
    updater.removeAllListeners();
    vi.resetAllMocks();
    fake.rm.mockResolvedValue(undefined);
    publish(null);
    updater.downloadUpdate.mockImplementation(async () => {
      const { updateInfo } = (await updater.checkForUpdates.mock.results.at(-1)?.value) as { updateInfo: { version: string } };
      downloaded(updateInfo.version);
    });
    server();
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it('cherche au démarrage, puis au retour sur la fenêtre, pas plus d’une fois toutes les 10 min', async () => {
    const updates = await start();
    expect(updater.checkForUpdates).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(9 * MINUTE);
    updates.checkOnFocus();
    expect(updater.checkForUpdates).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(2 * MINUTE);
    updates.checkOnFocus();
    updates.checkOnFocus();
    expect(updater.checkForUpdates).toHaveBeenCalledTimes(2);
  });

  it('ne cherche pas pendant un téléchargement', async () => {
    publish('0.1.58');
    updater.downloadUpdate.mockReturnValue(new Promise(() => undefined));
    const updates = await start();
    updater.emit('download-progress', { percent: 41.6 });
    expect(updates.current).toEqual({ status: 'downloading', current: '0.1.57', next: '0.1.58', percent: 42 });
    await vi.advanceTimersByTimeAsync(300 * MINUTE);
    updates.checkOnFocus();
    expect(updater.checkForUpdates).toHaveBeenCalledTimes(1);
  });

  it('une version prête laisse la place à une plus récente, et n’est pas retéléchargée', async () => {
    const updates = await startReady();
    await vi.advanceTimersByTimeAsync(11 * MINUTE);
    updates.checkOnFocus();
    await vi.advanceTimersByTimeAsync(0);
    expect(updater.downloadUpdate).toHaveBeenCalledTimes(1);
    publish('0.1.59');
    await vi.advanceTimersByTimeAsync(11 * MINUTE);
    updates.checkOnFocus();
    await vi.advanceTimersByTimeAsync(0);
    expect(updates.current).toEqual(ready('0.1.59'));
    // L'ancien installateur ne traîne pas, ni la carte des morceaux d'une version jamais installée.
    expect(fake.rm.mock.calls.map(([file]) => String(file).replaceAll('\\', '/'))).toEqual([
      '/nulle-part/current.blockmap',
      '/nulle-part/pending/0.1.58.exe',
    ]);
  });

  it('hors ligne, la version prête le reste et s’installe', async () => {
    const updates = await startReady();
    updater.checkForUpdates.mockImplementation(fail('net::ERR_INTERNET_DISCONNECTED'));
    expect(await updates.install(SERVER, newHooks())).toBeNull();
    expect(updates.current).toEqual(ready('0.1.58'));
    expect(updater.quitAndInstall).toHaveBeenCalledOnce();
  });

  it('un clic télécharge et installe la dernière version, sortie depuis', async () => {
    const updates = await startReady();
    publish('0.1.60');
    let finish: () => void = () => undefined;
    updater.downloadUpdate.mockImplementation(
      () =>
        new Promise<void>((resolve) => {
          finish = () => {
            downloaded('0.1.60');
            resolve();
          };
        }),
    );
    const hooks = newHooks();
    const click = updates.install(SERVER, hooks);
    await vi.advanceTimersByTimeAsync(MINUTE); // plus long que l'attente de GitHub
    expect(updater.downloadUpdate).toHaveBeenCalledTimes(2);
    expect(updates.current).toMatchObject({ status: 'downloading', next: '0.1.60' });
    expect(await updates.install(SERVER, hooks)).toBe('not-ready');
    expect(hooks.beforeInstall).not.toHaveBeenCalled();
    finish();
    expect(await click).toBeNull();
    expect(updates.current).toEqual(ready('0.1.60'));
    expect(updater.quitAndInstall).toHaveBeenCalledOnce();
  });

  it('un téléchargement raté au clic n’installe rien et se dit', async () => {
    const updates = await startReady();
    publish('0.1.60');
    updater.downloadUpdate.mockImplementation(fail('net::ERR_CONNECTION_RESET'));
    const hooks = newHooks();
    expect(await updates.install(SERVER, hooks)).toBe('not-ready');
    expect(updates.current.status).toBe('error');
    expect(hooks.beforeInstall).not.toHaveBeenCalled();
    expect(hooks.onFailed).not.toHaveBeenCalled();
  });

  it('GitHub muet : la version prête s’installe, et une réponse tardive ne change plus rien', async () => {
    const updates = await startReady();
    let answer: (result: unknown) => void = () => undefined;
    updater.checkForUpdates.mockReturnValue(new Promise((resolve) => (answer = resolve)));
    const hooks = newHooks();
    hooks.beforeInstall.mockImplementation(async () => {
      answer({ isUpdateAvailable: true, updateInfo: { version: '0.1.60' } });
      await Promise.resolve();
    });
    const click = updates.install(SERVER, hooks);
    await vi.advanceTimersByTimeAsync(11_000);
    expect(await click).toBeNull();
    expect(updater.downloadUpdate).toHaveBeenCalledTimes(1);
    expect(updates.current).toEqual(ready('0.1.58'));
  });

  it('pendant une course, le clic ne cherche rien ; une course démarrée pendant le téléchargement le remet à plus tard', async () => {
    const updates = await startReady();
    publish('0.1.60');
    let racing = false;
    updates.paused = () => racing;
    updater.downloadUpdate.mockImplementation(() => {
      racing = true;
      downloaded('0.1.60');
      return Promise.resolve();
    });
    expect(await updates.install(SERVER, newHooks())).toBe('not-ready');
    expect(updates.current).toEqual(ready('0.1.60'));
    updater.checkForUpdates.mockClear();
    expect(await updates.install(SERVER, newHooks())).toBeNull();
    expect(updater.checkForUpdates).not.toHaveBeenCalled();
  });

  it('un échec se dit, se retente vite et s’efface quand tout est à jour', async () => {
    updater.checkForUpdates.mockImplementation(fail('net::ERR_INTERNET_DISCONNECTED'));
    const updates = await start();
    expect(updates.current.status).toBe('error');
    publish(null);
    await vi.advanceTimersByTimeAsync(2 * MINUTE);
    updates.checkOnFocus();
    expect(updater.checkForUpdates).toHaveBeenCalledTimes(2);
    expect(updates.current).toEqual({ status: 'idle', current: '0.1.57' });
  });

  it('installe une fois l’envoi vers la page web arrêté, jamais pendant une analyse', async () => {
    const updates = await startReady();
    const hooks = newHooks();
    server({ id: 'course' });
    expect(await updates.install(SERVER, hooks)).toBe('analysis-running');
    server(null, false);
    expect(await updates.install(SERVER, hooks)).toBe('server-unreachable');
    expect(hooks.beforeInstall).not.toHaveBeenCalled();
    server();
    expect(await updates.install(SERVER, hooks)).toBeNull();
    expect(hooks.beforeInstall).toHaveBeenCalledOnce();
    expect(updater.quitAndInstall).toHaveBeenCalledOnce();
  });

  it('avant le démarrage (appli lancée depuis le dépôt), revenir sur la fenêtre ne cherche rien', async () => {
    vi.resetModules();
    const { Updates } = await import('./updates');
    new Updates('0.1.57').checkOnFocus();
    expect(updater.checkForUpdates).not.toHaveBeenCalled();
  });
});
