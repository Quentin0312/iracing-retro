import { EventEmitter } from 'node:events';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const fake = vi.hoisted(() => ({ updater: null as unknown }));
vi.mock('electron-updater', () => ({
  default: {
    get autoUpdater() {
      return fake.updater;
    },
  },
}));

const MINUTE = 60_000;

describe('Updates', () => {
  const updater = Object.assign(new EventEmitter(), { checkForUpdates: vi.fn(() => Promise.resolve(null)) });

  const start = async () => {
    vi.resetModules();
    const { Updates } = await import('./updates');
    const updates = new Updates('0.1.57');
    updates.start();
    return updates;
  };

  beforeEach(() => {
    fake.updater = updater;
    updater.removeAllListeners();
    updater.checkForUpdates.mockClear();
    vi.useFakeTimers();
  });
  afterEach(() => vi.useRealTimers());

  it('cherche au démarrage, puis au retour sur la fenêtre, pas plus d’une fois toutes les 10 min', async () => {
    const updates = await start();
    expect(updater.checkForUpdates).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(9 * MINUTE);
    updates.checkOnFocus();
    expect(updater.checkForUpdates).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(2 * MINUTE);
    updates.checkOnFocus();
    updates.checkOnFocus();
    expect(updater.checkForUpdates).toHaveBeenCalledTimes(2);
  });

  it('ne cherche pas pendant un téléchargement ni une fois la version prête', async () => {
    const updates = await start();
    updater.emit('update-available', { version: '0.1.58' });
    updater.emit('download-progress', { percent: 41.6 });
    expect(updates.current).toEqual({ status: 'downloading', current: '0.1.57', next: '0.1.58', percent: 42 });
    vi.advanceTimersByTime(20 * MINUTE);
    updates.checkOnFocus();
    updater.emit('update-downloaded', { version: '0.1.58' });
    updates.checkOnFocus();
    expect(updater.checkForUpdates).toHaveBeenCalledTimes(1);
    expect(updates.current.status).toBe('ready');
  });

  it('un échec se dit, se retente vite et s’efface quand tout est à jour', async () => {
    const updates = await start();
    updater.emit('error', new Error('net::ERR_INTERNET_DISCONNECTED'));
    expect(updates.current.status).toBe('error');
    vi.advanceTimersByTime(2 * MINUTE);
    updates.checkOnFocus();
    expect(updater.checkForUpdates).toHaveBeenCalledTimes(2);
    updater.emit('update-not-available', { version: '0.1.57' });
    expect(updates.current).toEqual({ status: 'idle', current: '0.1.57' });
  });

  it('installe une fois l’envoi vers la page web arrêté, jamais pendant une analyse', async () => {
    const quitAndInstall = vi.fn();
    Object.assign(updater, { quitAndInstall });
    const updates = await start();
    updater.emit('update-downloaded', { version: '0.1.58' });
    const hooks = { beforeInstall: vi.fn(() => Promise.resolve()), onFailed: vi.fn() };
    const answers = (running: unknown, stopped: boolean) =>
      vi.stubGlobal('fetch', vi.fn((url: URL) => Promise.resolve(Response.json(url.pathname === '/api/remote/stop' ? { stopped } : { running }))));
    answers({ id: 'course' }, true);
    expect(await updates.install('http://127.0.0.1:8765/', hooks)).toBe('analysis-running');
    answers(null, false);
    expect(await updates.install('http://127.0.0.1:8765/', hooks)).toBe('server-unreachable');
    expect(hooks.beforeInstall).not.toHaveBeenCalled();
    answers(null, true);
    expect(await updates.install('http://127.0.0.1:8765/', hooks)).toBeNull();
    expect(hooks.beforeInstall).toHaveBeenCalledOnce();
    expect(quitAndInstall).toHaveBeenCalledOnce();
    vi.unstubAllGlobals();
  });

  it('avant le démarrage (appli lancée depuis le dépôt), revenir sur la fenêtre ne cherche rien', async () => {
    vi.resetModules();
    const { Updates } = await import('./updates');
    new Updates('0.1.57').checkOnFocus();
    expect(updater.checkForUpdates).not.toHaveBeenCalled();
  });
});
