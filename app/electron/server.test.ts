import { spawn } from 'node:child_process';
import { describe, expect, it } from 'vitest';
import { analysisRunning, locateServer, parseReadyLine, serverArgs, stopServerAndWait, type RunningServer } from './server';

describe('locateServer', () => {
  const base = { resourcesPath: 'R', repoDir: 'D', env: {}, exists: () => false };

  it("prend le Python et le code livrés avec l'appli installée", () => {
    const where = locateServer({ ...base, packaged: true, platform: 'win32' });
    expect(where.python.replaceAll('\\', '/')).toBe('R/runtime/python/python.exe');
    expect(where.codeDir.replaceAll('\\', '/')).toBe('R/runtime/code');
  });

  it('depuis le dépôt : IRETRO_PYTHON, puis le .venv, puis le Python du PATH', () => {
    expect(locateServer({ ...base, packaged: false, platform: 'win32', env: { IRETRO_PYTHON: 'C:/py.exe' } }).python).toBe('C:/py.exe');
    const venv = locateServer({ ...base, packaged: false, platform: 'win32', exists: () => true });
    expect(venv.python.replaceAll('\\', '/')).toBe('D/.venv/Scripts/python.exe');
    expect(locateServer({ ...base, packaged: false, platform: 'win32' }).python).toBe('python');
    expect(locateServer({ ...base, packaged: false, platform: 'linux' }).codeDir).toBe('D');
  });
});

describe('serverArgs', () => {
  it("lance le serveur lié à la fenêtre, avec un port libre si celui des réglages est pris", () => {
    expect(serverArgs(42)).toEqual(['-u', '-m', 'iretro.server', '--port-libre', '--pret-json', '--parent', '42', '--journal']);
  });
});

describe('parseReadyLine', () => {
  it('lit la ligne prête du serveur', () => {
    expect(parseReadyLine('{"ready": true, "port": 8765, "url": "http://127.0.0.1:8765/", "version": "0.1.42"}\r')).toEqual({
      port: 8765,
      url: 'http://127.0.0.1:8765/',
      version: '0.1.42',
    });
    expect(parseReadyLine('{"ready": true, "port": 8765, "url": "http://127.0.0.1:8765/", "version": null}')?.version).toBeNull();
  });

  it('ignore toute autre ligne', () => {
    expect(parseReadyLine('Appli : http://127.0.0.1:8765')).toBeNull();
    expect(parseReadyLine('{"ready": false, "port": 1, "url": "x"}')).toBeNull();
    expect(parseReadyLine('[1, 2]')).toBeNull();
    expect(parseReadyLine('null')).toBeNull();
  });
});

describe('analysisRunning', () => {
  it("lit la vue Analyses du serveur : une analyse en cours bloque l'installation d'une mise à jour", () => {
    expect(analysisRunning({ running: { id: 'course' }, queue: [] })).toBe(true);
    expect(analysisRunning({ running: null, queue: [] })).toBe(false);
    expect(analysisRunning({ running: null, moving: true })).toBe(true);
    expect(analysisRunning({ running: null, moving: false })).toBe(false);
    expect(analysisRunning({})).toBe(false);
    expect(analysisRunning(null)).toBe(false);
  });
});

describe('stopServerAndWait', () => {
  const ready = { port: 1, url: 'http://127.0.0.1:1/', version: null };

  it('rend la main une fois le processus sorti', async () => {
    const child = spawn(process.execPath, ['-e', 'setInterval(() => {}, 1000)']);
    await new Promise((resolve) => child.once('spawn', resolve));
    await stopServerAndWait({ process: child, ready } as RunningServer);
    expect(child.exitCode !== null || child.signalCode !== null).toBe(true);
  });

  it('ne fait rien sans serveur', async () => {
    await expect(stopServerAndWait(null)).resolves.toBeUndefined();
  });
});
